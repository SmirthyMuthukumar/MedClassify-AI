"""Persistence: assessments, human reviews and an append-only audit trail.

PostgreSQL in production (JSONB columns); SQLite works for local development and tests.
"""
from __future__ import annotations
import uuid
from datetime import datetime, timezone

from sqlalchemy import (JSON, Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, event, Index)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow():
    return datetime.now(timezone.utc)


def new_id():
    return uuid.uuid4().hex[:12]


class Base(DeclarativeBase):
    pass


class Assessment(Base):
    __tablename__ = "assessments"
    id = Column(String(12), primary_key=True, default=new_id)
    parent_id = Column(String(12), ForeignKey("assessments.id"), nullable=True, index=True)  # re-assessment chain
    revision = Column(Integer, nullable=False, default=1)
    device_name = Column(String(300), nullable=False, index=True)
    decision_status = Column(String(40), nullable=False, index=True)
    proposed_class = Column(String(2), nullable=True)
    confidence = Column(Float, nullable=False, default=0.0)
    review_status = Column(String(40), nullable=False, default="PENDING_HUMAN_REVIEW", index=True)
    final_class = Column(String(2), nullable=True)
    engine_version = Column(String(20), nullable=False)
    policy = Column(String(20), nullable=False)
    request = Column(JSONType, nullable=False)
    report = Column(JSONType, nullable=False)
    created_by = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    reviews = relationship("Review", back_populates="assessment", order_by="Review.created_at",
                           cascade="all, delete-orphan")


class Review(Base):
    __tablename__ = "reviews"
    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(String(12), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer = Column(String(120), nullable=False)
    reviewer_role = Column(String(120), nullable=True)
    decision = Column(String(20), nullable=False)       # ACCEPTED | MODIFIED | REJECTED | NEEDS_INFO
    final_class = Column(String(2), nullable=True)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    assessment = relationship("Assessment", back_populates="reviews")


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(String(12), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=True, index=True)
    event = Column(String(40), nullable=False)          # ASSESSED | REASSESSED | REVIEWED | EXPORTED
    actor = Column(String(120), nullable=True)
    detail = Column(JSONType, nullable=True)
    at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


Index("ix_assessments_status_created", Assessment.review_status, Assessment.created_at)


def make_engine(url: str):
    kw = {}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
    eng = create_engine(url, pool_pre_ping=True, **kw)
    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _fk(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return eng


def init_db(engine):
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)
