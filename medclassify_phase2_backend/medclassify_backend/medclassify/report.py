"""Render an assessment report (dict) as Markdown or save as JSON."""
from __future__ import annotations
import json
from pathlib import Path

BADGE = {"PROPOSED": "PROPOSED", "PROPOSED_LOW_CONFIDENCE": "PROPOSED (low confidence)", "ABSTAINED": "ABSTAINED - no class proposed"}


def to_json(report: dict, path: str | Path | None = None) -> str:
    s = json.dumps(report, indent=2, default=str, ensure_ascii=False)
    if path:
        Path(path).write_text(s, encoding="utf-8")
    return s


def to_markdown(r: dict) -> str:
    p = r["proposal"]
    L = []
    L.append(f"## MedClassify assessment `{r['report_id']}` - {r['device']['name']}")
    L.append(f"**Decision:** {BADGE.get(p['decision_status'], p['decision_status'])}"
             + (f" &nbsp; **Proposed class: {p['proposed_class']}** &nbsp; confidence {p['confidence']:.2f}" if p["proposed_class"] else ""))
    if p.get("conservative_class_if_forced"):
        L.append(f"Candidate classes: {', '.join(p['candidate_classes'])} (most conservative: {p['conservative_class_if_forced']})")
    L.append(f"**Review status:** {r['review']['review_status']}")
    L.append("")
    L.append("**Reasons**")
    L += [f"- {x}" for x in p["reasons"]]

    re_ = r["rule_engine"]
    L.append("\n### Rule engine (MDR 2017, First Schedule)")
    L.append(f"Class: **{re_['class_'] or '-'}** · fully resolved: {re_['resolved']}")
    if re_["applicable"]:
        L.append("\n| Rule | Provision | Class | Facts inferred from text |\n|---|---|---|---|")
        for a in re_["applicable"]:
            L.append(f"| {a['rule']} | {a['heading']} | {a['klass']} | {', '.join(a['inferred_facts']) or '-'} |")
    if re_["superseded"]:
        L.append("\nSuperseded by exceptions: " + "; ".join(f"{s['rule']} → {', '.join(s['superseded_by'])}" for s in re_["superseded"]))
    pend = re_["unresolved_higher_class_rules"] + re_["unresolved_exceptions"]
    if pend:
        L.append("\nUnresolved rules that could change the class: " +
                 "; ".join(f"{u['rule']} (Class {u['klass']})" for u in pend[:8]) + (" ..." if len(pend) > 8 else ""))
    if re_["questions_for_reviewer"]:
        L.append("\n**Questions for the reviewer**")
        L += [f"- `{k}` - {q}" for k, q in list(re_["questions_for_reviewer"].items())[:12]]

    c = r["catalogue"]
    L.append("\n### Official classification lists")
    if c["used"]:
        L.append(f"Best match score {c['best_score']:.2f} · list class: **{c['class_'] or '-'}**" + (f" ({c['basis']})" if c["basis"] else ""))
        L.append("\n| Entry | Device | Class | Source | List date | Score |\n|---|---|---|---|---|---|")
        for m in c["top_matches"]:
            L.append(f"| {m['entry_id']} | {m['device_name']} | {m['risk_class']} | {m['source']} | {m['list_date'] or '-'} | {m['score']:.2f} |")
    else:
        L.append("Catalogue matching disabled for this run.")

    if r["ml"]:
        m = r["ml"]
        L.append("\n### ML model (supporting signal only)")
        L.append(f"Predicted Class {m['predicted']} (p={m['confidence']:.2f}) · probabilities "
                 + ", ".join(f"{k}: {v:.2f}" for k, v in sorted(m["probabilities"].items())))
        tf = m["explanation"]["top_features"][:8]
        if tf:
            L.append(f"Top token contributions to Class {m['explanation']['klass']} ({m['explanation']['method']}): "
                     + ", ".join(f"`{t}` {v:+.2f}" for t, v in tf))

    L.append("\n### Evidence")
    for e in r["evidence"]["provisions"]:
        L.append(f"- **{e['rule']}** - {e['document']} ({e['ref_no']}, {e['version_date']}), p.{e['page']} · {e['version_check']}\n  > {e['excerpt']}")
    if r["evidence"]["retrieved_passages"]:
        L.append("\nRetrieved passages:")
        for e in r["evidence"]["retrieved_passages"][:3]:
            note = f" · {e['version_note']}" if e["version_note"] else ""
            L.append(f"- {e['document']}, p.{e['page']} ({e['version_date']}){note}: _{e['excerpt'][:220]}..._")

    if r["conflicts"]:
        L.append("\n### Conflicts and version checks")
        for x in r["conflicts"]:
            L.append(f"- **{x['type']}**: {x['detail']}")
            for e in x.get("entries", [])[:6]:
                L.append(f"  - {e['risk_class']} · {e['device_name']} · {e['source_file']} p.{e['source_page']} · {e.get('list_date')}")
    if r.get("pathway_note"):
        L.append(f"\n**Pathway note:** {r['pathway_note']}")
    L.append("\n### Limitations")
    L += [f"- {x}" for x in r["limitations"]]
    L.append(f"\n_{r['disclaimer']}_")
    return "\n".join(L)


def record_review(report: dict, reviewer: str, final_class: str | None, decision: str, comments: str = "",
                  log_path: str | Path | None = "review_log.csv") -> dict:
    """Record the qualified reviewer's decision. decision: ACCEPTED | MODIFIED | REJECTED | NEEDS_INFO."""
    from datetime import datetime, timezone
    import csv
    assert decision in {"ACCEPTED", "MODIFIED", "REJECTED", "NEEDS_INFO"}
    report["review"].update(review_status=f"REVIEWED_{decision}", reviewer=reviewer, final_class=final_class,
                            reviewed_on=datetime.now(timezone.utc).isoformat(timespec="seconds"), reviewer_comments=comments)
    if log_path:
        new = not Path(log_path).exists()
        with open(log_path, "a", newline="") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["report_id", "device", "proposed_class", "decision_status", "review_decision", "final_class",
                            "reviewer", "reviewed_on", "comments"])
            w.writerow([report["report_id"], report["device"]["name"], report["proposal"]["proposed_class"],
                        report["proposal"]["decision_status"], decision, final_class, reviewer,
                        report["review"]["reviewed_on"], comments])
    return report
