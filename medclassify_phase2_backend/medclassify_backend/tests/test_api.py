from copy import deepcopy

from medclassify.rules import ALL_FACTS

from app.formspec import all_form_fields
from tests.conftest import SCISSORS, NO_SPECIAL


# --------------------------------------------------------------------------- system / auth
def test_health_is_public(anon):
    r = anon.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_api_key_required(anon):
    assert anon.get("/api/rules").status_code == 401
    assert anon.post("/api/assessments", json=SCISSORS).status_code == 401
    assert anon.get("/api/rules", headers={"X-API-Key": "wrong"}).status_code == 401


def test_cors_allows_lovable_subdomain(client):
    r = client.options("/api/rules", headers={"Origin": "https://my-app.lovable.app", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "https://my-app.lovable.app"
    r = client.options("/api/rules", headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers


def test_meta(client):
    m = client.get("/api/meta").json()
    assert m["corpus"]["catalogue_entries"] == 3307
    assert m["policy"] == "strict" and m["llm_narrative_available"] is False


# --------------------------------------------------------------------------- contract
def test_form_spec_covers_every_engine_fact(client):
    spec = client.get("/api/form-spec").json()
    fields = {f["name"] for s in spec["sections"] for f in s["fields"]}
    assert fields == all_form_fields()
    missing = set(ALL_FACTS) - fields - {"active"}          # 'active' is derived from power_source
    assert not missing, missing


def test_request_rejects_unknown_fields_and_bad_enums(client):
    assert client.post("/api/assessments", json={**SCISSORS, "colour": "red"}).status_code == 422
    assert client.post("/api/assessments", json={**SCISSORS, "invasiveness": "very"}).status_code == 422
    assert client.post("/api/assessments", json={"description": "no name"}).status_code == 422


def test_json_schema_endpoint(client):
    s = client.get("/api/schema/assessment-request").json()
    assert "invasiveness" in s["properties"] and s["required"] == ["device_name"]


# --------------------------------------------------------------------------- assessments
def test_preview_does_not_persist(client):
    before = client.get("/api/assessments?latest_only=false").json()["total"]
    r = client.post("/api/assessments/preview", json=SCISSORS)
    assert r.status_code == 200 and r.json()["proposal"]["proposed_class"] == "A"
    assert client.get("/api/assessments?latest_only=false").json()["total"] == before


def test_create_get_and_markdown(client):
    r = client.post("/api/assessments?created_by=tester", json=SCISSORS)
    assert r.status_code == 201
    a = r.json()
    assert a["decision_status"] == "PROPOSED" and a["proposed_class"] == "A"
    assert a["review_status"] == "PENDING_HUMAN_REVIEW"
    assert a["report"]["assessment_id"] == a["id"]
    assert a["report"]["evidence"]["provisions"][0]["rule"] == "I-1(ix)(b)"
    g = client.get(f"/api/assessments/{a['id']}").json()
    assert g["report"]["proposal"] == a["report"]["proposal"]
    md = client.get(f"/api/assessments/{a['id']}/report.md")
    assert md.status_code == 200 and "Proposed class: A" in md.text and md.headers["content-type"].startswith("text/markdown")
    assert client.get("/api/assessments/doesnotexist").status_code == 404


def test_abstains_on_list_conflict(client):
    a = client.post("/api/assessments", json={"device_name": "Artificial airway washing/disinfection jar"}).json()
    assert a["decision_status"] == "ABSTAINED" and a["proposed_class"] is None
    assert any(c["type"] == "catalogue" for c in a["report"]["conflicts"])


def test_ivd_uses_rules_only(client):
    a = client.post("/api/assessments", json={"device_name": "HIV-1/2 rapid antibody test", "is_ivd": True,
                                              "ivd_life_threatening_high_propagation": True}).json()
    assert a["proposed_class"] == "D" and a["report"]["ml"] is None
    assert any("IVD" in x for x in a["report"]["limitations"])


def test_questions_then_reassess_creates_revision(client):
    base = dict(device_name="Pulse oximeter", is_ivd=False, invasiveness="non_invasive", contact="intact_skin",
                power_source="battery", active_type="diagnostic", monitors_vital_processes=True,
                vital_monitoring_immediate_danger=True)
    a = client.post("/api/assessments", json=base).json()
    q = client.get(f"/api/assessments/{a['id']}/questions").json()
    facts = [x["fact"] for x in q["questions"]]
    assert facts, "special-rule questions should be open"
    b = client.post(f"/api/assessments/{a['id']}/reassess", json={"updates": {f: False for f in facts}})
    assert b.status_code == 201
    b = b.json()
    assert b["parent_id"] == a["id"] and b["revision"] == 2
    assert b["report"]["rule_engine"]["resolved"] is True and b["proposed_class"] == "C"
    hist = client.get(f"/api/assessments/{b['id']}/history").json()
    assert [h["revision"] for h in hist] == [1, 2]
    # latest_only hides the superseded parent
    ids = [i["id"] for i in client.get("/api/assessments?q=Pulse oximeter&limit=200").json()["items"]]
    assert b["id"] in ids and a["id"] not in ids


def test_reassess_validates_updates(client):
    a = client.post("/api/assessments", json=SCISSORS).json()
    r = client.post(f"/api/assessments/{a['id']}/reassess", json={"updates": {"invasiveness": "sideways"}})
    assert r.status_code == 422
    r = client.post(f"/api/assessments/{a['id']}/reassess", json={"updates": {"not_a_fact": True}})
    assert r.status_code == 422


def test_list_filters_and_pagination(client):
    for _ in range(3):
        client.post("/api/assessments", json=SCISSORS)
    p = client.get("/api/assessments?q=scissors&limit=2&offset=0").json()
    assert p["total"] >= 3 and len(p["items"]) == 2
    p2 = client.get("/api/assessments?decision_status=ABSTAINED").json()
    assert all(i["decision_status"] == "ABSTAINED" for i in p2["items"])


# --------------------------------------------------------------------------- reviews
def test_review_rules(client):
    prop = client.post("/api/assessments", json=SCISSORS).json()
    abst = client.post("/api/assessments", json={"device_name": "Artificial airway washing/disinfection jar"}).json()
    url = lambda a: f"/api/assessments/{a['id']}/reviews"
    # cannot accept an abstention
    assert client.post(url(abst), json={"reviewer": "QA One", "decision": "ACCEPTED"}).status_code == 422
    # MODIFIED needs class + justification
    assert client.post(url(prop), json={"reviewer": "QA One", "decision": "MODIFIED", "final_class": "B"}).status_code == 422
    assert client.post(url(prop), json={"reviewer": "QA One", "decision": "ACCEPTED", "final_class": "B"}).status_code == 422
    assert client.post(url(prop), json={"reviewer": "QA One", "decision": "REJECTED", "comments": "short"}).status_code == 422
    assert client.post(url(prop), json={"reviewer": "QA One", "decision": "NEEDS_INFO", "final_class": "A"}).status_code == 422
    # valid flows
    r = client.post(url(abst), json={"reviewer": "QA One", "decision": "MODIFIED", "final_class": "B",
                                     "comments": "Category-wise list entry on p.5 confirmed with CDSCO."})
    assert r.status_code == 201 and r.json()["final_class"] == "B"
    r = client.post(url(prop), json={"reviewer": "QA One", "reviewer_role": "RA Manager", "decision": "ACCEPTED"})
    assert r.status_code == 201 and r.json()["final_class"] == "A"
    g = client.get(f"/api/assessments/{prop['id']}").json()
    assert g["review_status"] == "REVIEWED_ACCEPTED" and g["final_class"] == "A" and len(g["reviews"]) == 1
    assert g["report"]["review"]["reviewer"] == "QA One"
    audit = client.get(f"/api/assessments/{prop['id']}/audit").json()
    assert [e["event"] for e in audit] == ["ASSESSED", "REVIEWED"]
    s = client.get("/api/stats").json()
    assert s["reviewed_with_proposal"] >= 1 and s["total_assessments"] >= 2


# --------------------------------------------------------------------------- reference data
def test_rules_and_provision(client):
    rules = client.get("/api/rules").json()
    assert len(rules) == 61
    assert len(client.get("/api/rules?part=II").json()) == 10
    r = client.get("/api/rules/I-1(xi)(c)").json()
    assert r["klass"] == "D" and r["provision"]["version_check"] == "consistent across versions"
    assert r["provision"]["latest"]["ref_no"] == "G.S.R. 777(E)"
    assert client.get("/api/rules/I-9").status_code == 404


def test_catalogue_search_and_entry(client):
    hits = client.get("/api/catalogue/search?q=pulse oximeter&k=3").json()
    assert hits[0]["device_name"].lower().startswith("pulse oximeter") and hits[0]["risk_class"] == "C"
    only_b = client.get("/api/catalogue/search?q=oximeter&risk_class=B").json()
    assert only_b and all(h["risk_class"] == "B" for h in only_b)
    e = client.get(f"/api/catalogue/{hits[0]['entry_id']}").json()
    assert e["entry"]["entry_id"] == hits[0]["entry_id"]


def test_evidence_conflicts_documents(client):
    ev = client.get("/api/evidence/search?q=breast implant long term&doc_type=rules").json()
    assert ev and all(x["doc_type"] == "rules" for x in ev)
    c = client.get("/api/conflicts?conflict_type=cross-list&limit=5").json()
    assert c["total"] == 70 and len(c["items"]) == 5
    docs = client.get("/api/documents").json()
    assert len(docs) == 19 and "path" not in docs[0]
    am = client.get("/api/amendments").json()
    assert any(a["ref_no"] == "G.S.R. 409(E)" and a["after_consolidated_text"] for a in am)
    diff = client.get("/api/first-schedule/diff?changed_only=true").json()
    assert {d["clause"] for d in diff} == {"I-(viii)", "I-(x)(a)"}
    cov = client.get("/api/coverage").json()
    assert sum(1 for x in cov if x["status"] != "ok") == 1


def test_openapi_builds(client):
    spec = client.get("/openapi.json").json()
    assert "/api/assessments/{aid}/reassess" in spec["paths"]



def test_digital_clinical_thermometer_matches_official_class_b(client):
    a = client.post(
        "/api/assessments",
        json={
            "device_name": "Digital clinical thermometer",
            "intended_purpose": "A device used to measure a patient's body temperature",
            "is_ivd": False,
            "power_source": "battery",
            "active_type": "diagnostic",
            "monitors_vital_processes": True,
            "supplies_absorbed_energy_diagnostic": False,
            "images_radiopharmaceutical": False,
            "vital_monitoring_immediate_danger": False,
            "diagnosis_immediate_danger": False,
        },
    ).json()

    assert a["proposed_class"] == "B"
    assert a["review_status"] == "PENDING_HUMAN_REVIEW"
    assert any(
        m["entry_id"] == "CAT-00651"
        for m in a["report"]["catalogue"]["top_matches"]
    )

    assert a["report"]["catalogue"]["class_"] == "B"
    assert any(
        e["entry_id"] == "CAT-00651"
        for e in a["report"]["catalogue"]["top_matches"]
    )
