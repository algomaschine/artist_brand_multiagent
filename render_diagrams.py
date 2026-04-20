"""Render diagrams to PNG via Kroki (Mermaid -> PNG).

Creates:
- diagram_architecture.png
- diagram_sequence.png
- diagram_dag.png

Run:
  python render_diagrams.py --out_dir .
"""

import os
import argparse
import httpx


def kroki_mermaid_png(mermaid: str, out_path: str):
    url = "https://kroki.io/mermaid/png"
    with httpx.Client(timeout=60.0, follow_redirects=True) as c:
        r = c.post(url, content=(mermaid.strip() + "\n").encode('utf-8'), headers={"Content-Type": "text/plain"})
        r.raise_for_status()
        with open(out_path, "wb") as f:
            f.write(r.content)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out_dir", default=".")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    # Keep labels simple: Kroki Mermaid parser is strict about parentheses in [] labels.
    arch = """flowchart LR
  A[Event concept + channel + hook] --> O[Orchestrator DAG]
  G[brand_guidelines.md] --> O
  H[ad_history.csv] --> M[MetricsAgent]
  M --> O

  O --> RAG[Tiny RAG top-k]
  RAG --> EMB[HF embeddings]

  O --> B[BriefAgent] --> R[Reporter]
  O --> C[CopyGenAgent] --> D[ComplianceAgent] --> I[IntegrationsAgent] --> R
  C --> E[ExperimentPlannerAgent] --> R
  C --> V[EvaluationAgent] --> R

  B --> TXT[HF text gen optional]
  C --> TXT
  D --> TXT
  E --> TXT
  I --> TXT

  R --> OUT[output_report files + trace]
"""

    seq = """sequenceDiagram
  autonumber
  participant UA as UA Manager
  participant Orch as Orchestrator DAG
  participant RAG as Tiny RAG
  participant HFEmb as HF Embeddings
  participant HFTxt as HF Text Model

  UA->>Orch: concept + hook + channel
  Orch->>RAG: retrieve guidelines/signals
  RAG->>HFEmb: embed(query)
  HFEmb-->>RAG: vector
  RAG-->>Orch: top-k context

  par brief and copygen
    Orch->>HFTxt: creative brief
    HFTxt-->>Orch: brief
  and
    Orch->>HFTxt: generate 8 copies
    HFTxt-->>Orch: variants
  end

  par compliance and experiment and evaluation
    Orch->>HFTxt: compliance check
    HFTxt-->>Orch: report
  and
    Orch->>HFTxt: A/B plan
    HFTxt-->>Orch: plan
  and
    Orch->>Orch: score and rank variants
  end

  Orch-->>UA: markdown pack + Jira/Slack payloads
"""

    dag = """flowchart TD
  Start([Start]) --> Metrics[metrics]
  Metrics --> Brief[brief]
  Metrics --> CopyGen[copygen]

  CopyGen --> Compliance[compliance]
  CopyGen --> Experiment[experiment]
  CopyGen --> Eval[evaluation]

  Compliance --> Integrations[integrations]

  Brief --> Report[report]
  CopyGen --> Report
  Compliance --> Report
  Experiment --> Report
  Integrations --> Report
  Eval --> Report

  Report --> Done([Done])
"""

    kroki_mermaid_png(arch, os.path.join(args.out_dir, "diagram_architecture.png"))
    kroki_mermaid_png(seq, os.path.join(args.out_dir, "diagram_sequence.png"))
    kroki_mermaid_png(dag, os.path.join(args.out_dir, "diagram_dag.png"))

    print("Saved diagrams to", args.out_dir)


if __name__ == "__main__":
    main()
