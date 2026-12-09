"""Glue between the HTTP layer, the assessment engine and the database."""
from __future__ import annotations
import json
import math
import threading
from pathlib import Path

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from medclassify import __version__ as ENGINE_VERSION
from medclassify.build import load_all
from medclassify.engine import Pipeline
from medclassify.report import to_markdown

from .config import Settings
from .db import Assessment, AuditEvent, Review, new_id, utcnow


def jsonable(obj):
    """Make an engine report safe for a JSON column (numpy scalars, NaN, sets)."""
    def conv(o):
        if isinstance(o, dict):
            return {str(k): conv(v) for k, v in o.items()}
        if isinstance(o, (list, tuple, set)):
            return [conv(v) for v in o]
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating, float)):
            f = float(o)
            return None if math.isnan(f) or math.isinf(f) else f
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, np.ndarray):
            return conv(o.tolist())
        return o
    return conv(obj)


class Engine:
    """Loads the corpus artefacts and the trained pipeline once per process."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.data = load_all(settings.data_dir)
        self.pipeline = Pipeline(self.data["catalogue"], self.data["registry"], self.data["chunks"],
                                 self.data["amendments"], use_dense=settings.use_dense, policy=settings.policy)
        self.summary = json.loads((Path(settings.data_dir) / "build_summary.json").read_text()) \
            if (Path(settings.data_dir) / "build_summary.json").exists() else {}
        self._lock = threading.Lock()
        self._llm = self._make_llm() if settings.anthropic_api_key else None

    def _make_llm(self):
        try:
            import anthropic
        except ImportError:
            return None
        client = anthropic.Anthropic(api_key=self.settings.anthropic_api_key)
        model = self.settings.llm_model

        def llm_fn(prompt: str) -> str:
            msg = client.messages.create(model=model, max_tokens=800, messages=[{"role": "user", "content": prompt}])
            return msg.content[0].text
        return llm_fn

    @property
    def llm_available(self) -> bool:
        return self._llm is not None

    def assess(self, request: dict, use_catalogue: bool = True, narrative_llm: bool = False) -> dict:
        device = {k: v for k, v in request.items() if v is not None}
        with self._lock:   # the pipeline is not mutated by assess(), but keep model swaps (evaluation) safe
            report = self.pipeline.assess(device, use_catalogue=use_catalogue,
                                          llm_fn=self._llm if (narrative_llm and self._llm) else None)
        report["policy"] = self.settings.policy
        return jsonable(report)


# ---------------------------------------------------------------------------
# persistence helpers
# ---------------------------------------------------------------------------
def save_assessment(db: Session, request: dict, report: dict, policy: str, actor: str | None,
                    parent: Assessment | None = None) -> Assessment:
    p = report["proposal"]
    aid = new_id()
    report = {**report, "assessment_id": aid}
    a = Assessment(id=aid, device_name=request["device_name"], decision_status=p["decision_status"],
                   proposed_class=p["proposed_class"], confidence=p["confidence"] or 0.0,
                   engine_version=ENGINE_VERSION, policy=policy, request=request, report=report, created_by=actor,
                   parent_id=parent.id if parent else None, revision=(parent.revision + 1) if parent else 1)
    db.add(a)
    db.flush()
    db.add(AuditEvent(assessment_id=a.id, event="REASSESSED" if parent else "ASSESSED", actor=actor,
                      detail={"decision_status": p["decision_status"], "proposed_class": p["proposed_class"],
                              "parent_id": parent.id if parent else None}))
    db.commit()
    db.refresh(a)
    return a


class ReviewError(ValueError):
    pass


def validate_review(a: Assessment, decision: str, final_class: str | None, comments: str | None):
    """Rules that keep the human-review step meaningful."""
    if decision == "ACCEPTED":
        if a.proposed_class is None:
            raise ReviewError("Nothing to accept: the engine abstained. Use MODIFIED with a final_class and comments, "
                              "or NEEDS_INFO.")
        if final_class not in (None, a.proposed_class):
            raise ReviewError("ACCEPTED must keep the proposed class; use MODIFIED to change it.")
    if decision == "MODIFIED":
        if not final_class:
            raise ReviewError("MODIFIED requires final_class.")
        if not comments or len(comments.strip()) < 10:
            raise ReviewError("MODIFIED requires a justification in comments (at least 10 characters).")
    if decision == "REJECTED" and (not comments or len(comments.strip()) < 10):
        raise ReviewError("REJECTED requires a reason in comments (at least 10 characters).")
    if decision in ("REJECTED", "NEEDS_INFO") and final_class:
        raise ReviewError(f"{decision} cannot set a final_class.")


def add_review(db: Session, a: Assessment, rv: dict) -> Review:
    validate_review(a, rv["decision"], rv.get("final_class"), rv.get("comments"))
    final = rv.get("final_class") or (a.proposed_class if rv["decision"] == "ACCEPTED" else None)
    r = Review(assessment_id=a.id, reviewer=rv["reviewer"], reviewer_role=rv.get("reviewer_role"),
               decision=rv["decision"], final_class=final, comments=rv.get("comments"))
    db.add(r)
    a.review_status = f"REVIEWED_{rv['decision']}"
    a.final_class = final
    reviewed_on = utcnow()
    r.created_at = reviewed_on
    a.report = {**a.report, "review": dict(review_status=a.review_status, reviewer=rv["reviewer"],
                                           reviewer_role=rv.get("reviewer_role"), final_class=final,
                                           reviewer_comments=rv.get("comments"), reviewed_on=reviewed_on.isoformat())}
    db.add(AuditEvent(assessment_id=a.id, event="REVIEWED", actor=rv["reviewer"],
                      detail={"decision": rv["decision"], "final_class": final}))
    db.commit()
    db.refresh(a)
    return r


def stats(db: Session) -> dict:
    by_status = dict(db.execute(select(Assessment.decision_status, func.count()).group_by(Assessment.decision_status)).all())
    by_review = dict(db.execute(select(Assessment.review_status, func.count()).group_by(Assessment.review_status)).all())
    total = sum(by_status.values())
    reviewed = db.execute(select(Assessment.proposed_class, Assessment.final_class)
                          .where(Assessment.final_class.is_not(None), Assessment.proposed_class.is_not(None))).all()
    agree = sum(1 for p, f in reviewed if p == f)
    return dict(total_assessments=total, by_decision_status=by_status, by_review_status=by_review,
                reviewed_with_proposal=len(reviewed),
                reviewer_agreement_rate=round(agree / len(reviewed), 3) if reviewed else None)


def markdown_for(a: Assessment) -> str:
    return to_markdown(a.report)
