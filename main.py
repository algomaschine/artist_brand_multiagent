"""Nexters/GDEV-style Multi-Agent Pipeline (Runnable, Extended)

What it delivers (UA + Art + Marketing):
- Creative brief for art
- 8 ad copy variants
- Compliance report (LLM + deterministic guardrails)
- A/B experiment plan
- Integration payloads (Jira + Slack)
- Evaluation/ranking of variants
- Trace for observability

Architecture upgrades (still runnable):
- DAG orchestrator with parallel steps (asyncio.gather)
- Retries + backoff on provider calls
- Prompt versioning (per agent)
- Budget/limits (max tokens/time)
- Human-in-the-loop mode (optional)

Open models:
- HuggingFace Inference API
  - feature-extraction for embeddings (Tiny-RAG)
  - text generation for outputs (optional)
- If HF_TOKEN is missing, runs with deterministic mock LLM.

Run:
  python main.py --concept "Guild War Weekend" --hook "PvP Arena" --lang en --assets_dir .

Optional env:
  HF_TOKEN=...
  HF_TEXT_MODEL=google/flan-t5-large
  HF_EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2
  SLACK_WEBHOOK_URL=...           # optional
  MAX_NEW_TOKENS=260
  MAX_RUN_SECONDS=20

HITL:
  python main.py ... --human_review
"""

from __future__ import annotations

import os
import re
import json
import time
import math
import hashlib
import argparse
import asyncio
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Callable, Coroutine, Tuple

import httpx
import pandas as pd


# -------------------------
# Utilities
# -------------------------

def now_ms() -> int:
    return int(time.time() * 1000)


def sha16(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def cosine(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    da = sum(x * x for x in a) ** 0.5
    db = sum(x * x for x in b) ** 0.5
    if da == 0 or db == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (da * db)


def chunk_text(text: str, max_chars: int = 900) -> List[str]:
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks: List[str] = []
    buf: List[str] = []
    size = 0
    for line in text.splitlines():
        if size + len(line) + 1 > max_chars and buf:
            chunks.append("\n".join(buf).strip())
            buf, size = [], 0
        buf.append(line)
        size += len(line) + 1
    if buf:
        chunks.append("\n".join(buf).strip())
    return [c for c in chunks if c]


def sgetenv_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except Exception:
        return default


# -------------------------
# Trace / Observability
# -------------------------

class Trace:
    def __init__(self, path: str):
        self.path = path
        self.events: List[Dict[str, Any]] = []

    def log(self, who: str, kind: str, payload: Dict[str, Any]):
        self.events.append({"ts_ms": now_ms(), "who": who, "kind": kind, "payload": payload})

    def flush(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.events, f, ensure_ascii=False, indent=2)


# -------------------------
# HF Inference API client (retries + cache)
# -------------------------

class HFClient:
    def __init__(self, token: Optional[str] = None, timeout_s: float = 60.0, cache_path: str = ".hf_cache.json"):
        self.token = token or os.getenv("HF_TOKEN")
        self.timeout_s = timeout_s
        self.cache_path = cache_path
        self._cache: Dict[str, Any] = {}
        self._load_cache()

    def _load_cache(self) -> None:
        try:
            with open(self.cache_path, "r", encoding="utf-8") as f:
                self._cache = json.load(f) or {}
        except Exception:
            self._cache = {}

    def _save_cache(self) -> None:
        try:
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump(self._cache, f, ensure_ascii=False)
        except Exception:
            pass

    def _headers(self) -> Dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def _post_with_retry(self, url: str, *, json_body: Any, tries: int = 3, backoff_s: float = 0.6) -> Any:
        last_err: Optional[str] = None
        for i in range(tries):
            try:
                with httpx.Client(timeout=self.timeout_s, follow_redirects=True) as client:
                    r = client.post(url, headers=self._headers(), json=json_body)
                    r.raise_for_status()
                    return r.json()
            except Exception as e:
                last_err = str(e)
                if i < tries - 1:
                    time.sleep(backoff_s * (2 ** i))
        raise RuntimeError(f"POST failed after {tries} tries: {last_err}")

    def feature_extract(self, model: str, text: str) -> List[float]:
        key = f"fe:{model}:{sha16(text)}"
        if key in self._cache:
            return self._cache[key]

        url = f"https://api-inference.huggingface.co/pipeline/feature-extraction/{model}"
        payload = {"inputs": text}

        vec: List[float] = []
        try:
            data = self._post_with_retry(url, json_body=payload)
            if isinstance(data, list) and data and isinstance(data[0], list):
                hidden = len(data[0])
                vec = [0.0] * hidden
                for tok in data:
                    for j, v in enumerate(tok):
                        vec[j] += float(v)
                vec = [v / max(1, len(data)) for v in vec]
            elif isinstance(data, list):
                vec = [float(v) for v in data]
        except Exception:
            # deterministic fallback embedding
            import random
            seed = int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)
            rnd = random.Random(seed)
            vec = [rnd.uniform(-1, 1) for _ in range(384)]

        self._cache[key] = vec
        self._save_cache()
        return vec

    def text_generate(self, model: str, prompt: str, max_new_tokens: int = 256) -> str:
        key = f"tg:{model}:{sha16(prompt)}:{max_new_tokens}"
        if key in self._cache:
            return self._cache[key]

        if not self.token:
            out = mock_llm(prompt)
            self._cache[key] = out
            self._save_cache()
            return out

        url = f"https://api-inference.huggingface.co/models/{model}"
        payload = {
            "inputs": prompt,
            "parameters": {
                "max_new_tokens": max_new_tokens,
                "return_full_text": False,
                "temperature": 0.7,
            },
        }

        try:
            data = self._post_with_retry(url, json_body=payload)
            if isinstance(data, list) and data and isinstance(data[0], dict) and "generated_text" in data[0]:
                out = str(data[0]["generated_text"]).strip()
            else:
                out = json.dumps(data, ensure_ascii=False)
        except Exception:
            out = mock_llm(prompt)

        self._cache[key] = out
        self._save_cache()
        return out


def mock_llm(prompt: str) -> str:
    """Deterministic fallback generator, but context-aware."""
    p = prompt
    low = p.lower()

    def grab(label: str) -> str:
        m = re.search(rf"{label}\s*:\s*(.+)", p, flags=re.IGNORECASE)
        return (m.group(1).strip() if m else "").strip()

    concept = grab("Concept") or "Event"
    hook = grab("Hook") or grab("Gameplay hook") or "PvP"
    channel = grab("Channel") or "meta+tiktok"
    concept_tag = concept if len(concept) <= 48 else (concept[:45] + "…")

    if "creative brief" in low:
        return "\n".join([
            f"- Composition: 16:9 key art, dynamic diagonal clash; show {concept_tag}.",
            "- Characters: 2 opposing guild squads, readable silhouettes; include a boss focal if relevant.",
            f"- UI callouts: '{concept_tag}' + '{hook}' badge + reward icons.",
            "- Text zones: bottom-right CTA safe area; keep background clean for readability.",
            "- Do/Don't: no 'guaranteed/100%' claims; no competitor mentions; avoid ALL CAPS spam.",
        ])

    if "ad copy" in low and ("8" in low or "variants" in low):
        base = [
            f"{concept_tag} is live — enter the {hook}. Play now.",
            f"Rally your guild for {concept_tag}. Dominate the {hook}. Install.",
            f"Weekend push: {hook} battles + upgrades during {concept_tag}. Play now.",
            f"Your guild needs you — climb the {hook} ranks in {concept_tag}. Install.",
            f"Tactical RPG {hook}: build a squad and win in {concept_tag}. Play now.",
            f"Guilds clash. Rewards await. Join {concept_tag} in the {hook}. Install.",
            f"Rank reset: push your best team in the {hook}. Play {concept_tag} now.",
            f"Pick heroes, craft a comp, outplay rivals in {hook}. Install {concept_tag}.",
        ]
        return "\n".join([f"{i+1}) {t}" for i, t in enumerate(base)])

    if "compliance checker" in low:
        return "\n".join([
            "overall_status: PASS",
            "issues:",
            "- No banned claims detected; CTA present.",
            "fixes:",
            "- Shorten some lines to <= 90 chars for Meta/TikTok when possible.",
        ])

    if "a/b test" in low or "test matrix" in low:
        return "\n".join([
            f"Hypothesis: clearer '{hook}' hook + guild angle in '{concept_tag}' reduces CPI on {channel}.",
            "Test matrix: 2 angles (guild pride vs personal skill) x 4 copy styles (short/urgency/reward/tactical).",
            "KPIs: primary=CPI; guardrails=CTR, IPM, D1 retention.",
            "Sample size: ~50k impressions/variant or ~200 installs/variant.",
            "Decision rule: promote variants with CPI -10% vs control and stable CTR; pause losers.",
        ])

    if "slack" in low:
        return f"UA creative pack ready for '{concept_tag}' ({hook}, {channel}). Next: 72h test, promote top-3 winners."

    return "OK"

@dataclass
class DocChunk:
    doc_id: str
    text: str
    emb: List[float]


class TinyRAG:
    def __init__(self, hf: HFClient, embed_model: str):
        self.hf = hf
        self.embed_model = embed_model
        self.chunks: List[DocChunk] = []

    def add_document(self, doc_id: str, text: str):
        for i, ch in enumerate(chunk_text(text)):
            emb = self.hf.feature_extract(self.embed_model, ch)
            self.chunks.append(DocChunk(doc_id=f"{doc_id}#{i}", text=ch, emb=emb))

    def retrieve(self, query: str, top_k: int = 3) -> List[DocChunk]:
        q = self.hf.feature_extract(self.embed_model, query)
        scored = [(cosine(q, c.emb), c) for c in self.chunks]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:top_k]]


# -------------------------
# Agent base
# -------------------------

class Agent:
    name: str
    prompt_version: str

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


# -------------------------
# Agents
# -------------------------

class MetricsAgent(Agent):
    name = "metrics_agent"
    prompt_version = "v1"

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        df: pd.DataFrame = ctx.get("ad_history")
        if df is None or df.empty:
            return {"perf_signals": "No history available."}

        by = df.groupby("channel").agg({
            "impressions": "sum",
            "clicks": "sum",
            "installs": "sum",
            "cpi_usd": "mean",
            "ctr": "mean",
        }).reset_index()

        best = by.sort_values("cpi_usd").iloc[0].to_dict()
        sig = (
            f"Recent signals: best avg CPI channel={best['channel']} (~{best['cpi_usd']:.2f}$). "
            f"CTR range: {by['ctr'].min():.3f}-{by['ctr'].max():.3f}."
        )
        return {"perf_signals": sig}


class BriefAgent(Agent):
    name = "brief_agent"
    prompt_version = "v2"

    def __init__(self, hf: HFClient, text_model: str, max_new_tokens: int):
        self.hf = hf
        self.text_model = text_model
        self.max_new_tokens = max_new_tokens

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        rag: TinyRAG = ctx["rag"]
        chunks = rag.retrieve("brand guidelines must-have must-avoid", top_k=2)

        prompt = (
            "You are an AI Solutions Architect assistant for a game studio.\n"
            "Write a CREATIVE BRIEF for artists for a UA creative.\n"
            "Output exactly 5 bullet points: composition, characters, UI callouts, text zones, do/don't.\n"
            f"Concept: {ctx['concept']}\nHook: {ctx['hook']}\nChannel: {ctx['channel']}\n\n"
            "Guidelines (RAG):\n" + "\n\n".join([c.text for c in chunks])
        )

        ctx["trace"].log(self.name, "prompt", {
            "model": self.text_model,
            "prompt_version": self.prompt_version,
            "hash": sha16(prompt),
        })
        brief = self.hf.text_generate(self.text_model, prompt, max_new_tokens=self.max_new_tokens)
        return {"creative_brief": brief.strip()}


class CopyGenAgent(Agent):
    name = "copygen_agent"
    prompt_version = "v2"

    def __init__(self, hf: HFClient, text_model: str, max_new_tokens: int):
        self.hf = hf
        self.text_model = text_model
        self.max_new_tokens = max_new_tokens

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        rag: TinyRAG = ctx["rag"]
        chunks = rag.retrieve("platform constraints CTA must-avoid", top_k=2)

        prompt = (
            "Generate 8 short AD COPY variants for a mobile game event.\n"
            "Return numbered list 1..8, one line each.\n"
            f"Language: {ctx['lang']}\nConcept: {ctx['concept']}\nGameplay hook: {ctx['hook']}\n"
            f"Performance signals: {ctx.get('perf_signals','')}\n\n"
            "Constraints (RAG):\n" + "\n\n".join([c.text for c in chunks])
        )

        ctx["trace"].log(self.name, "prompt", {
            "model": self.text_model,
            "prompt_version": self.prompt_version,
            "hash": sha16(prompt),
        })

        raw = self.hf.text_generate(self.text_model, prompt, max_new_tokens=self.max_new_tokens)
        lines = [l.strip() for l in raw.splitlines() if l.strip()]

        out: List[str] = []
        for l in lines:
            if re.match(r"^\d+\)", l):
                out.append(l)
            else:
                out.append(f"{len(out)+1}) {l}")
            if len(out) >= 8:
                break

        return {"ad_copies": out[:8]}


class ComplianceAgent(Agent):
    name = "compliance_agent"
    prompt_version = "v2"

    def __init__(self, hf: HFClient, text_model: str, max_new_tokens: int):
        self.hf = hf
        self.text_model = text_model
        self.max_new_tokens = max_new_tokens

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        rag: TinyRAG = ctx["rag"]
        chunks = rag.retrieve("Must-avoid Must-have Platform constraints", top_k=2)
        joined = "\n".join(ctx.get("ad_copies", []))

        prompt = (
            "You are a compliance checker for game marketing copy.\n"
            "Return: overall_status PASS/FAIL + issues + fixes.\n\n"
            "Guidelines (RAG):\n" + "\n\n".join([c.text for c in chunks]) + "\n\n"
            "Ad copies:\n" + joined
        )

        ctx["trace"].log(self.name, "prompt", {
            "model": self.text_model,
            "prompt_version": self.prompt_version,
            "hash": sha16(prompt),
        })

        report = self.hf.text_generate(self.text_model, prompt, max_new_tokens=self.max_new_tokens).strip()

        # deterministic guardrails
        banned = ["guaranteed", "100%", "best game"]
        hits = [b for b in banned if b in joined.lower()]
        rule_scan = "PASS" if not hits else f"FAIL (found: {', '.join(hits)})"

        return {"compliance_report": report, "rule_scan": rule_scan}


class ExperimentPlannerAgent(Agent):
    name = "experiment_planner_agent"
    prompt_version = "v2"

    def __init__(self, hf: HFClient, text_model: str, max_new_tokens: int):
        self.hf = hf
        self.text_model = text_model
        self.max_new_tokens = max_new_tokens

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        prompt = (
            "Create a compact A/B test plan for UA creatives for a game studio.\n"
            f"Channel: {ctx['channel']}\nConcept: {ctx['concept']}\nWe have 8 copy variants.\n\n"
            "Return: Hypothesis, Test matrix, KPIs, Sample size heuristic, Rollout decision rule."
        )

        ctx["trace"].log(self.name, "prompt", {
            "model": self.text_model,
            "prompt_version": self.prompt_version,
            "hash": sha16(prompt),
        })

        plan = self.hf.text_generate(self.text_model, prompt, max_new_tokens=self.max_new_tokens).strip()

        jira_payload = {
            "fields": {
                "project": {"key": "UA"},
                "summary": f"[AI] UA Creative Test: {ctx['concept']}",
                "description": "Auto-generated creative pack.\n\n" + "\n".join(ctx.get("ad_copies", [])),
                "issuetype": {"name": "Task"},
                "labels": ["ai", "ua", "experiment"],
            }
        }

        return {"ab_test_plan": plan, "jira_ticket_payload": jira_payload}


class IntegrationsAgent(Agent):
    name = "integrations_agent"
    prompt_version = "v2"

    def __init__(self, hf: HFClient, text_model: str, max_new_tokens: int):
        self.hf = hf
        self.text_model = text_model
        self.max_new_tokens = max_new_tokens

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        prompt = (
            "Write a short Slack update for UA+Art teams: creative pack ready, next steps.\n"
            f"Concept: {ctx['concept']}\nRule scan: {ctx.get('rule_scan','')}"
        )
        msg = self.hf.text_generate(self.text_model, prompt, max_new_tokens=min(140, self.max_new_tokens)).strip()

        slack_payload = {
            "text": msg,
            "attachments": [
                {"title": "Concept", "text": ctx["concept"]},
                {"title": "Hook", "text": ctx["hook"]},
            ],
        }

        webhook = os.getenv("SLACK_WEBHOOK_URL")
        posted = False
        error = None
        if webhook:
            try:
                with httpx.Client(timeout=15.0) as c:
                    r = c.post(webhook, json=slack_payload)
                    r.raise_for_status()
                posted = True
            except Exception as e:
                error = str(e)

        return {"slack_payload": slack_payload, "slack_posted": posted, "slack_error": error}


class EvaluationAgent(Agent):
    name = "evaluation_agent"
    prompt_version = "v1"

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        copies: List[str] = ctx.get("ad_copies", [])
        hook = (ctx.get("hook") or "").lower()
        banned = ["guaranteed", "100%", "best game"]

        def score_line(line: str) -> Tuple[int, List[str]]:
            reasons: List[str] = []
            text = line
            # strip leading numbering
            text2 = re.sub(r"^\d+\)\s*", "", text).strip()
            n = len(text2)

            score = 100
            if n > 90:
                score -= 20
                reasons.append("over_90_chars")

            if hook and hook not in text2.lower():
                score -= 10
                reasons.append("missing_hook")

            if not ("play now" in text2.lower() or "install" in text2.lower()):
                score -= 15
                reasons.append("missing_CTA")

            low = text2.lower()
            hits = [b for b in banned if b in low]
            if hits:
                score -= 80
                reasons.append("banned_phrase:" + ",".join(hits))

            if text2.isupper():
                score -= 30
                reasons.append("all_caps")

            score = max(0, min(100, score))
            return score, reasons

        scored = []
        for c in copies:
            s, reasons = score_line(c)
            scored.append({"copy": c, "score": s, "reasons": reasons})

        scored.sort(key=lambda x: x["score"], reverse=True)
        top3 = scored[:3]
        return {"evaluation": scored, "top3": top3}


class ReporterAgent(Agent):
    name = "reporter_agent"
    prompt_version = "v2"

    def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        md: List[str] = []
        md.append(f"# Multi-Agent UA Creative Pack: {ctx['concept']}")
        md.append("")
        md.append(f"**Channel:** {ctx['channel']} | **Hook:** {ctx['hook']} | **Lang:** {ctx['lang']}")
        md.append("")

        md.append("## 0) Performance signals (from history)")
        md.append(ctx.get("perf_signals", ""))
        md.append("")

        md.append("## 1) Creative brief (for art team)")
        md.append(ctx.get("creative_brief", ""))
        md.append("")

        md.append("## 2) Ad copy variants")
        for l in ctx.get("ad_copies", []):
            md.append(f"- {l}")
        md.append("")

        md.append("## 3) Compliance")
        md.append(f"**Rule-based scan:** {ctx.get('rule_scan','')}")
        md.append("")
        md.append(ctx.get("compliance_report", ""))
        md.append("")

        md.append("## 4) Experiment plan")
        md.append(ctx.get("ab_test_plan", ""))
        md.append("")

        md.append("## 5) Evaluation (ranking)")
        for row in (ctx.get("top3") or []):
            md.append(f"- **{row['score']}** — {row['copy']} ({', '.join(row['reasons']) or 'ok'})")
        md.append("")

        md.append("## 6) Integration payloads")
        md.append("### Jira ticket payload")
        md.append("```json")
        md.append(json.dumps(ctx.get("jira_ticket_payload", {}), ensure_ascii=False, indent=2))
        md.append("```")
        md.append("")
        md.append("### Slack payload")
        md.append("```json")
        md.append(json.dumps(ctx.get("slack_payload", {}), ensure_ascii=False, indent=2))
        md.append("```")
        md.append("")

        md.append("## 7) Trace / observability")
        md.append(f"Saved trace: {ctx.get('trace_path','')}")
        md.append("")

        if ctx.get("human_review"):
            md.append("## 8) Human-in-the-loop")
            md.append("This run was executed in HITL mode: outputs are prepared for review/approval.")
            md.append(f"Review packet: {ctx.get('review_packet_path','')}")
            md.append("")

        return {"report_markdown": "\n".join(md)}


# -------------------------
# DAG orchestrator (parallel)
# -------------------------

@dataclass
class Node:
    name: str
    deps: List[str]
    fn: Callable[[Dict[str, Any]], Dict[str, Any]]


class DAGOrchestrator:
    def __init__(self, nodes: List[Node], trace: Trace, *, max_run_seconds: int = 20):
        self.nodes = {n.name: n for n in nodes}
        self.trace = trace
        self.max_run_seconds = max_run_seconds

    async def _run_node(self, node: Node, ctx: Dict[str, Any]) -> None:
        t0 = time.time()
        out = await asyncio.to_thread(node.fn, ctx)
        ctx.update(out)
        self.trace.log(node.name, "timing", {"seconds": round(time.time() - t0, 4)})

    async def run(self, ctx: Dict[str, Any]) -> Dict[str, Any]:
        start = time.time()
        done: set[str] = set()

        while len(done) < len(self.nodes):
            if time.time() - start > self.max_run_seconds:
                raise TimeoutError(f"Pipeline exceeded MAX_RUN_SECONDS={self.max_run_seconds}")

            # runnable nodes: not done and all deps satisfied
            runnable = [
                n for n in self.nodes.values()
                if n.name not in done and all(d in done for d in n.deps)
            ]
            if not runnable:
                missing = {n.name: [d for d in n.deps if d not in done] for n in self.nodes.values() if n.name not in done}
                raise RuntimeError(f"DAG deadlock. Missing deps: {missing}")

            # run this layer in parallel
            await asyncio.gather(*[self._run_node(n, ctx) for n in runnable])
            for n in runnable:
                done.add(n.name)

        return ctx


# -------------------------
# Main
# -------------------------

def load_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--concept", required=True)
    ap.add_argument("--hook", required=True)
    ap.add_argument("--channel", default="meta+tiktok")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--assets_dir", default=".")
    ap.add_argument("--human_review", action="store_true")
    args = ap.parse_args()

    max_new_tokens = sgetenv_int("MAX_NEW_TOKENS", 260)
    max_run_seconds = sgetenv_int("MAX_RUN_SECONDS", 20)

    hf_text_model = os.getenv("HF_TEXT_MODEL", "google/flan-t5-large")
    hf_embed_model = os.getenv("HF_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

    hf = HFClient()
    rag = TinyRAG(hf, embed_model=hf_embed_model)

    trace_path = os.path.join(args.assets_dir, "trace.json")
    trace = Trace(trace_path)

    rag.add_document("brand_guidelines", load_text(os.path.join(args.assets_dir, "brand_guidelines.md")))
    event_spec_path = os.path.join(args.assets_dir, "event_spec.md")
    if os.path.exists(event_spec_path):
        rag.add_document("event_spec", load_text(event_spec_path))
    ad_history = pd.read_csv(os.path.join(args.assets_dir, "ad_history.csv"))

    ctx: Dict[str, Any] = {
        "concept": args.concept,
        "hook": args.hook,
        "channel": args.channel,
        "lang": args.lang,
        "rag": rag,
        "ad_history": ad_history,
        "trace": trace,
        "trace_path": trace_path,
        "human_review": bool(args.human_review),
        "budget": {"max_new_tokens": max_new_tokens, "max_run_seconds": max_run_seconds},
    }

    # Instantiate agents
    metrics = MetricsAgent()
    brief = BriefAgent(hf, text_model=hf_text_model, max_new_tokens=max_new_tokens)
    copygen = CopyGenAgent(hf, text_model=hf_text_model, max_new_tokens=max_new_tokens)
    compliance = ComplianceAgent(hf, text_model=hf_text_model, max_new_tokens=max_new_tokens)
    experiment = ExperimentPlannerAgent(hf, text_model=hf_text_model, max_new_tokens=max_new_tokens)
    integrations = IntegrationsAgent(hf, text_model=hf_text_model, max_new_tokens=max_new_tokens)
    evaluation = EvaluationAgent()
    reporter = ReporterAgent()

    # DAG definition (layers run in parallel when possible)
    nodes = [
        Node("metrics", [], metrics.run),
        Node("brief", ["metrics"], brief.run),
        Node("copygen", ["metrics"], copygen.run),
        Node("compliance", ["copygen"], compliance.run),
        Node("experiment", ["copygen"], experiment.run),
        Node("integrations", ["compliance"], integrations.run),
        Node("evaluation", ["copygen"], evaluation.run),
        Node("report", ["brief", "copygen", "compliance", "experiment", "integrations", "evaluation"], reporter.run),
    ]

    orch = DAGOrchestrator(nodes, trace, max_run_seconds=max_run_seconds)

    # Run
    t0 = time.time()
    result = asyncio.run(orch.run(ctx))
    trace.log("orchestrator", "duration", {"seconds": round(time.time() - t0, 4)})

    # HITL: write a review packet for approval workflows
    review_packet_path = None
    if args.human_review:
        review_packet_path = os.path.join(args.assets_dir, "review_packet.json")
        pkt = {
            "concept": args.concept,
            "hook": args.hook,
            "channel": args.channel,
            "top3": result.get("top3", []),
            "rule_scan": result.get("rule_scan"),
            "notes": "Approve top3 copies for launch; if FAIL, edit and re-run.",
        }
        with open(review_packet_path, "w", encoding="utf-8") as f:
            json.dump(pkt, f, ensure_ascii=False, indent=2)
        result["review_packet_path"] = review_packet_path

    out_path = os.path.join(args.assets_dir, "output_report.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(result["report_markdown"])

    trace.flush()

    print("Saved:", out_path)
    print("Trace:", trace_path)
    if review_packet_path:
        print("Review packet:", review_packet_path)


if __name__ == "__main__":
    main()
