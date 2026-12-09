from __future__ import annotations
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..db import Assessment, AuditEvent
from ..deps import get_db, get_engine, require_api_key
from ..schemas import AssessmentOut, AssessmentRequest, AssessmentSummary, Page, ReassessRequest, ReviewOut, ReviewRequest
from ..service import ReviewError, add_review, markdown_for, save_assessment, stats

router = APIRouter(prefix="/api", tags=["assessments"], dependencies=[Depends(require_api_key)])


def _get(db: Session, aid: str) -> Assessment:
    a = db.execute(select(Assessment).options(selectinload(Assessment.reviews)).where(Assessment.id == aid)).scalar_one_or_none()
    if a is None:
        raise HTTPException(404, f"Assessment {aid} not found")
    return a


@router.post("/assessments/preview", summary="Run an assessment without saving it (live form preview)")
def preview(req: AssessmentRequest, use_catalogue: bool = True, engine=Depends(get_engine)) -> dict:
    return engine.assess(req.model_dump(), use_catalogue=use_catalogue)


@router.post("/assessments", response_model=AssessmentOut, status_code=201, summary="Assess a device and save the report")
def create(req: AssessmentRequest, use_catalogue: bool = True, narrative_llm: bool = False,
           created_by: Optional[str] = Query(None, max_length=120),
           db: Session = Depends(get_db), engine=Depends(get_engine)):
    body = req.model_dump()
    report = engine.assess(body, use_catalogue=use_catalogue, narrative_llm=narrative_llm)
    return save_assessment(db, body, report, engine.settings.policy, created_by)


@router.get("/assessments", response_model=Page, summary="List assessments (newest first)")
def list_(decision_status: Optional[str] = None, review_status: Optional[str] = None,
          q: Optional[str] = Query(None, description="Search device name"),
          latest_only: bool = Query(True, description="Hide revisions that were superseded by a re-assessment"),
          limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    stmt = select(Assessment)
    if decision_status:
        stmt = stmt.where(Assessment.decision_status == decision_status)
    if review_status:
        stmt = stmt.where(Assessment.review_status == review_status)
    if q:
        stmt = stmt.where(Assessment.device_name.ilike(f"%{q}%"))
    if latest_only:
        child = select(Assessment.parent_id).where(Assessment.parent_id.is_not(None))
        stmt = stmt.where(Assessment.id.not_in(child))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = db.execute(stmt.order_by(Assessment.created_at.desc()).limit(limit).offset(offset)).scalars().all()
    return Page(total=total, limit=limit, offset=offset, items=[AssessmentSummary.model_validate(i) for i in items])


@router.get("/assessments/{aid}", response_model=AssessmentOut)
def get(aid: str, db: Session = Depends(get_db)):
    return _get(db, aid)


@router.get("/assessments/{aid}/report.md", response_class=PlainTextResponse, summary="Report as Markdown")
def report_md(aid: str, db: Session = Depends(get_db)):
    return PlainTextResponse(markdown_for(_get(db, aid)), media_type="text/markdown; charset=utf-8")


@router.get("/assessments/{aid}/questions", summary="Open questions that would resolve pending rules")
def questions(aid: str, db: Session = Depends(get_db)) -> dict:
    a = _get(db, aid)
    re_ = a.report["rule_engine"]
    return dict(assessment_id=a.id, questions=[dict(fact=k, question=v) for k, v in re_["questions_for_reviewer"].items()],
                unresolved_rules=re_["unresolved_higher_class_rules"] + re_["unresolved_exceptions"],
                inferred_facts=[f for f in a.report["facts"] if str(f["source"]).startswith("inferred")])


@router.post("/assessments/{aid}/reassess", response_model=AssessmentOut, status_code=201,
             summary="Answer open questions / correct facts and re-run; creates a new revision linked to the parent")
def reassess(aid: str, body: ReassessRequest, use_catalogue: bool = True, db: Session = Depends(get_db),
             engine=Depends(get_engine)):
    parent = _get(db, aid)
    merged = dict(parent.request)
    for k, v in body.updates.items():
        merged[k] = v
    try:
        req = AssessmentRequest(**merged)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))
    data = req.model_dump()
    report = engine.assess(data, use_catalogue=use_catalogue)
    return save_assessment(db, data, report, engine.settings.policy, body.created_by, parent=parent)


@router.get("/assessments/{aid}/history", response_model=list[AssessmentSummary], summary="All revisions of this assessment")
def history(aid: str, db: Session = Depends(get_db)):
    a = _get(db, aid)
    root = a
    while root.parent_id:
        root = _get(db, root.parent_id)
    chain, frontier = [root], [root.id]
    while frontier:
        kids = db.execute(select(Assessment).where(Assessment.parent_id.in_(frontier))).scalars().all()
        chain += kids
        frontier = [k.id for k in kids]
    return sorted(chain, key=lambda x: (x.revision, x.created_at))


@router.post("/assessments/{aid}/reviews", response_model=ReviewOut, status_code=201,
             summary="Record the qualified reviewer's decision")
def review(aid: str, body: ReviewRequest, db: Session = Depends(get_db)):
    a = _get(db, aid)
    try:
        return add_review(db, a, body.model_dump())
    except ReviewError as e:
        raise HTTPException(422, str(e))


@router.get("/assessments/{aid}/audit", summary="Audit trail for an assessment")
def audit(aid: str, db: Session = Depends(get_db)) -> list[dict]:
    _get(db, aid)
    ev = db.execute(select(AuditEvent).where(AuditEvent.assessment_id == aid).order_by(AuditEvent.at, AuditEvent.id)).scalars()
    return [dict(event=e.event, actor=e.actor, detail=e.detail, at=e.at.isoformat()) for e in ev]


@router.get("/stats", summary="Counts by decision and review status; reviewer agreement with proposals")
def get_stats(db: Session = Depends(get_db)) -> dict:
    return stats(db)
