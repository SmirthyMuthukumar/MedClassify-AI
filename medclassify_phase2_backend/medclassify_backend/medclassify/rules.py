"""Regulatory rule engine for the First Schedule of the Medical Devices Rules, 2017.

Design
------
* Every rule is a clause of the First Schedule (Part I: devices other than IVD,
  Part II: IVD) with its class outcome and a verbatim anchor phrase used to cite
  the provision (document + page) from the indexed corpus.
* Conditions use three-valued logic (True / False / None=unknown). A rule whose
  condition is unknown is reported as UNRESOLVED together with the facts that
  would resolve it - the engine never silently assumes a missing fact.
* "Subject to clause (x)" exceptions are encoded as overrides. Among the rules that
  remain applicable, basic principle (v) / 1(g) is applied: the strictest rule
  giving the higher class wins.
* Facts can be supplied explicitly (trusted) or suggested from free text by
  `infer_facts_from_text` (marked "inferred" and down-weighted in the report).
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

CLASS_ORDER = {"A": 1, "B": 2, "C": 3, "D": 4}
ORDER_CLASS = {v: k for k, v in CLASS_ORDER.items()}

# ---------------------------------------------------------------------------
# Input facts
# ---------------------------------------------------------------------------
CATEGORICAL = {
    "is_ivd": [True, False],
    "invasiveness": ["non_invasive", "body_orifice", "surgically_invasive", "implantable"],
    "duration": ["transient", "short_term", "long_term"],
    "active": [True, False],
    "active_type": ["therapeutic", "diagnostic", "other"],
    "contact": ["none", "intact_skin", "injured_skin", "mucous_membrane", "internal"],
    "wound_depth": ["not_breached_dermis", "breached_dermis_primary_intention", "breached_dermis_secondary_intention"],
    "connected_active_class": ["none", "A", "B", "C", "D"],
}

# Boolean facts with the question a reviewer is asked when the fact is missing.
BOOLEAN_FACTS = {
    # non-invasive
    "wound_barrier_compression_absorption_only": "Is it used only as a mechanical barrier, for compression or absorption of exudates?",
    "wound_microenvironment": "Is it principally intended to manage the micro-environment of a wound?",
    "channels_or_stores_for_infusion": "Does it channel or store liquids, gases or tissues for eventual infusion/administration into the body?",
    "channels_blood_or_stores_organs": "Does it channel blood, or store/channel other body liquids, organs or tissues?",
    "is_blood_bag": "Is it a blood bag (without medicinal product)?",
    "modifies_body_liquid_composition": "Does it modify the biological/chemical composition of blood, body liquids or infusion liquids?",
    "modification_by_filtration_centrifuge_gas_heat": "Is that modification only by filtration, centrifuging, or exchange of gas or heat?",
    # body orifice
    "eye_surface_use": "Is it used on the external surface of the eyeball?",
    "absorbed_by_mucosa": "Is it liable to be absorbed by the mucous membrane?",
    "oral_ear_nasal_cavity_only": "Is it used only in the oral cavity up to the pharynx, ear canal up to the eardrum, or nasal cavity?",
    # surgically invasive / implantable
    "reusable_surgical_instrument": "Is it a reusable surgical instrument?",
    "supplies_ionising_radiation": "Does it supply energy in the form of ionising radiation?",
    "biological_effect_or_absorbed": "Is it intended to have a biological effect or be wholly/mainly absorbed by the body?",
    "administers_medicinal_product": "Is it intended for the administration of a medicinal product?",
    "medicinal_delivery_potentially_hazardous": "Is that administration done in a potentially hazardous manner?",
    "cns_or_central_circulatory_contact": "Is it in direct contact with the heart, central circulatory system or central nervous system?",
    "chemical_change_in_body": "Is it intended to undergo chemical change in the body?",
    "placed_in_teeth": "Is it intended to be placed in the teeth?",
    "life_supporting": "Is it life-supporting or life-sustaining?",
    "breast_implant": "Is it a breast implant?",
    # active devices
    "energy_exchange_with_body": "Does it administer or exchange energy with the human body (therapeutic)?",
    "energy_potentially_hazardous": "Is the energy delivered in a potentially hazardous way (e.g. ionising radiation)?",
    "controls_class_c_therapeutic": "Does it control/monitor or directly influence a Class C active therapeutic device?",
    "supplies_absorbed_energy_diagnostic": "Does it supply energy that is absorbed by the body (diagnostic)?",
    "images_radiopharmaceutical": "Does it image the in-vivo distribution of radiopharmaceuticals?",
    "monitors_vital_processes": "Is it for direct diagnosis or monitoring of vital physiological processes?",
    "illumination_only": "Is it used solely to illuminate the body with visible/near-infrared light?",
    "vital_monitoring_immediate_danger": "Could variations in the monitored parameters put the patient in immediate danger?",
    "diagnosis_immediate_danger": "Is it for diagnosis in a clinical situation where the patient is in immediate danger?",
    "emits_ionising_radiation_diagnostic": "Does it emit ionising radiation for diagnostic/interventional radiology?",
    "controls_ionising_diagnostic": "Does it control/monitor or influence an ionising-radiation diagnostic device?",
    "administers_or_removes_substances": "Does the active device administer or remove medicinal products, body liquids or substances?",
    "administration_removal_hazardous": "Is that administration/removal potentially hazardous (substance, body part, route)?",
    # special rules
    "incorporates_medicinal_product": "Does it incorporate a medicinal substance with ancillary action?",
    "medicinal_product_exempt": "Is the incorporated substance exempt from licensing under the Drugs and Cosmetics Act?",
    "contains_nonviable_human_animal_tissue": "Is it made from/incorporating non-viable animal or human cells/tissues/derivatives?",
    "contains_microbial_recombinant_tissue": "Is it made from/incorporating cells/tissues of microbial or recombinant origin?",
    "animal_tissue_intact_skin_only": "Do the non-viable animal tissues contact intact skin only?",
    "sterilizes_or_endpoint_disinfects_devices": "Is it specifically for sterilisation or end-point disinfection of other devices?",
    "contact_lens_care": "Is it for disinfecting, cleaning, rinsing or hydrating contact lenses?",
    "pre_sterilization_disinfection": "Is it for disinfecting other devices before sterilisation/end-point disinfection?",
    "contraceptive_or_std_prevention": "Is it for contraception or prevention of sexually transmitted disease?",
    # IVD
    "ivd_blood_tissue_donor_screening": "Does it detect a transmissible agent to assess blood/tissue/organ suitability for transfusion/transplant?",
    "ivd_life_threatening_high_propagation": "Does it detect a transmissible agent causing life-threatening disease with high risk of propagation?",
    "ivd_sexually_transmitted_agent": "Does it detect a sexually transmitted agent?",
    "ivd_csf_blood_limited_propagation": "Does it detect an infectious agent in CSF/blood with limited propagation risk?",
    "ivd_erroneous_result_death_disability": "Could an erroneous infectious-agent result cause death or severe disability?",
    "ivd_prenatal_immune_status": "Is it for prenatal screening of immune status to transmissible agents?",
    "ivd_infective_status_life_threatening": "Is it for infective/immune status where an error leads to an imminent life-threatening decision?",
    "ivd_cancer_or_therapy_selection": "Is it for cancer diagnosis/staging or selecting patients for selective therapy?",
    "ivd_human_genetic_testing": "Is it for human genetic testing?",
    "ivd_monitoring_life_threatening": "Does it monitor drug/substance/biological levels where an error is immediately life-threatening?",
    "ivd_life_threatening_infection_management": "Is it for managing a life-threatening infectious disease (e.g. HIV/HCV viral load)?",
    "ivd_congenital_foetal_screening": "Is it for screening congenital disorders in the foetus?",
    "ivd_blood_grouping_tissue_typing": "Is it for blood grouping/tissue typing for transfusion/transplant compatibility?",
    "ivd_abo_rh_duffy_kell_kidd_hla": "Is the grouping/typing for ABO, Rhesus, Duffy, Kell, Kidd or HLA systems?",
    "ivd_self_testing": "Is it intended for self-testing?",
    "ivd_self_test_noncritical_or_preliminary": "Are self-test results non-critical or preliminary (needing lab confirmation)?",
    "ivd_near_patient_blood_gas_glucose": "Is it for near-patient blood gas or blood glucose testing?",
    "ivd_reagent_instrument_or_receptacle": "Is it a general reagent/article, IVD instrument, or specimen receptacle?",
    "ivd_control_without_assigned_value": "Is it a control material without assigned quantitative/qualitative value?",
}

ALL_FACTS = list(CATEGORICAL) + list(BOOLEAN_FACTS)


@dataclass
class Facts:
    values: dict = field(default_factory=dict)       # fact -> value
    provenance: dict = field(default_factory=dict)   # fact -> "user" | "inferred:<phrase>" | "derived"

    def get(self, k):
        return self.values.get(k)

    def set(self, k, v, src="user"):
        self.values[k] = v
        self.provenance[k] = src


# ---------------------------------------------------------------------------
# Three-valued logic helpers
# ---------------------------------------------------------------------------
def AND(*xs):
    if any(x is False for x in xs):
        return False
    if all(x is True for x in xs):
        return True
    return None


def OR(*xs):
    if any(x is True for x in xs):
        return True
    if all(x is False for x in xs):
        return False
    return None


def NOT(x):
    return None if x is None else (not x)


def EQ(f: Facts, k, v):
    val = f.get(k)
    return None if val is None else (val == v)


def IN(f: Facts, k, vs):
    val = f.get(k)
    return None if val is None else (val in vs)


def B(f: Facts, k):
    v = f.get(k)
    return None if v is None else bool(v)


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------
@dataclass
class Rule:
    rule_id: str
    part: str                       # "I" or "II"
    heading: str
    outcome: object                 # "A".."D" or callable(Facts)->class
    condition: Callable[[Facts], Optional[bool]]
    facts: list                     # facts the condition depends on (for "missing" reporting)
    anchor: str                     # verbatim phrase used to locate the provision text
    overrides: list = field(default_factory=list)
    note: str = ""

    def klass(self, f: Facts):
        return self.outcome(f) if callable(self.outcome) else self.outcome


def _non_ivd(f):
    return NOT(B(f, "is_ivd"))


def _ni(f):
    return AND(_non_ivd(f), EQ(f, "invasiveness", "non_invasive"))


def _bo(f, dur):
    return AND(_non_ivd(f), EQ(f, "invasiveness", "body_orifice"), EQ(f, "duration", dur))


def _si(f, dur):
    return AND(_non_ivd(f), EQ(f, "invasiveness", "surgically_invasive"), EQ(f, "duration", dur))


def _not_connected_or_A(f):
    return IN(f, "connected_active_class", ["none", "A"])


def _active(f, t=None):
    base = AND(_non_ivd(f), B(f, "active"))
    return base if t is None else AND(base, EQ(f, "active_type", t))


def _ivd(f):
    return B(f, "is_ivd")


PART_I = [
    # (i) injured skin
    Rule("I-1(i)(a)", "I", "Non-invasive, injured skin - barrier/compression/absorption, dermis not breached", "A",
         lambda f: AND(_ni(f), EQ(f, "contact", "injured_skin"), EQ(f, "wound_depth", "not_breached_dermis"),
                       B(f, "wound_barrier_compression_absorption_only")),
         ["invasiveness", "contact", "wound_depth", "wound_barrier_compression_absorption_only"],
         "mechanical barrier, for compression or for absorption of exudates"),
    Rule("I-1(i)(b)", "I", "Non-invasive, injured skin - wounds breaching the dermis / wound micro-environment", "B",
         lambda f: AND(_ni(f), EQ(f, "contact", "injured_skin"),
                       OR(IN(f, "wound_depth", ["breached_dermis_primary_intention", "breached_dermis_secondary_intention"]),
                          B(f, "wound_microenvironment"))),
         ["invasiveness", "contact", "wound_depth", "wound_microenvironment"],
         "management of the microenvironment of a wound"),
    Rule("I-1(i)(c)", "I", "Non-invasive, injured skin - dermis breached, cannot heal by primary intention", "C",
         lambda f: AND(_ni(f), EQ(f, "contact", "injured_skin"), EQ(f, "wound_depth", "breached_dermis_secondary_intention")),
         ["invasiveness", "contact", "wound_depth"], "cannot heal by primary intention", overrides=["I-1(i)(b)"]),
    # (ii) channelling / storing
    Rule("I-1(ii)(a)", "I", "Non-invasive, channelling/storing for eventual infusion", "A",
         lambda f: AND(_ni(f), B(f, "channels_or_stores_for_infusion")),
         ["invasiveness", "channels_or_stores_for_infusion"], "for the purpose of eventual infusion"),
    Rule("I-1(ii)(b)", "I", "Non-invasive channelling device connected to Class B-D active device, or channelling blood / storing organs", "B",
         lambda f: AND(_ni(f), OR(B(f, "channels_or_stores_for_infusion"), B(f, "channels_blood_or_stores_organs")),
                       OR(IN(f, "connected_active_class", ["B", "C", "D"]), B(f, "channels_blood_or_stores_organs"))),
         ["invasiveness", "channels_or_stores_for_infusion", "channels_blood_or_stores_organs", "connected_active_class"],
         "storing organs, parts of organs or body tissues", overrides=["I-1(ii)(a)"]),
    Rule("I-1(ii)(c)", "I", "Blood bag without medicinal product", "C",
         lambda f: AND(_ni(f), B(f, "is_blood_bag")), ["invasiveness", "is_blood_bag"],
         "blood bag that does not incorporate a medicinal product", overrides=["I-1(ii)(a)", "I-1(ii)(b)"]),
    # (iii) modifying composition
    Rule("I-1(iii)(a)", "I", "Non-invasive, modifies composition of blood/body liquids/infusion liquids", "C",
         lambda f: AND(_ni(f), B(f, "modifies_body_liquid_composition")),
         ["invasiveness", "modifies_body_liquid_composition"], "modifying the biological or the chemical composition of blood"),
    Rule("I-1(iii)(b)", "I", "Modification only by filtration, centrifuging, gas or heat exchange", "B",
         lambda f: AND(_ni(f), B(f, "modifies_body_liquid_composition"), B(f, "modification_by_filtration_centrifuge_gas_heat")),
         ["invasiveness", "modifies_body_liquid_composition", "modification_by_filtration_centrifuge_gas_heat"],
         "filtration, centrifuging or any exchange of gas or of heat", overrides=["I-1(iii)(a)"]),
    # (iv) other non-invasive - evaluated as residual rule in engine
    Rule("I-1(iv)", "I", "Other non-invasive devices (no contact or intact skin only)", "A",
         lambda f: AND(_ni(f), IN(f, "contact", ["none", "intact_skin"])),
         ["invasiveness", "contact"], "comes into contact with intact skin only",
         note="residual: applies only if (i)-(iii) do not apply"),
    # (v)-(viii) body orifice
    Rule("I-1(v)(a)", "I", "Body orifice, transient use, not connected (or Class A active only)", "A",
         lambda f: AND(_bo(f, "transient"), _not_connected_or_A(f)),
         ["invasiveness", "duration", "connected_active_class"], "intended to be connected to a Class A medical device only"),
    Rule("I-1(v)(b)", "I", "Body orifice, transient - eyeball surface or absorbed by mucous membrane", "B",
         lambda f: AND(_bo(f, "transient"), OR(B(f, "eye_surface_use"), B(f, "absorbed_by_mucosa"))),
         ["invasiveness", "duration", "eye_surface_use", "absorbed_by_mucosa"], "external surface of an eyeball",
         overrides=["I-1(v)(a)"]),
    Rule("I-1(vi)(a)", "I", "Body orifice, short-term use, not connected (or Class A active only)", "B",
         lambda f: AND(_bo(f, "short_term"), _not_connected_or_A(f)),
         ["invasiveness", "duration", "connected_active_class"], "medical devices for short term use"),
    Rule("I-1(vi)(b)", "I", "Body orifice, short-term - oral/ear/nasal cavity, not absorbed by mucosa", "A",
         lambda f: AND(_bo(f, "short_term"), B(f, "oral_ear_nasal_cavity_only"), NOT(B(f, "absorbed_by_mucosa"))),
         ["invasiveness", "duration", "oral_ear_nasal_cavity_only", "absorbed_by_mucosa"],
         "oral cavity as far as the pharynx", overrides=["I-1(vi)(a)"]),
    Rule("I-1(vii)(a)", "I", "Body orifice, long-term use, not connected (or Class A active only)", "C",
         lambda f: AND(_bo(f, "long_term"), _not_connected_or_A(f)),
         ["invasiveness", "duration", "connected_active_class"], "intended for long term use and, not intended to be"),
    Rule("I-1(vii)(b)", "I", "Body orifice, long-term - oral/ear/nasal cavity, not absorbed by mucosa", "B",
         lambda f: AND(_bo(f, "long_term"), B(f, "oral_ear_nasal_cavity_only"), NOT(B(f, "absorbed_by_mucosa"))),
         ["invasiveness", "duration", "oral_ear_nasal_cavity_only", "absorbed_by_mucosa"],
         "oral cavity as far as the pharynx", overrides=["I-1(vii)(a)"]),
    Rule("I-1(viii)", "I", "Body orifice device connected to a Class B, C or D active device", "B",
         lambda f: AND(_non_ivd(f), EQ(f, "invasiveness", "body_orifice"), IN(f, "connected_active_class", ["B", "C", "D"])),
         ["invasiveness", "connected_active_class"], "regardless of the duration of its use"),
    # (ix) surgically invasive, transient
    Rule("I-1(ix)(a)", "I", "Surgically invasive, transient use (general)", "B",
         lambda f: _si(f, "transient"), ["invasiveness", "duration"],
         "surgically invasive medical device intended for transient use shall be assigned to Class B"),
    Rule("I-1(ix)(b)", "I", "Surgically invasive, transient - reusable surgical instrument", "A",
         lambda f: AND(_si(f, "transient"), B(f, "reusable_surgical_instrument")),
         ["invasiveness", "duration", "reusable_surgical_instrument"], "reusable surgical instrument",
         overrides=["I-1(ix)(a)"]),
    Rule("I-1(ix)(c)", "I", "Surgically invasive, transient - connected to an active device (same class)",
         lambda f: f.get("connected_active_class"),
         lambda f: AND(_si(f, "transient"), IN(f, "connected_active_class", ["A", "B", "C", "D"])),
         ["invasiveness", "duration", "connected_active_class"], "same class as the active medical device",
         overrides=["I-1(ix)(a)", "I-1(ix)(b)"]),
    Rule("I-1(ix)(d)", "I", "Surgically invasive, transient - supplies ionising radiation", "C",
         lambda f: AND(_si(f, "transient"), B(f, "supplies_ionising_radiation")),
         ["invasiveness", "duration", "supplies_ionising_radiation"], "supply of energy in the form of ionising radiation",
         overrides=["I-1(ix)(a)", "I-1(ix)(b)"]),
    Rule("I-1(ix)(e)", "I", "Surgically invasive, transient - biological effect or absorbed", "C",
         lambda f: AND(_si(f, "transient"), B(f, "biological_effect_or_absorbed")),
         ["invasiveness", "duration", "biological_effect_or_absorbed"], "biological effect or to be wholly or mainly absorbed",
         overrides=["I-1(ix)(a)", "I-1(ix)(b)"]),
    Rule("I-1(ix)(f)", "I", "Surgically invasive, transient - hazardous medicinal-product delivery", "C",
         lambda f: AND(_si(f, "transient"), B(f, "administers_medicinal_product"), B(f, "medicinal_delivery_potentially_hazardous")),
         ["invasiveness", "duration", "administers_medicinal_product", "medicinal_delivery_potentially_hazardous"],
         "administration is done in a manner that is potentially hazardous", overrides=["I-1(ix)(a)", "I-1(ix)(b)"]),
    Rule("I-1(ix)(g)", "I", "Surgically invasive, transient - direct contact with CNS / heart / central circulation", "D",
         lambda f: AND(_si(f, "transient"), B(f, "cns_or_central_circulatory_contact")),
         ["invasiveness", "duration", "cns_or_central_circulatory_contact"], "direct contact with the central nervous system",
         overrides=["I-1(ix)(a)", "I-1(ix)(b)"]),
    # (x) surgically invasive, short term
    Rule("I-1(x)(a)", "I", "Surgically invasive, short-term use (general)", "B",
         lambda f: _si(f, "short_term"), ["invasiveness", "duration"],
         "surgically invasive medical device intended for short term use shall be assigned to Class B"),
    Rule("I-1(x)(b)", "I", "Surgically invasive, short-term - undergoes chemical change", "C",
         lambda f: AND(_si(f, "short_term"), B(f, "chemical_change_in_body")),
         ["invasiveness", "duration", "chemical_change_in_body"], "intended to undergo a chemical change in the body",
         overrides=["I-1(x)(a)"]),
    Rule("I-1(x)(c)", "I", "Surgically invasive, short-term, chemical change - placed in teeth", "B",
         lambda f: AND(_si(f, "short_term"), B(f, "chemical_change_in_body"), B(f, "placed_in_teeth")),
         ["invasiveness", "duration", "chemical_change_in_body", "placed_in_teeth"], "intended to be placed into any tooth",
         overrides=["I-1(x)(b)"]),
    Rule("I-1(x)(d)", "I", "Surgically invasive, short-term - medicinal product administration or ionising radiation", "C",
         lambda f: AND(_si(f, "short_term"), OR(B(f, "administers_medicinal_product"), B(f, "supplies_ionising_radiation"))),
         ["invasiveness", "duration", "administers_medicinal_product", "supplies_ionising_radiation"],
         "administration of any medicinal product or the supply of energy", overrides=["I-1(x)(a)"]),
    Rule("I-1(x)(e)", "I", "Surgically invasive, short-term - biological effect/absorbed/CNS/central circulation", "D",
         lambda f: AND(_si(f, "short_term"), OR(B(f, "biological_effect_or_absorbed"), B(f, "cns_or_central_circulatory_contact"))),
         ["invasiveness", "duration", "biological_effect_or_absorbed", "cns_or_central_circulatory_contact"],
         "biological effect or to be wholly or mainly absorbed", overrides=["I-1(x)(a)"]),
    # (xi) implantable / long-term surgically invasive
    Rule("I-1(xi)(a)", "I", "Implantable, or surgically invasive long-term use (general)", "C",
         lambda f: AND(_non_ivd(f), OR(EQ(f, "invasiveness", "implantable"), _si(f, "long_term"))),
         ["invasiveness", "duration"], "an implantable medical device or a surgically invasive medical device intended for long term use"),
    Rule("I-1(xi)(b)", "I", "Long-term - placed in teeth", "B",
         lambda f: AND(_non_ivd(f), OR(EQ(f, "invasiveness", "implantable"), _si(f, "long_term")), B(f, "placed_in_teeth")),
         ["invasiveness", "duration", "placed_in_teeth"], "intended to be placed into any tooth", overrides=["I-1(xi)(a)", "I-1(xi)(d)"]),
    Rule("I-1(xi)(c)", "I", "Long-term - heart/CNS contact, life-supporting, active, absorbed, medicinal, breast implant", "D",
         lambda f: AND(_non_ivd(f), OR(EQ(f, "invasiveness", "implantable"), _si(f, "long_term")),
                       OR(B(f, "cns_or_central_circulatory_contact"), B(f, "life_supporting"), B(f, "active"),
                          B(f, "biological_effect_or_absorbed"), B(f, "administers_medicinal_product"), B(f, "breast_implant"))),
         ["invasiveness", "duration", "cns_or_central_circulatory_contact", "life_supporting", "active",
          "biological_effect_or_absorbed", "administers_medicinal_product", "breast_implant"],
         "to be life supporting or life sustaining", overrides=["I-1(xi)(a)", "I-1(xi)(b)"]),
    Rule("I-1(xi)(d)", "I", "Long-term - undergoes chemical change in the body", "D",
         lambda f: AND(_non_ivd(f), OR(EQ(f, "invasiveness", "implantable"), _si(f, "long_term")), B(f, "chemical_change_in_body")),
         ["invasiveness", "duration", "chemical_change_in_body"], "intended to undergo chemical change in the body",
         overrides=["I-1(xi)(a)"]),
    # (xii) active therapeutic
    Rule("I-1(xii)(a)", "I", "Active therapeutic - administers/exchanges energy", "B",
         lambda f: AND(_active(f, "therapeutic"), B(f, "energy_exchange_with_body")),
         ["active", "active_type", "energy_exchange_with_body"], "administration or exchange of energy to or with a human body"),
    Rule("I-1(xii)(b)", "I", "Active therapeutic - potentially hazardous energy", "C",
         lambda f: AND(_active(f, "therapeutic"), B(f, "energy_exchange_with_body"), B(f, "energy_potentially_hazardous")),
         ["active", "active_type", "energy_exchange_with_body", "energy_potentially_hazardous"],
         "done in a potentially hazardous way", overrides=["I-1(xii)(a)"]),
    Rule("I-1(xii)(c)", "I", "Active - controls/monitors a Class C active therapeutic device", "C",
         lambda f: AND(_active(f), B(f, "controls_class_c_therapeutic")),
         ["active", "controls_class_c_therapeutic"], "of a Class C active therapeutic device"),
    # (xiii) active diagnostic
    Rule("I-1(xiii)(a)", "I", "Active diagnostic - absorbed energy / radiopharmaceutical imaging / vital processes", "B",
         lambda f: AND(_active(f, "diagnostic"), OR(B(f, "supplies_absorbed_energy_diagnostic"), B(f, "images_radiopharmaceutical"),
                                                    B(f, "monitors_vital_processes"))),
         ["active", "active_type", "supplies_absorbed_energy_diagnostic", "images_radiopharmaceutical", "monitors_vital_processes"],
         "direct diagnosis or monitoring of vital physiological"),
    Rule("I-1(xiii)(b)", "I", "Active diagnostic - illumination only (visible / near-IR)", "A",
         lambda f: AND(_active(f, "diagnostic"), B(f, "supplies_absorbed_energy_diagnostic"), B(f, "illumination_only"),
                       NOT(B(f, "images_radiopharmaceutical")), NOT(B(f, "monitors_vital_processes"))),
         ["active", "active_type", "supplies_absorbed_energy_diagnostic", "illumination_only"],
         "solely to illuminate a patient's body with light", overrides=["I-1(xiii)(a)"]),
    Rule("I-1(xiii)(c)", "I", "Active diagnostic - vital monitoring with immediate danger / diagnosis in immediate danger", "C",
         lambda f: AND(_active(f, "diagnostic"), OR(B(f, "vital_monitoring_immediate_danger"), B(f, "diagnosis_immediate_danger"))),
         ["active", "active_type", "vital_monitoring_immediate_danger", "diagnosis_immediate_danger"],
         "could result in immediate danger to the patient", overrides=["I-1(xiii)(a)"]),
    Rule("I-1(xiii)(d)", "I", "Active diagnostic - emits ionising radiation (diagnostic / interventional radiology)", "C",
         lambda f: AND(_active(f), B(f, "emits_ionising_radiation_diagnostic")),
         ["active", "emits_ionising_radiation_diagnostic"], "used in diagnostic or interventional radiology"),
    Rule("I-1(xiii)(e)", "I", "Active - controls/monitors ionising-radiation diagnostic device", "C",
         lambda f: AND(_active(f), B(f, "controls_ionising_diagnostic")),
         ["active", "controls_ionising_diagnostic"], "of any active diagnostic medical device referred to in clause (d)"),
    Rule("I-1(xiii)(f)", "I", "Active - administers/removes medicinal products, body liquids or substances", "B",
         lambda f: AND(_active(f), B(f, "administers_or_removes_substances")),
         ["active", "administers_or_removes_substances"], "administration, or removal of, any medicinal product"),
    Rule("I-1(xiii)(g)", "I", "Active - potentially hazardous administration/removal", "C",
         lambda f: AND(_active(f), B(f, "administers_or_removes_substances"), B(f, "administration_removal_hazardous")),
         ["active", "administers_or_removes_substances", "administration_removal_hazardous"],
         "the mode and route of the administration or removal", overrides=["I-1(xiii)(f)"]),
    Rule("I-1(xiv)", "I", "Other active devices", "A",
         lambda f: _active(f), ["active"], "provisions of sub-paragraphs (xii) and (xiii) do not apply",
         note="residual: applies only if (xii) and (xiii) do not apply"),
    # (xv)-(xviii) special rules (any invasiveness)
    Rule("I-1(xv)(a)", "I", "Incorporates a medicinal product with ancillary action", "D",
         lambda f: AND(_non_ivd(f), B(f, "incorporates_medicinal_product")), ["incorporates_medicinal_product"],
         "action ancillary to that of the medical device"),
    Rule("I-1(xv)(b)", "I", "Incorporated medicinal product exempt from licensing", "B",
         lambda f: AND(_non_ivd(f), B(f, "incorporates_medicinal_product"), B(f, "medicinal_product_exempt")),
         ["incorporates_medicinal_product", "medicinal_product_exempt"], "exempted from the licensing requirements",
         overrides=["I-1(xv)(a)"]),
    Rule("I-1(xvi)(a)", "I", "Non-viable human/animal tissue, or microbial/recombinant origin", "D",
         lambda f: AND(_non_ivd(f), OR(B(f, "contains_nonviable_human_animal_tissue"), B(f, "contains_microbial_recombinant_tissue"))),
         ["contains_nonviable_human_animal_tissue", "contains_microbial_recombinant_tissue"], "rendered non-viable"),
    Rule("I-1(xvi)(b)", "I", "Non-viable animal tissue contacting intact skin only", "A",
         lambda f: AND(_non_ivd(f), B(f, "contains_nonviable_human_animal_tissue"), B(f, "animal_tissue_intact_skin_only"),
                       NOT(B(f, "contains_microbial_recombinant_tissue"))),
         ["contains_nonviable_human_animal_tissue", "animal_tissue_intact_skin_only"],
         "non-viable animal tissues, or their derivatives, that come in contact with intact skin only", overrides=["I-1(xvi)(a)"]),
    Rule("I-1(xvii)(a)", "I", "Sterilisation / end-point disinfection of devices, contact-lens care", "C",
         lambda f: AND(_non_ivd(f), OR(B(f, "sterilizes_or_endpoint_disinfects_devices"), B(f, "contact_lens_care"))),
         ["sterilizes_or_endpoint_disinfects_devices", "contact_lens_care"], "the sterilization of any other medical device"),
    Rule("I-1(xvii)(b)", "I", "Disinfection before sterilisation / end-point disinfection", "B",
         lambda f: AND(_non_ivd(f), B(f, "pre_sterilization_disinfection")), ["pre_sterilization_disinfection"],
         "before the latter is sterilized"),
    Rule("I-1(xviii)(a)", "I", "Contraception / STD prevention", "C",
         lambda f: AND(_non_ivd(f), B(f, "contraceptive_or_std_prevention")), ["contraceptive_or_std_prevention"],
         "prevention of the transmission of any sexually transmitted disease"),
    Rule("I-1(xviii)(b)", "I", "Contraceptive - implantable or long-term invasive", "D",
         lambda f: AND(_non_ivd(f), B(f, "contraceptive_or_std_prevention"),
                       OR(EQ(f, "invasiveness", "implantable"),
                          AND(IN(f, "invasiveness", ["body_orifice", "surgically_invasive"]), EQ(f, "duration", "long_term")))),
         ["contraceptive_or_std_prevention", "invasiveness", "duration"],
         "implantable medical device or an invasive medical device intended for long term use", overrides=["I-1(xviii)(a)"]),
]

PART_II = [
    Rule("II-2(i)(a)", "II", "IVD - donor screening or life-threatening agent with high propagation risk", "D",
         lambda f: AND(_ivd(f), OR(B(f, "ivd_blood_tissue_donor_screening"), B(f, "ivd_life_threatening_high_propagation"))),
         ["is_ivd", "ivd_blood_tissue_donor_screening", "ivd_life_threatening_high_propagation"],
         "causes a life-threatening disease with a high risk of"),
    Rule("II-2(i)(b)", "II", "IVD - STD agents, CSF/blood infections, prenatal, cancer, genetic, critical monitoring, etc.", "C",
         lambda f: AND(_ivd(f), OR(*[B(f, k) for k in [
             "ivd_sexually_transmitted_agent", "ivd_csf_blood_limited_propagation", "ivd_erroneous_result_death_disability",
             "ivd_prenatal_immune_status", "ivd_infective_status_life_threatening", "ivd_cancer_or_therapy_selection",
             "ivd_human_genetic_testing", "ivd_monitoring_life_threatening", "ivd_life_threatening_infection_management",
             "ivd_congenital_foetal_screening"]])),
         ["is_ivd", "ivd_sexually_transmitted_agent", "ivd_cancer_or_therapy_selection", "ivd_human_genetic_testing",
          "ivd_monitoring_life_threatening", "ivd_life_threatening_infection_management"],
         "detecting the presence of, or exposure to, a sexually transmitted"),
    Rule("II-2(ii)(a)", "II", "IVD - blood grouping / tissue typing for compatibility", "C",
         lambda f: AND(_ivd(f), B(f, "ivd_blood_grouping_tissue_typing")), ["is_ivd", "ivd_blood_grouping_tissue_typing"],
         "blood grouping or tissue typing to ensure the immunological compatibility"),
    Rule("II-2(ii)(b)", "II", "IVD - ABO, Rhesus, Duffy, Kell, Kidd, HLA typing", "D",
         lambda f: AND(_ivd(f), B(f, "ivd_blood_grouping_tissue_typing"), B(f, "ivd_abo_rh_duffy_kell_kidd_hla")),
         ["is_ivd", "ivd_blood_grouping_tissue_typing", "ivd_abo_rh_duffy_kell_kidd_hla"], "the Kell system, the Kidd system",
         overrides=["II-2(ii)(a)"]),
    Rule("II-2(iii)(a)", "II", "IVD - self-testing", "C",
         lambda f: AND(_ivd(f), B(f, "ivd_self_testing")), ["is_ivd", "ivd_self_testing"], "if it is intended to be used for self-testing"),
    Rule("II-2(iii)(b)", "II", "IVD - self-testing, non-critical or preliminary results", "B",
         lambda f: AND(_ivd(f), B(f, "ivd_self_testing"), B(f, "ivd_self_test_noncritical_or_preliminary")),
         ["is_ivd", "ivd_self_testing", "ivd_self_test_noncritical_or_preliminary"], "preliminary test results which require confirmation",
         overrides=["II-2(iii)(a)"]),
    Rule("II-2(iv)", "II", "IVD - near-patient blood gas / blood glucose", "C",
         lambda f: AND(_ivd(f), B(f, "ivd_near_patient_blood_gas_glucose")), ["is_ivd", "ivd_near_patient_blood_gas_glucose"],
         "near-patient testing in a blood gas analysis"),
    Rule("II-2(v)", "II", "IVD - reagents/articles, instruments, specimen receptacles", "A",
         lambda f: AND(_ivd(f), B(f, "ivd_reagent_instrument_or_receptacle")), ["is_ivd", "ivd_reagent_instrument_or_receptacle"],
         "a specimen receptacle"),
    Rule("II-2(vi)(a)", "II", "Other IVD devices (none of (i)-(v) apply)", "B",
         lambda f: _ivd(f), ["is_ivd"], "(i) to (v) of paragraph 2 do not apply",
         note="residual: applies only if (i)-(v) do not apply"),
    Rule("II-2(vi)(b)", "II", "IVD control material without assigned value", "B",
         lambda f: AND(_ivd(f), B(f, "ivd_control_without_assigned_value")), ["is_ivd", "ivd_control_without_assigned_value"],
         "without a quantitative or qualitative assigned value"),
]

ALL_RULES = PART_I + PART_II
RULES_BY_ID = {r.rule_id: r for r in ALL_RULES}
RESIDUAL = {"I-1(iv)": [r.rule_id for r in PART_I if re.match(r"I-1\((i|ii|iii)\)", r.rule_id)],
            "I-1(xiv)": [r.rule_id for r in PART_I if re.match(r"I-1\((xii|xiii)\)", r.rule_id)],
            "II-2(vi)(a)": [r.rule_id for r in PART_II if re.match(r"II-2\((i|ii|iii|iv|v)\)", r.rule_id)]}


# ---------------------------------------------------------------------------
# Derivations from raw user inputs
# ---------------------------------------------------------------------------
def duration_from_minutes(minutes):
    if minutes is None:
        return None
    if minutes < 60:
        return "transient"          # MDR rule 3(zv)
    if minutes <= 30 * 24 * 60:
        return "short_term"         # MDR rule 3(zr)
    return "long_term"              # MDR rule 3(za)


def facts_from_input(d: dict) -> Facts:
    """Map a user input record onto Facts. Unknown keys are ignored; None means unknown."""
    f = Facts()
    for k in ALL_FACTS:
        if d.get(k) is not None:
            f.set(k, d[k], "user")
    if f.get("duration") is None and d.get("duration_minutes") is not None:
        f.set("duration", duration_from_minutes(d["duration_minutes"]), "derived:duration_minutes")
    ps = (d.get("power_source") or "").lower()
    if f.get("active") is None and ps:
        f.set("active", ps not in ("none", "manual", "passive", "no"), "derived:power_source")
    if f.get("invasiveness") == "non_invasive" and f.get("contact") is None and d.get("body_contact"):
        bc = d["body_contact"].lower()
        for c in CATEGORICAL["contact"]:
            if c.replace("_", " ") in bc:
                f.set("contact", c, "derived:body_contact")
    return f


# ---------------------------------------------------------------------------
# Free-text fact suggestion (never overrides user-provided facts)
# ---------------------------------------------------------------------------
TEXT_PATTERNS = [
    ("is_ivd", True, r"\bin[- ]?vitro\b|\bivd\b|\breagent\b|\bassay\b|\btest kit\b|\brapid test\b|\banalyser\b|\banalyzer\b"),
    ("invasiveness", "implantable", r"\bimplant(able|ed)?\b|\bstent\b|\bpacemaker\b|\bprosthes[ie]s\b|\bbone (screw|plate)\b"),
    ("invasiveness", "surgically_invasive", r"\bscalpel\b|\bneedle\b|\bcatheter\b|\bcannula\b|\bsurgical(ly)? invasive\b|\btrocar\b|\bforceps\b|\bsuture\b|\binserted (through|into) the skin\b"),
    ("invasiveness", "body_orifice", r"\bendotracheal\b|\burinary catheter\b|\bnasal\b|\boral\b|\bvaginal\b|\brectal\b|\bear canal\b|\bcontact lens\b|\bspeculum\b|\bendoscop"),
    ("invasiveness", "non_invasive", r"\bdressing\b|\bpatch\b|\bbandage\b|\bplaster\b|\bnon[- ]invasive\b|\bworn on the skin\b"),
    ("contact", "injured_skin", r"\bwound|\bulcer|\bburns?\b|\binjured skin\b"),
    ("contact", "intact_skin", r"\bintact skin\b|\bapplied to the skin\b|\bworn on the skin\b"),
    ("wound_depth", "breached_dermis_secondary_intention", r"\bchronic (wound|ulcer)|\bdiabetic foot ulcer|\bpressure (ulcer|sore)|\bcannot heal by primary intention|\bfull[- ]thickness\b"),
    ("wound_depth", "breached_dermis_primary_intention", r"\bbreached the dermis\b|\bsurgical (incision|wound)\b"),
    ("active", True, r"\bbattery\b|\bmains\b|\bac[- ]powered\b|\belectric(al|ally)?\b|\bpowered\b|\bsoftware\b|\blaser\b|\bultrasound\b|\bx[- ]?ray\b"),
    ("active", False, r"\bmanual\b|\bnon[- ]powered\b|\bhand[- ]held instrument\b"),
    ("emits_ionising_radiation_diagnostic", True, r"\bx[- ]?ray\b|\bcomputed tomography\b|\bct scanner\b|\bfluoroscop|\bangiograph"),
    ("supplies_ionising_radiation", True, r"\bbrachytherapy\b|\bradiotherap|\blinear accelerator\b|\bradioactive source\b"),
    ("energy_potentially_hazardous", True, r"\bionising\b|\bionizing\b|\bradiotherap|\bablation\b|\bhigh[- ]frequency surgical\b|\bdefibrillat"),
    ("cns_or_central_circulatory_contact", True, r"\bcoronary\b|\bheart\b|\bcardiac\b|\baort(a|ic)\b|\bintracranial\b|\bspinal cord\b|\bcentral nervous\b|\bcerebral\b"),
    ("monitors_vital_processes", True, r"\bmonitor(ing)?\b.*\b(ecg|blood pressure|respirat|oxygen saturation|spo2|heart rate)\b"),
    ("vital_monitoring_immediate_danger", True, r"\b(icu|intensive care|anaesthesia|anesthesia|critical care)\b.*\bmonitor|\bapnoea monitor\b"),
    ("life_supporting", True, r"\blife[- ]support|\bventilator\b|\bheart valve\b"),
    ("biological_effect_or_absorbed", True, r"\babsorbable\b|\bbioabsorbable\b|\bresorbable\b|\bbiological effect\b"),
    ("incorporates_medicinal_product", True, r"\bdrug[- ]eluting\b|\bheparin[- ]coated\b|\bantibiotic[- ]loaded\b|\bmedicated\b"),
    ("contains_nonviable_human_animal_tissue", True, r"\bbovine\b|\bporcine\b|\bcollagen\b|\banimal tissue\b|\bxenograft\b|\ballograft\b"),
    ("sterilizes_or_endpoint_disinfects_devices", True, r"\bsteriliz(er|ation)\b|\bsteriliser\b|\bautoclave\b|\bhigh[- ]level disinfect"),
    ("contact_lens_care", True, r"\bcontact lens (solution|care|cleaning|disinfect)"),
    ("contraceptive_or_std_prevention", True, r"\bcondom\b|\bcontracept|\bintrauterine device\b|\biud\b"),
    ("placed_in_teeth", True, r"\bdental (filling|implant|restorat|cement)\b|\btooth\b|\bteeth\b"),
    ("reusable_surgical_instrument", True, r"\breusable\b.*\b(scissors|forceps|scalpel handle|retractor|clamp|surgical instrument)\b|\b(scissors|forceps|retractor|clamp)\b.*\breusable\b"),
    ("is_blood_bag", True, r"\bblood bag\b"),
    ("administers_or_removes_substances", True, r"\binfusion pump\b|\bsyringe pump\b|\bsuction\b|\baspirat"),
    ("ivd_blood_tissue_donor_screening", True, r"\bdonor screening\b|\bblood (bank|donor)\b"),
    ("ivd_life_threatening_high_propagation", True, r"\bhiv\b|\bhepatitis [bc]\b|\bhbsag\b|\bhcv\b|\bhtlv\b"),
    ("ivd_sexually_transmitted_agent", True, r"\bsyphilis\b|\bchlamydia trachomatis\b|\bgonorrh|\bsexually transmitted\b"),
    ("ivd_cancer_or_therapy_selection", True, r"\bcancer\b|\btumou?r marker\b|\bpsa\b|\boncolog"),
    ("ivd_human_genetic_testing", True, r"\bgenetic\b|\bgenotyp|\bcystic fibrosis\b|\bhuntington"),
    ("ivd_self_testing", True, r"\bself[- ]test|\bhome use\b|\bover[- ]the[- ]counter\b|\bpregnancy test\b"),
    ("ivd_near_patient_blood_gas_glucose", True, r"\bglucometer\b|\bblood glucose\b|\bblood gas\b"),
    ("ivd_blood_grouping_tissue_typing", True, r"\bblood group|\bblood typing\b|\btissue typing\b|\bhla\b"),
    ("ivd_abo_rh_duffy_kell_kidd_hla", True, r"\babo\b|\brh(esus)?\b|\bduffy\b|\bkell\b|\bkidd\b|\bhla\b"),
    ("ivd_reagent_instrument_or_receptacle", True, r"\bspecimen (container|receptacle|collection tube)\b|\bculture medi|\bgeneral[- ]purpose reagent\b"),
]


def infer_facts_from_text(text: str, facts: Facts) -> Facts:
    """Suggest facts from description text. Only fills facts that are still unknown."""
    t = (text or "").lower()
    for key, val, pat in TEXT_PATTERNS:
        if facts.get(key) is not None:
            continue
        m = re.search(pat, t)
        if m:
            facts.set(key, val, f"inferred:'{m.group(0)[:40]}'")
    if facts.get("is_ivd") is None and facts.get("invasiveness") is not None:
        facts.set("is_ivd", False, "inferred:no in-vitro diagnostic wording")
    if facts.get("is_ivd") is True:
        for k in ("invasiveness", "active"):
            if facts.provenance.get(k, "").startswith("inferred"):
                facts.values.pop(k, None); facts.provenance.pop(k, None)
    if facts.get("active") is True and facts.get("active_type") is None:
        if re.search(r"\bdiagnos|\bimaging\b|\bmonitor|\bmeasur|\bsensor\b", t):
            facts.set("active_type", "diagnostic", "inferred:diagnostic wording")
        elif re.search(r"\btherap|\btreat|\bstimulat|\bablat|\bheat", t):
            facts.set("active_type", "therapeutic", "inferred:therapeutic wording")
    return facts


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
@dataclass
class RuleResult:
    rule_id: str
    heading: str
    status: str               # APPLIES | NOT_APPLICABLE | UNRESOLVED | SUPERSEDED
    klass: Optional[str]
    missing_facts: list
    inferred_facts_used: list
    superseded_by: list
    anchor: str


def evaluate(facts: Facts) -> dict:
    results = {}
    for r in ALL_RULES:
        cond = r.condition(facts)
        k = r.klass(facts)
        if cond is None:
            missing = [x for x in r.facts if facts.get(x) is None]
            status = "UNRESOLVED"
        elif cond:
            missing, status = [], "APPLIES"
        else:
            missing, status = [], "NOT_APPLICABLE"
        inferred = [x for x in r.facts if facts.provenance.get(x, "").startswith("inferred")]
        results[r.rule_id] = RuleResult(r.rule_id, r.heading, status, k if k in CLASS_ORDER else None,
                                        missing, inferred if status == "APPLIES" else [], [], r.anchor)
    # residual rules: only if their sibling rules do not apply
    for res_id, siblings in RESIDUAL.items():
        rr = results[res_id]
        sib_status = [results[s].status for s in siblings]
        if rr.status == "APPLIES":
            if "APPLIES" in sib_status:
                rr.status, rr.superseded_by = "SUPERSEDED", [s for s in siblings if results[s].status == "APPLIES"]
            elif "UNRESOLVED" in sib_status:
                rr.status = "UNRESOLVED"
                rr.missing_facts = sorted({m for s in siblings for m in results[s].missing_facts})
    # exceptions ("subject to clause ...")
    for r in ALL_RULES:
        if results[r.rule_id].status == "APPLIES":
            for o in r.overrides:
                if results[o].status in ("APPLIES", "UNRESOLVED"):
                    results[o].superseded_by.append(r.rule_id)
                    results[o].status = "SUPERSEDED"
    applicable = [x for x in results.values() if x.status == "APPLIES" and x.klass]
    final = max(applicable, key=lambda x: CLASS_ORDER[x.klass]) if applicable else None
    final_class = final.klass if final else None
    unresolved_higher = [x for x in results.values() if x.status == "UNRESOLVED" and x.klass and
                         (final_class is None or CLASS_ORDER[x.klass] > CLASS_ORDER[final_class])]
    # unresolved exceptions that could replace a deciding rule (possibly lowering the class)
    deciding = {x.rule_id for x in applicable if final_class and x.klass == final_class}
    exc_by_target = {d: [r.rule_id for r in ALL_RULES if results[r.rule_id].status == "UNRESOLVED" and d in r.overrides]
                     for d in deciding}
    # only matters if every deciding rule could be displaced by an unresolved exception
    unresolved_exceptions = ([results[e] for d in deciding for e in exc_by_target[d]]
                             if deciding and all(exc_by_target[d] for d in deciding) else [])
    missing_questions = {}
    for x in unresolved_higher + unresolved_exceptions:
        for m in x.missing_facts:
            missing_questions.setdefault(m, BOOLEAN_FACTS.get(m, f"Please specify '{m}' ({CATEGORICAL.get(m)})"))
    return dict(
        rule_class=final_class,
        deciding_rules=[x.rule_id for x in applicable if final_class and x.klass == final_class],
        applicable=applicable,
        unresolved_higher=unresolved_higher,
        unresolved_exceptions=unresolved_exceptions,
        missing_questions=missing_questions,
        resolved=final_class is not None and not unresolved_higher and not unresolved_exceptions,
        inferred_in_decision=sorted({i for x in applicable if final_class and x.klass == final_class for i in x.inferred_facts_used}),
        all_results=results,
    )
