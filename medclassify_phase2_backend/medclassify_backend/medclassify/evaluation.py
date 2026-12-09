"""Held-out evaluation of the hybrid engine on official list entries.

For a random sample of list entries, the engine is run on the entry's name and
intended use only (free text), with every catalogue entry of the same device
excluded from matching and the ML model retrained without those devices. This
measures what the system does for a device it has never seen: how often it
proposes a class, how often that class is right, and how often it under-classifies.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from .ml import TextClassifier, training_frame, CLASSES
from .rules import CLASS_ORDER


def holdout_hybrid(pipeline, n_per_class: int = 40, seed: int = 0, folds: int = 5) -> tuple[pd.DataFrame, dict]:
    df, _ = training_frame(pipeline.catalogue)
    rng = np.random.default_rng(seed)
    sample = pd.concat([d.sample(min(n_per_class, len(d)), random_state=seed) for _, d in df.groupby("risk_class")])
    keys = sample.device_key.unique()
    fold_of = {k: i % folds for i, k in enumerate(rng.permutation(keys))}
    original_model = pipeline.model
    rows = []
    try:
        for f in range(folds):
            test_keys = {k for k, v in fold_of.items() if v == f}
            pipeline.model = TextClassifier().fit(df[~df.device_key.isin(test_keys)])
            for r in sample[sample.device_key.isin(test_keys)].itertuples():
                excl = pipeline.catalogue[pipeline.catalogue.device_key == r.device_key].entry_id
                rep = pipeline.assess(dict(device_name=r.device_name, intended_purpose=r.intended_use),
                                      use_catalogue=True, exclude_catalogue_ids=set(excl))
                p = rep["proposal"]
                rows.append(dict(entry_id=r.entry_id, device=r.device_name, true=r.risk_class,
                                 status=p["decision_status"], proposed=p["proposed_class"],
                                 rule=rep["rule_engine"]["class_"], ml=rep["ml"]["predicted"] if rep["ml"] else None,
                                 ml_conf=rep["ml"]["confidence"] if rep["ml"] else None))
    finally:
        pipeline.model = original_model
    res = pd.DataFrame(rows)
    prop = res[res.proposed.notna()]
    summ = dict(n=len(res), proposal_rate=len(prop) / len(res),
                accuracy_when_proposed=float((prop.proposed == prop.true).mean()) if len(prop) else np.nan,
                under_classification_when_proposed=float(np.mean([CLASS_ORDER[a] < CLASS_ORDER[b] for a, b in zip(prop.proposed, prop.true)])) if len(prop) else np.nan,
                ml_only_accuracy=float((res.ml == res.true).mean()),
                status_counts=res.status.value_counts().to_dict())
    return res, summ
