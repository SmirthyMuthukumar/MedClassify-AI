"""Test fixtures. Uses a throw-away SQLite file by default; set TEST_DATABASE_URL to run the
same suite against PostgreSQL (tables are dropped and recreated)."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db import Base, make_engine  # noqa: E402
from app.main import create_app  # noqa: E402

API_KEY = "test-key-123"


@pytest.fixture(scope="session")
def db_url(tmp_path_factory):
    url = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tmp_path_factory.mktemp('db') / 'test.db'}"
    eng = make_engine(url)
    Base.metadata.drop_all(eng)
    eng.dispose()
    return url


@pytest.fixture(scope="session")
def client(db_url):
    s = Settings(database_url=db_url, data_dir=ROOT / "data", cors_origins=["https://*.lovable.app", "http://localhost:5173"],
                 api_key=API_KEY, policy="strict", use_dense=False, anthropic_api_key=None)
    with TestClient(create_app(s), headers={"X-API-Key": API_KEY}) as c:
        yield c


@pytest.fixture(scope="session")
def anon(client):
    """Same app, no API key header."""
    c = TestClient(client.app)
    c.__enter__ = lambda *a: c
    return c


NO_SPECIAL = dict(incorporates_medicinal_product=False, contains_nonviable_human_animal_tissue=False,
                  contains_microbial_recombinant_tissue=False, sterilizes_or_endpoint_disinfects_devices=False,
                  contact_lens_care=False, pre_sterilization_disinfection=False, contraceptive_or_std_prevention=False)

SCISSORS = dict(device_name="Abdominal scissors, reusable",
                intended_purpose="Hand-held surgical instrument to cut abdominal wall tissue during surgery.",
                is_ivd=False, invasiveness="surgically_invasive", duration_minutes=30, power_source="none",
                connected_active_class="none", reusable_surgical_instrument=True, supplies_ionising_radiation=False,
                biological_effect_or_absorbed=False, administers_medicinal_product=False,
                cns_or_central_circulatory_contact=False, sterile=False, measuring_function=False, **NO_SPECIAL)
