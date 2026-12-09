"""Read-only reference endpoints: rules, catalogue, evidence, conflicts, documents."""
from __future__ import annotations
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from medclassify import __version__, DISCLAIMER
from medclassify.rules import ALL_RULES, RULES_BY_ID
from medclassify.schema import input_json_schema

from ..deps import get_engine, require_api_key
from ..formspec import form_spec
from ..service import jsonable

public = APIRouter(prefix="/api", tags=["system"])
router = APIRouter(prefix="/api", tags=["reference"], dependencies=[Depends(require_api_key)])


def _records(df: pd.DataFrame) -> list[dict]:
    return jsonable(df.astype(object).where(df.notna(), None).to_dict("records"))


@public.get("/health")
def health(request: Request) -> dict:
    return dict(status="ok", engine_loaded=getattr(request.app.state, "engine", None) is not None)


@router.get("/meta", summary="Engine version, corpus summary and server capabilities")
def meta(engine=Depends(get_engine)) -> dict:
    return dict(engine_version=__version__, policy=engine.settings.policy, corpus=engine.summary,
                dense_retrieval=engine.pipeline.index.dense is not None, llm_narrative_available=engine.llm_available,
                ml_training=engine.pipeline.training_stats, disclaimer=DISCLAIMER)


@router.get("/form-spec", summary="Sections and questions for the device-information form")
def get_form_spec() -> dict:
    return form_spec()


@router.get("/schema/assessment-request", summary="JSON schema of the assessment request")
def get_schema() -> dict:
    return input_json_schema()


def _rule_dict(r, with_text: bool, engine=None):
    d = dict(rule_id=r.rule_id, part=r.part, heading=r.heading,
             klass=r.outcome if isinstance(r.outcome, str) else "same as connected active device",
             facts=r.facts, exceptions=r.overrides, note=r.note or None)
    if with_text and engine is not None:
        p = engine.pipeline.index.provision(r.anchor)
        d["provision"] = dict(version_check=p["status"],
                              latest=None if not p["latest"] else {k: p["latest"][k] for k in ("title", "ref_no", "page", "version_date", "text")},
                              superseded=None if not p["superseded"] else {k: p["superseded"][k] for k in ("title", "ref_no", "page", "version_date")})
    return d


@router.get("/rules", summary="All First Schedule rules encoded in the engine")
def rules(part: Optional[str] = Query(None, pattern="^(I|II)$")) -> list[dict]:
    return [_rule_dict(r, False) for r in ALL_RULES if part is None or r.part == part]


@router.get("/rules/{rule_id}", summary="One rule with its cited provision text in both MDR versions")
def rule(rule_id: str, engine=Depends(get_engine)) -> dict:
    r = RULES_BY_ID.get(rule_id)
    if r is None:
        raise HTTPException(404, f"Unknown rule {rule_id}")
    return jsonable(_rule_dict(r, True, engine))


@router.get("/catalogue/search", summary="Search the official classification lists")
def catalogue_search(q: str = Query(..., min_length=2), purpose: str = "", k: int = Query(10, ge=1, le=50),
                     risk_class: Optional[str] = Query(None, pattern="^(A|B|C|D|NA)$"), engine=Depends(get_engine)) -> list[dict]:
    m = engine.pipeline.matcher.match(q, purpose, k=200 if risk_class else k)
    if risk_class:
        m = m[m.risk_class == risk_class].head(k)
    cols = ["entry_id", "device_name", "intended_use", "risk_class", "category", "source_file", "source_page",
            "list_date", "list_date_source", "name_sim", "score"]
    return _records(m[[c for c in cols if c in m]].round(3))


@router.get("/catalogue/{entry_id}", summary="One catalogue entry, plus other entries for the same device name")
def catalogue_entry(entry_id: str, engine=Depends(get_engine)) -> dict:
    cat = engine.pipeline.catalogue
    row = cat[cat.entry_id == entry_id]
    if row.empty:
        raise HTTPException(404, f"Unknown entry {entry_id}")
    same = cat[(cat.device_key == row.device_key.iloc[0]) & (cat.entry_id != entry_id)]
    return dict(entry=_records(row)[0], same_device_entries=_records(same))


@router.get("/evidence/search", summary="Retrieve cited passages from the regulatory corpus")
def evidence(q: str = Query(..., min_length=3), k: int = Query(8, ge=1, le=30),
             doc_type: Optional[str] = Query(None, description="rules | amendment | guidance | notification"),
             engine=Depends(get_engine)) -> list[dict]:
    hits = engine.pipeline.index.search(q, k=k, doc_types=[doc_type] if doc_type else None)
    return _records(hits)


@router.get("/conflicts", summary="Devices listed with more than one class across or within lists")
def conflicts(conflict_type: Optional[str] = Query(None, pattern="^(cross-list|intra-list)$"), q: Optional[str] = None,
              limit: int = Query(100, ge=1, le=500), engine=Depends(get_engine)) -> dict:
    cc = engine.data["conflicts"]
    if conflict_type:
        cc = cc[cc.conflict_type == conflict_type]
    if q:
        cc = cc[cc.device_name.str.contains(q, case=False, na=False)]
    return dict(total=len(cc), items=_records(cc.head(limit)))


@router.get("/documents", summary="Source registry with version dates and their provenance")
def documents(engine=Depends(get_engine)) -> list[dict]:
    reg = engine.data["registry"].drop(columns=["path"], errors="ignore")
    return _records(reg)


@router.get("/amendments", summary="Amendment notifications and the provisions they touch")
def amendments(engine=Depends(get_engine)) -> list[dict]:
    return _records(engine.data["amendments"])


@router.get("/first-schedule/diff", summary="Clause-level comparison of the 2017 and 2022 First Schedule texts")
def schedule_diff(changed_only: bool = False, engine=Depends(get_engine)) -> list[dict]:
    sd = engine.data["schedule_diff"]
    if changed_only:
        sd = sd[sd.status != "unchanged"]
    return _records(sd)


@router.get("/coverage", summary="Declared vs parsed device counts per list category")
def coverage(engine=Depends(get_engine)) -> list[dict]:
    return _records(engine.data["coverage"])
