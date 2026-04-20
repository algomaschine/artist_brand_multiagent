# Nexters / GDEV multi-agent UA pipeline (runnable)

This is a **fully runnable** multi-agent pipeline aligned with an AI Solutions Architect role.

## What it does
Input: in-game event concept + gameplay hook + target channel.
Output:
- creative brief for art
- 8 ad copy variants
- compliance report (LLM + deterministic guardrails)
- A/B plan
- integration payloads (Jira JSON + Slack payload)
- evaluation/ranking (top-3)
- trace.json (observability)
- optional HITL packet (review_packet.json)

## Install
**Python:** 3.10+ recommended

```bash
python -m venv .venv
# mac/linux
source .venv/bin/activate
# windows
# .venv\Scripts\activate

pip install -r requirements.txt
```

## Run
```bash
python main.py   --concept "Spring Guild Wars: Titan Siege"   --hook "PvP Arena"   --channel "meta+tiktok"   --lang en   --assets_dir .
```

### Human-in-the-loop (approval packet)
```bash
python main.py --concept "..." --hook "..." --assets_dir . --human_review
```

### Render diagrams (Mermaid -> PNG via API)
```bash
python render_diagrams.py --out_dir .
```

## Using real open models (HuggingFace)
This demo uses HuggingFace Inference API.

```bash
export HF_TOKEN="<your_hf_token>"              # optional but recommended
export HF_TEXT_MODEL="google/flan-t5-large"     # or another text-gen model
export HF_EMBED_MODEL="sentence-transformers/all-MiniLM-L6-v2"
```

If `HF_TOKEN` is not set, the pipeline still runs using a deterministic fallback generator
(so it’s always runnable), but you can switch to real open models by setting the token.

## Optional Slack
```bash
export SLACK_WEBHOOK_URL="https://hooks.slack.com/..."
```

## Files
- `CASE_ru.md` – case write-up (RU)
- `main.py` – pipeline
- `render_diagrams.py` – PNG diagrams via API
- `output_report.md` – generated artifact
- `trace.json` – trace/timings
- `review_packet.json` – HITL packet (if enabled)
- `diagram_*.png` – diagrams
