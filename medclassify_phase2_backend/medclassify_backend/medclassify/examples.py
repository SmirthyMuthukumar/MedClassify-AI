"""Worked test cases. Facts are written the way a reviewer would fill the input form.
`expected` is the class in the official list (or the class the First Schedule gives
for devices not on any list), used only to check the pipeline."""

NO_SPECIAL = dict(  # the "special rules" questions answered "no"
    incorporates_medicinal_product=False, contains_nonviable_human_animal_tissue=False,
    contains_microbial_recombinant_tissue=False, sterilizes_or_endpoint_disinfects_devices=False,
    contact_lens_care=False, pre_sterilization_disinfection=False, contraceptive_or_std_prevention=False)

NO_SURGICAL = dict(supplies_ionising_radiation=False, biological_effect_or_absorbed=False,
                   administers_medicinal_product=False, cns_or_central_circulatory_contact=False,
                   chemical_change_in_body=False, placed_in_teeth=False, life_supporting=False, breast_implant=False)

NO_NONINVASIVE = dict(channels_or_stores_for_infusion=False, channels_blood_or_stores_organs=False,
                      is_blood_bag=False, modifies_body_liquid_composition=False)

NO_ACTIVE_DIAG = dict(controls_class_c_therapeutic=False, supplies_absorbed_energy_diagnostic=False,
                      images_radiopharmaceutical=False, emits_ionising_radiation_diagnostic=False,
                      controls_ionising_diagnostic=False, administers_or_removes_substances=False)

CASES = [
    dict(case="Reusable abdominal scissors", expected="A",
         device=dict(device_name="Abdominal scissors, reusable",
                     intended_purpose="Hand-held surgical instrument to cut abdominal wall tissue during surgery; reusable, sterilised before use.",
                     is_ivd=False, invasiveness="surgically_invasive", duration_minutes=30, power_source="none",
                     connected_active_class="none", reusable_surgical_instrument=True, sterile=False, measuring_function=False,
                     **NO_SURGICAL, **NO_SPECIAL)),
    dict(case="Bioabsorbable craniofacial bone screw", expected="D",
         device=dict(device_name="Craniofacial bone screw, bioabsorbable",
                     intended_purpose="Implanted screw for fixation of craniofacial bone fractures, absorbed by the body over time.",
                     is_ivd=False, invasiveness="implantable", duration="long_term", power_source="none",
                     **{**NO_SURGICAL, "biological_effect_or_absorbed": True}, **NO_SPECIAL)),
    dict(case="Ethylene oxide sterilizer", expected="C",
         device=dict(device_name="Ethylene oxide gas sterilizer",
                     intended_purpose="Mains-powered chamber that sterilises other medical devices using ethylene oxide gas.",
                     is_ivd=False, invasiveness="non_invasive", contact="none", power_source="mains", active_type="other",
                     **NO_NONINVASIVE, **NO_ACTIVE_DIAG, energy_exchange_with_body=False,
                     **{**NO_SPECIAL, "sterilizes_or_endpoint_disinfects_devices": True})),
    dict(case="Pulse oximeter (critical-care monitoring)", expected="C",
         device=dict(device_name="Pulse oximeter",
                     intended_purpose="Non-invasive continuous monitoring of arterial oxygen saturation and pulse rate in critically ill patients.",
                     is_ivd=False, invasiveness="non_invasive", contact="intact_skin", power_source="battery", active_type="diagnostic",
                     **NO_NONINVASIVE, **{**NO_ACTIVE_DIAG, "supplies_absorbed_energy_diagnostic": True},
                     monitors_vital_processes=True, vital_monitoring_immediate_danger=True, illumination_only=False,
                     diagnosis_immediate_danger=False, **NO_SPECIAL)),
    dict(case="Volumetric infusion pump", expected="C",
         device=dict(device_name="Infusion pump",
                     intended_purpose="Mains/battery powered pump delivering IV fluids and medicines into the patient's vein at controlled rates.",
                     is_ivd=False, invasiveness="non_invasive", contact="none", power_source="mains", active_type="therapeutic",
                     **NO_NONINVASIVE, **{**NO_ACTIVE_DIAG, "administers_or_removes_substances": True},
                     administration_removal_hazardous=True, energy_exchange_with_body=False, **NO_SPECIAL)),
    dict(case="HIV-1/2 rapid antibody test (IVD, not on any list)", expected="D",
         device=dict(device_name="HIV-1/2 rapid antibody test",
                     intended_purpose="Lateral-flow immunoassay to detect antibodies to HIV-1/2 in human serum, plasma or whole blood.",
                     is_ivd=True, ivd_life_threatening_high_propagation=True)),
    dict(case="Absorbable perirectal spacer (list versions disagree)", expected="D",
         device=dict(device_name="Absorbable perirectal spacer",
                     intended_purpose="Absorbable hydrogel injected between prostate and rectum to reduce rectal radiation dose during prostate radiotherapy.",
                     is_ivd=False, invasiveness="implantable", duration="long_term", power_source="none",
                     **{**NO_SURGICAL, "biological_effect_or_absorbed": True}, **NO_SPECIAL)),
    dict(case="Artificial airway washing/disinfection jar (list conflict)", expected=None,
         device=dict(device_name="Artificial airway washing/disinfection jar",
                     intended_purpose="Container used to wash and disinfect artificial airways such as tracheostomy tubes.")),
    dict(case="Extended-wear contact lens (inputs disagree with list)", expected="B",
         device=dict(device_name="Contact Lens",
                     intended_purpose="Soft hydrogel lens placed on the cornea to correct refractive error; extended wear up to 30 nights.",
                     is_ivd=False, invasiveness="body_orifice", duration="long_term", power_source="none",
                     connected_active_class="none", oral_ear_nasal_cavity_only=False, absorbed_by_mucosa=False,
                     eye_surface_use=True, **NO_SPECIAL)),
    dict(case="Novel smart wound dressing (free text only)", expected=None,
         device=dict(device_name="Smart silver wound patch with moisture sensor",
                     description="Antimicrobial silver dressing for chronic diabetic foot ulcers that have breached the dermis; "
                                 "battery-powered sensor reports wound moisture to a phone app.")),
]

# Held-out check: list devices assessed WITHOUT the catalogue, so only rules + ML speak.
HOLDOUT = [
    dict(case="Intracranial vascular stent (catalogue disabled)", expected="D",
         device=dict(device_name="Bare-metal intracranial vascular stent",
                     intended_purpose="Implantable metal mesh tube placed in an intracranial artery to maintain patency.",
                     is_ivd=False, invasiveness="implantable", duration="long_term", power_source="none",
                     **{**NO_SURGICAL, "cns_or_central_circulatory_contact": True}, **NO_SPECIAL)),
    dict(case="Tongue depressor (catalogue disabled)", expected="A",
         device=dict(device_name="Tongue depressor",
                     intended_purpose="Flat wooden blade used to hold down the tongue during oral examination.",
                     is_ivd=False, invasiveness="body_orifice", duration="transient", power_source="none",
                     connected_active_class="none", eye_surface_use=False, absorbed_by_mucosa=False,
                     sterile=False, measuring_function=False, **NO_SPECIAL)),
]
