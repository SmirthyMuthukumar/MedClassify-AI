"""Hybrid assessment engine: catalogue matching + rule engine + ML, fused under an
explicit abstention policy, producing a traceable assessment report.

Decision policy (deliberately conservative)
-------------------------------------------
* The ML model never decides alone; it can only corroborate or flag disagreement.
* An official-list match and the rule engine are the two primary sources.
* The engine ABSTAINS (no class proposed) when:
    - the primary sources disagree, or the official lists disagree among themselves
      and no reliable version date resolves it;
    - neither primary source yields a class;
    - the only class comes from facts that were inferred from text, not confirmed.
* Every report carries review_status = PENDING_HUMAN_REVIEW.
"""
from __future__ import annotations
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
import pandas as pd

from . import DISCLAIMER, __version__
from .rules import (facts_from_input, infer_facts_from_text, evaluate, CLASS_ORDER, ORDER_CLASS, RULES_BY_ID)
from .retrieval import EvidenceIndex, CatalogueMatcher
from .conflicts import match_conflicts, amendment_currency
from .ml import TextClassifier, training_frame

MATCH_STRONG = 0.90      # name similarity treated as "same device type" (see conflicts.match_conflicts)
MATCH_POSSIBLE = 0.60
ML_STRONG = 0.70         # ML probability considered a strong signal
WEIGHTS = dict(rules=0.45, catalogue=0.40, ml=0.15)


@dataclass
class Pipeline:
    catalogue: pd.DataFrame
    registry: pd.DataFrame
    chunks: pd.DataFrame
    amendments: pd.DataFrame
    use_dense: bool | None = None
    policy: str = "strict"   # "strict": inferred facts never decide; "assisted": inferred rules + confident ML may propose (low confidence)

    def __post_init__(self):
        dates = dict(zip(self.registry.file_name, self.registry.version_date))
        srcs = dict(zip(self.registry.file_name, self.registry.date_source))
        self.catalogue = self.catalogue.assign(
            list_date=self.catalogue.source_file.map(dates).fillna(self.catalogue.list_date),
            list_date_source=self.catalogue.source_file.map(srcs))
        self.index = EvidenceIndex(self.chunks, use_dense=self.use_dense)
        self.matcher = CatalogueMatcher(self.catalogue)
        df, self.training_stats = training_frame(self.catalogue)
        self.model = TextClassifier().fit(df)

    # ------------------------------------------------------------------
    def assess(self, device: dict, use_catalogue: bool = True, exclude_catalogue_ids=None,
               llm_fn=None) -> dict:
        name = device.get("device_name", "")
        purpose = device.get("intended_purpose", "")
        description = device.get("description", "")
        text = f"{name}. {description} {purpose}".strip()

        # 1. facts: user-provided first, then text suggestions for the remaining unknowns
        facts = facts_from_input(device)
        if device.get("infer_from_text", True):
            infer_facts_from_text(text, facts)
        rule_out = evaluate(facts)

        # 2. catalogue
        cat_res = dict(has_match=False, conflict=False)
        matches = pd.DataFrame()
        best_score = 0.0
        if use_catalogue:
            matches = self.matcher.match(name, purpose or description, k=8, exclude_ids=exclude_catalogue_ids)
            cat_res = match_conflicts(matches, MATCH_STRONG, query_name=name)
            if cat_res.get("has_match"):
                best_score = max(e["name_sim"] for e in cat_res["entries"])
        cat_class, cat_basis = None, None
        if cat_res.get("has_match"):
            if not cat_res["conflict"]:
                cat_class, cat_basis = cat_res["classes"][0], "official list match"
            elif cat_res.get("latest_version_class"):
                cat_class, cat_basis = cat_res["latest_version_class"], "latest-dated list among conflicting entries"
        if not cat_res.get("has_match"):
            best_score = float(matches.name_sim.iloc[0]) if len(matches) else 0.0

        # 3. ML (not applicable to IVD: no IVD devices in the training lists)
        is_ivd = facts.get("is_ivd") is True
        ml = None
        if not is_ivd:
            probs = self.model.predict_proba(text)
            ml_class = max(probs, key=probs.get)
            ml = dict(probabilities=probs, predicted=ml_class, confidence=probs[ml_class],
                      explanation=self.model.explain(text, ml_class))

        # 4. fusion + abstention
        decision = self._decide(rule_out, cat_class, cat_basis, cat_res, best_score, ml, is_ivd)

        # 5. evidence
        evidence = self._evidence(rule_out, decision, text)
        conflicts = self._conflicts(rule_out, cat_res, cat_class, ml, decision)

        report = dict(
            report_id=str(uuid.uuid4())[:8], generated_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            engine_version=__version__,
            device=dict(name=name, description=description, intended_purpose=purpose),
            facts=[dict(fact=k, value=v, source=facts.provenance.get(k, "user")) for k, v in facts.values.items()],
            proposal=decision,
            rule_engine=dict(
                class_=rule_out["rule_class"], resolved=rule_out["resolved"], deciding_rules=rule_out["deciding_rules"],
                applicable=[dict(rule=x.rule_id, heading=x.heading, klass=x.klass, inferred_facts=x.inferred_facts_used)
                            for x in rule_out["applicable"]],
                superseded=[dict(rule=x.rule_id, superseded_by=x.superseded_by) for x in rule_out["all_results"].values()
                            if x.status == "SUPERSEDED"],
                unresolved_higher_class_rules=[dict(rule=x.rule_id, heading=x.heading, klass=x.klass, missing=x.missing_facts)
                                               for x in rule_out["unresolved_higher"]],
                unresolved_exceptions=[dict(rule=x.rule_id, heading=x.heading, klass=x.klass, missing=x.missing_facts)
                                       for x in rule_out["unresolved_exceptions"]],
                questions_for_reviewer=rule_out["missing_questions"]),
            catalogue=dict(used=use_catalogue, best_score=round(best_score, 3), class_=cat_class, basis=cat_basis,
                           conflict=cat_res.get("conflict", False),
                           analogues=cat_res.get("analogues", []),
                           top_matches=[dict(entry_id=r.entry_id, device_name=r.device_name, risk_class=r.risk_class,
                                             source=f"{r.source_file} p.{r.source_page}", list_date=r.list_date,
                                             score=round(float(r.score), 3)) for r in matches.head(5).itertuples()]),
            ml=None if ml is None else dict(predicted=ml["predicted"], confidence=round(ml["confidence"], 3),
                                            probabilities={k: round(v, 3) for k, v in ml["probabilities"].items()},
                                            explanation=ml["explanation"]),
            evidence=evidence,
            conflicts=conflicts,
            pathway_note=self._pathway(decision.get("proposed_class"), device),
            limitations=self._limitations(is_ivd, rule_out, decision),
            review=dict(review_status="PENDING_HUMAN_REVIEW", reviewer=None, reviewed_on=None, final_class=None,
                        reviewer_comments=None),
            disclaimer=DISCLAIMER,
        )
        report["narrative"] = self._narrative(report, llm_fn)
        return report

    # ------------------------------------------------------------------
    def _decide(self, rule_out, cat_class, cat_basis, cat_res, best_score, ml, is_ivd):
        rc = rule_out["rule_class"]
        rule_resolved = rule_out["resolved"]
        rule_inferred_only = bool(rc) and bool(rule_out["inferred_in_decision"])
        ml_class = ml["predicted"] if ml else None
        ml_conf = ml["confidence"] if ml else 0.0
        reasons, status, proposed = [], None, None

        # score: agreement-weighted support for each class
        support = {c: 0.0 for c in "ABCD"}
        if rc:
            support[rc] += WEIGHTS["rules"] * (1.0 if rule_resolved else 0.6) * (0.6 if rule_inferred_only else 1.0)
        if cat_class:
            support[cat_class] += WEIGHTS["catalogue"] * min(1.0, best_score) * (0.7 if cat_res.get("conflict") else 1.0)
        if ml_class:
            support[ml_class] += WEIGHTS["ml"] * ml_conf
        total = sum(support.values()) or 1.0

        if cat_res.get("conflict") and not cat_res.get("latest_version_class"):
            status = "ABSTAINED"
            reasons.append("Official classification lists give conflicting classes for the matched device "
                           f"({', '.join(cat_res['classes'])}) and no reliable version date resolves the conflict.")
        elif rc and cat_class and rc != cat_class and not self._compatible(rule_out, cat_class):
            status = "ABSTAINED"
            reasons.append(f"Rule engine gives Class {rc} but the official list gives Class {cat_class}; "
                           "the inputs or the list entry must be checked by a reviewer.")
        elif cat_class and (rc is None or rc == cat_class or self._compatible(rule_out, cat_class)):
            proposed = cat_class
            if rc == cat_class and rule_resolved:
                status = "PROPOSED"
                reasons.append(f"Official list ({cat_basis}) and rule engine agree on Class {proposed}.")
            else:
                status = "PROPOSED_LOW_CONFIDENCE" if cat_res.get("conflict") else "PROPOSED"
                reasons.append(f"Class {proposed} from {cat_basis} (similarity {best_score:.2f}).")
                if rc and rc != cat_class:
                    reasons.append(f"Rule engine currently gives Class {rc} but unresolved rules could give Class "
                                   f"{cat_class}; consistent with the list, pending the reviewer questions.")
                elif rc is None or not rule_resolved:
                    reasons.append("Rule engine could not fully resolve the class from the information given; "
                                   "answer the reviewer questions to confirm.")
            if cat_res.get("conflict"):
                reasons.append("Older list entries give a different class; latest-dated entry used - verify the dates.")
        elif rc:
            if rule_inferred_only and self.policy == "assisted" and ml_class == rc and ml_conf >= ML_STRONG:
                status, proposed = "PROPOSED_LOW_CONFIDENCE", rc
                reasons.append(f"Rule engine gives Class {rc} from facts inferred from the text "
                               f"({', '.join(rule_out['inferred_in_decision'])}) and the ML model independently agrees "
                               f"(p={ml_conf:.2f}); confirm the inferred facts.")
            elif rule_inferred_only:
                status = "ABSTAINED"
                reasons.append(f"Rule engine gives Class {rc}, but only through facts inferred from the text "
                               f"({', '.join(rule_out['inferred_in_decision'])}); these must be confirmed.")
            elif not rule_resolved:
                status = "PROPOSED_LOW_CONFIDENCE"
                proposed = rc
                reasons.append(f"Rule engine gives at least Class {rc}, but higher-class or exception rules remain "
                               "unresolved; the class may change once the reviewer questions are answered.")
            else:
                status, proposed = "PROPOSED", rc
                reasons.append(f"Rule engine resolves Class {rc} via {', '.join(rule_out['deciding_rules'])}; "
                               "no matching official list entry.")
            if ml_class and ml_class != rc and ml_conf >= ML_STRONG:
                status = "PROPOSED_LOW_CONFIDENCE" if status == "PROPOSED" else status
                reasons.append(f"ML model disagrees (Class {ml_class}, p={ml_conf:.2f}).")
        else:
            status = "ABSTAINED"
            reasons.append("Neither the rule engine nor an official list match yields a class.")
            if ml_class:
                reasons.append(f"ML suggestion (Class {ml_class}, p={ml_conf:.2f}) is shown for information only and "
                               "is not used to propose a class.")

        if proposed and ml_class and ml_class != proposed and ml_conf >= ML_STRONG and status == "PROPOSED" and cat_class:
            reasons.append(f"Note: ML model suggests Class {ml_class} (p={ml_conf:.2f}).")
        candidates = sorted({c for c in [rc, cat_class, ml_class] if c}, key=lambda c: CLASS_ORDER[c])
        conservative = max(candidates, key=lambda c: CLASS_ORDER[c]) if candidates else None
        return dict(decision_status=status, proposed_class=proposed,
                    confidence=round(support[proposed] / total * min(1.0, sum(support.values()) / sum(WEIGHTS.values())), 3)
                    if proposed else 0.0,
                    support={k: round(v, 3) for k, v in support.items() if v},
                    candidate_classes=candidates,
                    conservative_class_if_forced=conservative if status == "ABSTAINED" else None,
                    reasons=reasons)

    @staticmethod
    def _compatible(rule_out, klass):
        """An unresolved rule outcome is compatible with `klass` if an unresolved higher-class
        rule or an unresolved exception could produce exactly that class."""
        if rule_out["resolved"]:
            return rule_out["rule_class"] == klass
        pend = rule_out["unresolved_higher"] + rule_out["unresolved_exceptions"]
        return any(x.klass == klass for x in pend)

    def _evidence(self, rule_out, decision, text):
        prov = []
        for rid in rule_out["deciding_rules"] + [x.rule_id for x in rule_out["unresolved_higher"][:3]]:
            p = self.index.provision(RULES_BY_ID[rid].anchor)
            if p["latest"]:
                prov.append(dict(rule=rid, document=p["latest"]["title"], ref_no=p["latest"]["ref_no"],
                                 page=p["latest"]["page"], version_date=p["latest"]["version_date"],
                                 version_check=p["status"], excerpt=_excerpt(p["latest"]["text"], p["anchor"])))
        q = text
        if decision.get("proposed_class"):
            q += f" Class {decision['proposed_class']}"
        ret = self.index.search(q, k=5)
        retrieved = [dict(document=r.title, ref_no=r.ref_no, page=r.page, version_date=r.version_date,
                          date_source=r.date_source, version_note=r.version_note, score=round(r.fused, 4),
                          excerpt=r.text[:400]) for r in ret.itertuples()]
        return dict(provisions=prov, retrieved_passages=retrieved)

    def _conflicts(self, rule_out, cat_res, cat_class, ml, decision):
        out = []
        if cat_res.get("conflict"):
            out.append(dict(type="catalogue", detail="Matched official list entries disagree",
                            classes=cat_res["classes"],
                            latest_version_class=cat_res.get("latest_version_class"),
                            entries=[{k: (round(v, 3) if isinstance(v, float) else v) for k, v in e.items()}
                                     for e in cat_res["entries"]]))
        rc = rule_out["rule_class"]
        if rc and cat_class and rc != cat_class:
            out.append(dict(type="rules_vs_catalogue", detail=f"Rule engine Class {rc} vs official list Class {cat_class}"))
        if ml and decision.get("proposed_class") and ml["predicted"] != decision["proposed_class"]:
            out.append(dict(type="ml_disagreement", detail=f"ML predicts Class {ml['predicted']} (p={ml['confidence']:.2f})"))
        for a in amendment_currency(self.amendments):
            out.append(dict(type="document_version", detail=f"{a['ref_no']} ({a['date']}): {a['note']}",
                            affects_classification=a["affects_classification"]))
        return out

    def _pathway(self, klass, device):
        if klass != "A":
            return None
        sterile, measuring = device.get("sterile"), device.get("measuring_function")
        if sterile is False and measuring is False:
            hit = self.index.search("Class A non-sterile and non-measuring medical device registration Chapter IIIB", k=1)
            cite = f"{hit.title.iloc[0]}, p.{hit.page.iloc[0]}" if len(hit) else "MDR 2017 Chapter IIIB"
            return ("Class A non-sterile and non-measuring: the classification list notes that such devices are exempt "
                    f"from specified chapters subject to registration under Chapter IIIB ({cite}). Verify current applicability.")
        if sterile is None or measuring is None:
            return "Class A: state whether the device is sterile and/or has a measuring function - this changes the regulatory pathway."
        return "Class A sterile and/or measuring device: the Class A (non-sterile, non-measuring) exemption does not apply."

    def _limitations(self, is_ivd, rule_out, decision):
        lim = []
        if is_ivd:
            lim.append("IVD device: the classification lists in this corpus contain no IVD entries, so catalogue matching "
                       "and the ML model do not apply; the assessment relies on Part II rules only.")
        if rule_out["inferred_in_decision"]:
            lim.append("Some facts were inferred from free text (" + ", ".join(rule_out["inferred_in_decision"]) +
                       ") and must be confirmed.")
        if any(x.status == "UNRESOLVED" for x in rule_out["all_results"].values()):
            lim.append("Not all rules could be evaluated from the information provided.")
        lim.append("Classification-list dates partly come from PDF metadata and are not authoritative.")
        lim.append("The Rheumatology section of the category-wise list is a scanned image and was not machine-parsed.")
        return lim

    def _narrative(self, report, llm_fn=None):
        p = report["proposal"]
        if llm_fn is not None:
            ctx = json.dumps({k: report[k] for k in ("device", "proposal", "rule_engine", "catalogue", "conflicts")},
                             default=str)[:12000]
            ev = "\n".join(f"[{e['document']} p.{e['page']}] {e['excerpt']}" for e in report["evidence"]["provisions"])
            prompt = ("You are drafting a regulatory assessment summary for human review. Use ONLY the facts and evidence "
                      "below. Do not add a class that is not in the proposal. Cite documents as [title p.N]. If the "
                      "status is ABSTAINED, explain why and what is needed.\n\nASSESSMENT:\n" + ctx + "\n\nEVIDENCE:\n" + ev)
            try:
                return dict(method="llm", text=llm_fn(prompt))
            except Exception as e:
                pass
        lines = [f"Status: {p['decision_status']}" + (f" - proposed Class {p['proposed_class']}" if p["proposed_class"] else "")]
        lines += p["reasons"]
        if report["rule_engine"]["deciding_rules"]:
            lines.append("Deciding provisions: " + ", ".join(
                f"{e['rule']} ({e['document']}, p.{e['page']})" for e in report["evidence"]["provisions"]
                if e["rule"] in report["rule_engine"]["deciding_rules"]))
        if report["rule_engine"]["questions_for_reviewer"]:
            lines.append(f"{len(report['rule_engine']['questions_for_reviewer'])} open question(s) for the reviewer.")
        return dict(method="template", text=" ".join(lines))


def _excerpt(text, anchor, width=420):
    import re
    t = re.sub(r"\s+", " ", text)
    i = t.lower().find(re.sub(r"\s+", " ", anchor.lower()))
    if i < 0:
        return t[:width]
    s = max(0, i - width // 2)
    return ("..." if s else "") + t[s:s + width] + "..."
