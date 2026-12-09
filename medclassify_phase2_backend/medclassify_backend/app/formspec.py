"""Form specification for the frontend: questions grouped into sections, each with a
label, input type, allowed options and a `show_if` condition, so the Lovable UI can render
the device-information form dynamically (and only ask what is relevant)."""
from __future__ import annotations
from medclassify.rules import BOOLEAN_FACTS, CATEGORICAL

LABELS = {
    "invasiveness": "How does the device interact with the body?",
    "duration": "Intended duration of continuous use",
    "contact": "What does a non-invasive device contact?",
    "wound_depth": "Wound type",
    "connected_active_class": "Is it connected to an active (powered) device? If so, of which class?",
    "active_type": "What kind of active device is it?",
    "is_ivd": "Is it an in-vitro diagnostic (IVD) device?",
}
OPTION_LABELS = {
    "non_invasive": "Non-invasive", "body_orifice": "Invasive via a body orifice", "surgically_invasive": "Surgically invasive",
    "implantable": "Implantable", "transient": "Transient (< 60 minutes)", "short_term": "Short term (60 min - 30 days)",
    "long_term": "Long term (> 30 days)", "none": "None", "intact_skin": "Intact skin only", "injured_skin": "Injured skin / wound",
    "mucous_membrane": "Mucous membrane", "internal": "Internal tissues", "not_breached_dermis": "Has not breached the dermis",
    "breached_dermis_primary_intention": "Breached the dermis, heals by primary intention",
    "breached_dermis_secondary_intention": "Breached the dermis, cannot heal by primary intention",
    "therapeutic": "Therapeutic", "diagnostic": "Diagnostic / monitoring", "other": "Other",
}

# section -> (title, show_if, fields). show_if uses {"field": value} or {"field": [values]}; all must hold.
SECTIONS = [
    ("basics", "Device", None, ["device_name", "description", "intended_purpose", "is_ivd", "sterile", "measuring_function"]),
    ("body", "Body interaction", {"is_ivd": False},
     ["invasiveness", "duration", "duration_minutes", "power_source", "connected_active_class"]),
    ("non_invasive", "Non-invasive device details", {"is_ivd": False, "invasiveness": "non_invasive"},
     ["contact", "wound_depth", "wound_barrier_compression_absorption_only", "wound_microenvironment",
      "channels_or_stores_for_infusion", "channels_blood_or_stores_organs", "is_blood_bag",
      "modifies_body_liquid_composition", "modification_by_filtration_centrifuge_gas_heat"]),
    ("body_orifice", "Body-orifice device details", {"is_ivd": False, "invasiveness": "body_orifice"},
     ["eye_surface_use", "absorbed_by_mucosa", "oral_ear_nasal_cavity_only"]),
    ("surgical", "Surgically invasive / implantable details", {"is_ivd": False, "invasiveness": ["surgically_invasive", "implantable"]},
     ["reusable_surgical_instrument", "supplies_ionising_radiation", "biological_effect_or_absorbed",
      "administers_medicinal_product", "medicinal_delivery_potentially_hazardous", "cns_or_central_circulatory_contact",
      "chemical_change_in_body", "placed_in_teeth", "life_supporting", "breast_implant"]),
    ("active", "Active (powered) device details", {"is_ivd": False, "power_source": ["battery", "mains", "other"]},
     ["active_type", "energy_exchange_with_body", "energy_potentially_hazardous", "controls_class_c_therapeutic",
      "supplies_absorbed_energy_diagnostic", "images_radiopharmaceutical", "monitors_vital_processes", "illumination_only",
      "vital_monitoring_immediate_danger", "diagnosis_immediate_danger", "emits_ionising_radiation_diagnostic",
      "controls_ionising_diagnostic", "administers_or_removes_substances", "administration_removal_hazardous"]),
    ("special", "Special rules (all non-IVD devices)", {"is_ivd": False},
     ["incorporates_medicinal_product", "medicinal_product_exempt", "contains_nonviable_human_animal_tissue",
      "contains_microbial_recombinant_tissue", "animal_tissue_intact_skin_only", "sterilizes_or_endpoint_disinfects_devices",
      "contact_lens_care", "pre_sterilization_disinfection", "contraceptive_or_std_prevention"]),
    ("ivd", "IVD details", {"is_ivd": True}, [k for k in BOOLEAN_FACTS if k.startswith("ivd_")]),
]

BASE = {
    "device_name": dict(type="text", label="Device name", required=True),
    "description": dict(type="textarea", label="Device description"),
    "intended_purpose": dict(type="textarea", label="Intended purpose"),
    "duration_minutes": dict(type="number", label="Duration of continuous use (minutes) - alternative to the duration choice"),
    "power_source": dict(type="select", label="Power source", options=[
        {"value": v, "label": v.capitalize()} for v in ["none", "battery", "mains", "other"]]),
    "sterile": dict(type="tri_state", label="Supplied sterile?"),
    "measuring_function": dict(type="tri_state", label="Has a measuring function?"),
}


def field_spec(name: str) -> dict:
    if name in BASE:
        return dict(name=name, **BASE[name])
    if name in CATEGORICAL:
        vals = CATEGORICAL[name]
        if vals == [True, False]:
            return dict(name=name, type="tri_state", label=LABELS.get(name, name))
        return dict(name=name, type="select", label=LABELS.get(name, name),
                    options=[{"value": v, "label": OPTION_LABELS.get(v, v)} for v in vals])
    return dict(name=name, type="tri_state", label=BOOLEAN_FACTS[name])


def form_spec() -> dict:
    return {
        "note": "tri_state fields accept true, false or null (unknown). Unknown facts are reported as open questions, never assumed.",
        "sections": [dict(id=sid, title=title, show_if=cond, fields=[field_spec(f) for f in fields])
                     for sid, title, cond, fields in SECTIONS],
    }


def all_form_fields() -> set:
    return {f for _, _, _, fields in SECTIONS for f in fields}
