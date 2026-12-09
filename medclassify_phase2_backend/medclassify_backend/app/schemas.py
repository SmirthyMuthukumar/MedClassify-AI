"""Pydantic request/response models. The assessment request is generated from the rule
engine's fact list, so the API contract can never drift from what the engine evaluates."""
from __future__ import annotations
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, create_model, field_validator

from medclassify.rules import CATEGORICAL, BOOLEAN_FACTS

RiskClass = Literal["A", "B", "C", "D"]


def _fact_fields() -> dict:
    fields: dict[str, Any] = {}
    for k, vals in CATEGORICAL.items():
        if vals == [True, False]:
            fields[k] = (Optional[bool], Field(None))
        else:
            fields[k] = (Optional[Literal[tuple(vals)]], Field(None))  # type: ignore[valid-type]
    for k, q in BOOLEAN_FACTS.items():
        fields[k] = (Optional[bool], Field(None, description=q))
    return fields


class _RequestBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_name: str = Field(..., min_length=2, max_length=300, description="Device name as stated by the manufacturer")
    description: Optional[str] = Field(None, max_length=5000)
    intended_purpose: Optional[str] = Field(None, max_length=5000)
    duration_minutes: Optional[float] = Field(None, ge=0, description="Intended continuous use in minutes")
    power_source: Optional[Literal["none", "battery", "mains", "other"]] = None
    body_contact: Optional[str] = Field(None, max_length=300)
    sterile: Optional[bool] = None
    measuring_function: Optional[bool] = None
    infer_from_text: bool = Field(True, description="Suggest unknown facts from the text (always flagged as inferred)")

    @field_validator("device_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


AssessmentRequest = create_model("AssessmentRequest", __base__=_RequestBase, **_fact_fields())


class AssessOptions(BaseModel):
    use_catalogue: bool = True
    narrative_llm: bool = Field(False, description="Draft the narrative with the configured LLM (if enabled on the server)")


class ReassessRequest(BaseModel):
    """Answers to the reviewer questions (or any corrected facts), merged onto the parent request."""
    model_config = ConfigDict(extra="forbid")
    updates: dict[str, Any] = Field(..., description="Fact name -> value; null clears a fact")
    created_by: Optional[str] = None


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(..., min_length=2, max_length=120)
    reviewer_role: Optional[str] = Field(None, max_length=120)
    decision: Literal["ACCEPTED", "MODIFIED", "REJECTED", "NEEDS_INFO"]
    final_class: Optional[RiskClass] = None
    comments: Optional[str] = Field(None, max_length=5000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reviewer: str
    reviewer_role: Optional[str]
    decision: str
    final_class: Optional[str]
    comments: Optional[str]
    created_at: datetime


class AssessmentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parent_id: Optional[str]
    revision: int
    device_name: str
    decision_status: str
    proposed_class: Optional[str]
    confidence: float
    review_status: str
    final_class: Optional[str]
    created_at: datetime


class AssessmentOut(AssessmentSummary):
    engine_version: str
    policy: str
    request: dict
    report: dict
    reviews: list[ReviewOut] = []


class Page(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AssessmentSummary]
