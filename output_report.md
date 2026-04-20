# Multi-Agent UA Creative Pack: Spring Guild Wars: Titan Siege

**Channel:** meta+tiktok | **Hook:** PvP Arena | **Lang:** en

## 0) Performance signals (from history)
Recent signals: best avg CPI channel=tiktok (~1.77$). CTR range: 0.019-0.021.

## 1) Creative brief (for art team)
- Composition: 16:9 key art, dynamic diagonal clash; show Spring Guild Wars: Titan Siege.
- Characters: 2 opposing guild squads, readable silhouettes; include a boss focal if relevant.
- UI callouts: 'Spring Guild Wars: Titan Siege' + 'PvP Arena' badge + reward icons.
- Text zones: bottom-right CTA safe area; keep background clean for readability.
- Do/Don't: no 'guaranteed/100%' claims; no competitor mentions; avoid ALL CAPS spam.

## 2) Ad copy variants
- 1) Spring Guild Wars: Titan Siege is live — enter the PvP Arena. Play now.
- 2) Rally your guild for Spring Guild Wars: Titan Siege. Dominate the PvP Arena. Install.
- 3) Weekend push: PvP Arena battles + upgrades during Spring Guild Wars: Titan Siege. Play now.
- 4) Your guild needs you — climb the PvP Arena ranks in Spring Guild Wars: Titan Siege. Install.
- 5) Tactical RPG PvP Arena: build a squad and win in Spring Guild Wars: Titan Siege. Play now.
- 6) Guilds clash. Rewards await. Join Spring Guild Wars: Titan Siege in the PvP Arena. Install.
- 7) Rank reset: push your best team in the PvP Arena. Play Spring Guild Wars: Titan Siege now.
- 8) Pick heroes, craft a comp, outplay rivals in PvP Arena. Install Spring Guild Wars: Titan Siege.

## 3) Compliance
**Rule-based scan:** PASS

overall_status: PASS
issues:
- No banned claims detected; CTA present.
fixes:
- Shorten some lines to <= 90 chars for Meta/TikTok when possible.

## 4) Experiment plan
Hypothesis: clearer gameplay hook (PvP Arena) + guild angle reduces CPI.
Test matrix: 2 angles (guild pride vs personal skill) x 4 copy styles (short/urgency/reward/tactical).
KPIs: primary=CPI; guardrails=CTR, IPM, D1 retention.
Sample size: ~50k impressions/variant or ~200 installs/variant.
Decision rule: promote variants with CPI -10% vs control and stable CTR.

## 5) Evaluation (ranking)
- **100** — 1) Spring Guild Wars: Titan Siege is live — enter the PvP Arena. Play now. (ok)
- **100** — 2) Rally your guild for Spring Guild Wars: Titan Siege. Dominate the PvP Arena. Install. (ok)
- **100** — 5) Tactical RPG PvP Arena: build a squad and win in Spring Guild Wars: Titan Siege. Play now. (ok)

## 6) Integration payloads
### Jira ticket payload
```json
{
  "fields": {
    "project": {
      "key": "UA"
    },
    "summary": "[AI] UA Creative Test: Spring Guild Wars: Titan Siege",
    "description": "Auto-generated creative pack.\n\n1) Spring Guild Wars: Titan Siege is live — enter the PvP Arena. Play now.\n2) Rally your guild for Spring Guild Wars: Titan Siege. Dominate the PvP Arena. Install.\n3) Weekend push: PvP Arena battles + upgrades during Spring Guild Wars: Titan Siege. Play now.\n4) Your guild needs you — climb the PvP Arena ranks in Spring Guild Wars: Titan Siege. Install.\n5) Tactical RPG PvP Arena: build a squad and win in Spring Guild Wars: Titan Siege. Play now.\n6) Guilds clash. Rewards await. Join Spring Guild Wars: Titan Siege in the PvP Arena. Install.\n7) Rank reset: push your best team in the PvP Arena. Play Spring Guild Wars: Titan Siege now.\n8) Pick heroes, craft a comp, outplay rivals in PvP Arena. Install Spring Guild Wars: Titan Siege.",
    "issuetype": {
      "name": "Task"
    },
    "labels": [
      "ai",
      "ua",
      "experiment"
    ]
  }
}
```

### Slack payload
```json
{
  "text": "Creative pack ready: brief + copies + compliance + A/B plan. Next: launch 72h test, promote winners.",
  "attachments": [
    {
      "title": "Concept",
      "text": "Spring Guild Wars: Titan Siege"
    },
    {
      "title": "Hook",
      "text": "PvP Arena"
    }
  ]
}
```

## 7) Trace / observability
Saved trace: ./nexters_multiagent_case/trace.json

## 8) Human-in-the-loop
This run was executed in HITL mode: outputs are prepared for review/approval.
Review packet: 
