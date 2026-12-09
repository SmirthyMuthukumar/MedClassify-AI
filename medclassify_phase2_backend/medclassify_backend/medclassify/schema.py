"""Input contract for an assessment request (reused by the Phase-2 FastAPI backend and
the Lovable form). Every fact is optional; a missing fact is treated as unknown."""
from __future__ import annotations
import json
from .rules import CATEGORICAL, BOOLEAN_FACTS

BASE_FIELDS = {
    "device_name": {"type": "string", "description": "Device name as the manufacturer states it"},
    "description": {"type": "string", "description": "Free-text device description"},
    "intended_purpose": {"type": "string", "description": "Intended purpose / indications for use"},
    "duration_minutes": {"type": "number", "description": "Intended continuous use in minutes (derives transient/short/long term)"},
    "power_source": {"type": "string", "enum": ["none", "battery", "mains", "other"], "description": "Energy source (derives 'active')"},
    "body_contact": {"type": "string", "description": "Free-text body contact (used if 'contact' not given)"},
    "sterile": {"type": "boolean", "description": "Supplied sterile"},
    "measuring_function": {"type": "boolean", "description": "Has a measuring function"},
    "infer_from_text": {"type": "boolean", "default": True, "description": "Suggest unknown facts from the text"},
}


def input_json_schema() -> dict:
    props = dict(BASE_FIELDS)
    for k, vals in CATEGORICAL.items():
        if vals == [True, False]:
            props[k] = {"type": "boolean"}
        else:
            props[k] = {"type": "string", "enum": vals}
    for k, q in BOOLEAN_FACTS.items():
        props[k] = {"type": "boolean", "description": q}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "MedClassifyAssessmentRequest",
            "type": "object", "required": ["device_name"], "properties": props, "additionalProperties": False}


if __name__ == "__main__":
    print(json.dumps(input_json_schema(), indent=2))
