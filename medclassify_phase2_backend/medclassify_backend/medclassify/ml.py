"""Machine-learning component: text classifier over the official classification lists,
with SHAP explanations.

The model learns P(class | device name + intended use) from the CDSCO lists. It is a
supporting signal only - it never decides a class on its own (see engine.py).

Evaluation uses GroupKFold on the normalised device name so that the same device
appearing in several lists cannot leak between train and test folds.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.metrics import classification_report, confusion_matrix, f1_score, accuracy_score

CLASSES = ["A", "B", "C", "D"]


def training_frame(catalogue: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = catalogue[catalogue.risk_class.isin(CLASSES)].copy()
    df["text"] = df.device_name.fillna("") + " . " + df.intended_use.fillna("")
    n0 = len(df)
    conflicted = df.groupby("device_key").risk_class.nunique()
    conflicted = set(conflicted[conflicted > 1].index)
    df = df[~df.device_key.isin(conflicted)]                      # label noise: excluded, reported as conflicts
    df = df.drop_duplicates(subset=["device_key", "risk_class", "intended_use"])
    stats = dict(rows_in_catalogue=n0, conflicted_device_keys_excluded=len(conflicted), training_rows=len(df),
                 class_counts=df.risk_class.value_counts().to_dict())
    return df.reset_index(drop=True), stats


def make_model(C: float = 4.0):
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, stop_words="english", max_features=25000)
    clf = LogisticRegression(C=C, max_iter=3000, class_weight="balanced")
    return vec, clf


def cross_validate(df: pd.DataFrame, n_splits: int = 5, C: float = 4.0, seed: int = 0) -> dict:
    y = df.risk_class.values
    groups = df.device_key.values
    preds = np.empty(len(df), dtype=object)
    probs = np.zeros((len(df), len(CLASSES)))
    for tr, te in GroupKFold(n_splits=n_splits).split(df.text, y, groups):
        vec, clf = make_model(C)
        Xtr = vec.fit_transform(df.text.iloc[tr])
        clf.fit(Xtr, y[tr])
        P = clf.predict_proba(vec.transform(df.text.iloc[te]))
        P_full = np.zeros((len(te), len(CLASSES)))
        for j, c in enumerate(clf.classes_):
            P_full[:, CLASSES.index(c)] = P[:, j]
        probs[te] = P_full
        preds[te] = np.array(CLASSES)[P_full.argmax(1)]
    conf = probs.max(1)
    out = dict(
        accuracy=accuracy_score(y, preds), macro_f1=f1_score(y, preds, average="macro"),
        report=classification_report(y, preds, labels=CLASSES, output_dict=True, zero_division=0),
        confusion=pd.DataFrame(confusion_matrix(y, preds, labels=CLASSES), index=[f"true {c}" for c in CLASSES],
                               columns=[f"pred {c}" for c in CLASSES]),
        # selective prediction: how accurate is the model when it is confident?
        coverage_vs_accuracy=pd.DataFrame([
            dict(threshold=t, coverage=float((conf >= t).mean()),
                 accuracy=float((preds[conf >= t] == y[conf >= t]).mean()) if (conf >= t).any() else np.nan)
            for t in (0.0, 0.5, 0.6, 0.7, 0.8, 0.9)]),
        # errors that under-classify are the dangerous ones
        under_classification_rate=float(np.mean([CLASSES.index(p) < CLASSES.index(t) for p, t in zip(preds, y)])),
    )
    return out


class TextClassifier:
    def __init__(self, C: float = 4.0):
        self.vec, self.clf = make_model(C)
        self.background = None
        self._shap = None

    def fit(self, df: pd.DataFrame):
        X = self.vec.fit_transform(df.text)
        self.clf.fit(X, df.risk_class.values)
        self.mean_x = np.asarray(X.mean(axis=0)).ravel()
        self.feature_names = np.array(self.vec.get_feature_names_out())
        rng = np.random.default_rng(0)
        idx = rng.choice(X.shape[0], size=min(200, X.shape[0]), replace=False)
        self.background = X[idx]
        return self

    def predict_proba(self, text: str) -> dict:
        P = self.clf.predict_proba(self.vec.transform([text]))[0]
        return {c: float(p) for c, p in zip(self.clf.classes_, P)}

    def explain(self, text: str, klass: str, top: int = 10, method: str = "auto") -> dict:
        """Token contributions to the log-odds of `klass`.

        method="shap": shap.LinearExplainer (interventional, independent masker).
        method="exact": closed form for a linear model, phi_j = w_j * (x_j - E[x_j]),
        which is what LinearExplainer computes under feature independence. "auto"
        tries SHAP and falls back to the closed form.
        """
        x = self.vec.transform([text])
        ci = list(self.clf.classes_).index(klass)
        phi, used = None, "exact-linear-shap"
        if method in ("auto", "shap"):
            try:
                import shap
                if self._shap is None:
                    # interventional (independent) perturbation; background passed as a sparse matrix
                    self._shap = shap.LinearExplainer(self.clf, self.background)
                sv = self._shap.shap_values(x)
                if isinstance(sv, list):                      # older shap: list of (n, f) per class
                    vals = np.asarray(sv[ci].todense() if hasattr(sv[ci], "todense") else sv[ci])[0]
                else:
                    sv = sv.toarray() if hasattr(sv, "toarray") else np.asarray(sv)
                    vals = sv[0, :, ci] if sv.ndim == 3 else sv[0]
                phi = np.asarray(vals).ravel()
                used = f"shap {shap.__version__} LinearExplainer"
            except Exception as e:
                if method == "shap":
                    raise
                self.shap_error = repr(e)
                phi = None
        if phi is None:
            w = self.clf.coef_[ci]
            xd = x.toarray().ravel()
            phi = w * (xd - self.mean_x)
        present = x.nonzero()[1]
        contrib = sorted(((self.feature_names[j], float(phi[j])) for j in present), key=lambda t: -abs(t[1]))
        return dict(method=used, klass=klass, top_features=contrib[:top],
                    base_value_note="contributions are to the log-odds of the class relative to the training-set average")
