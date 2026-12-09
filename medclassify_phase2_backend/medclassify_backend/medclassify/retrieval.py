"""Evidence retrieval (RAG retrieval step) and catalogue matching.

* Lexical retrieval: TF-IDF (word 1-2 grams) - always available, no downloads.
* Optional dense retrieval: sentence-transformers, fused with lexical ranks by
  reciprocal rank fusion (RRF). Enabled automatically when the package and model
  are available (e.g. in Colab).
* Version awareness: chunks from a superseded version of a document family are
  collapsed onto their counterpart in the latest version; a superseded chunk with
  no counterpart is kept and flagged, because it may describe text that changed.
"""
from __future__ import annotations
import re
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def _norm(s: str) -> str:
    s = (s or "").lower().replace("—", "-").replace("–", "-")
    s = re.sub(r"[“”\"'‘’]", "", s)
    return re.sub(r"\s+", " ", s).strip()


class EvidenceIndex:
    def __init__(self, chunks: pd.DataFrame, use_dense: bool | None = None,
                 dense_model: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.chunks = chunks.reset_index(drop=True).copy()
        self.chunks["norm"] = self.chunks.text.map(_norm)
        self.vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", min_df=1)
        self.X = self.vec.fit_transform(self.chunks.text)
        self.dense = None
        if use_dense is not False:
            try:
                from sentence_transformers import SentenceTransformer
                self._st = SentenceTransformer(dense_model)
                self.dense = self._st.encode(self.chunks.text.tolist(), batch_size=64,
                                             normalize_embeddings=True, show_progress_bar=False)
            except Exception as e:  # offline or not installed
                if use_dense:
                    print("Dense retrieval unavailable:", e)
                self.dense = None
        self._map_versions()

    # -- version collapse ----------------------------------------------------
    @staticmethod
    def _shingles(text: str, n: int = 5) -> set:
        w = re.findall(r"[a-z0-9]+", text.lower())
        return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}

    def _map_versions(self, keep: float = 0.8):
        """For each chunk of a superseded version, measure how much of its text survives in
        the latest version (word 5-gram containment, robust to different chunk boundaries)."""
        c = self.chunks
        c["counterpart_in_latest"] = None
        c["containment_in_latest"] = np.nan
        for fam, d in c.groupby("family"):
            old = d[~d.is_latest_in_family]
            new = d[d.is_latest_in_family]
            if old.empty or new.empty:
                continue
            latest_sh = set().union(*[self._shingles(t) for t in new.text])
            S = cosine_similarity(self.X[old.index], self.X[new.index])
            best = S.argmax(axis=1)
            for i, (oi, b) in enumerate(zip(old.index, best)):
                sh = self._shingles(c.at[oi, "text"])
                cont = len(sh & latest_sh) / max(1, len(sh))
                c.at[oi, "containment_in_latest"] = cont
                if cont >= keep:
                    c.at[oi, "counterpart_in_latest"] = new.index[b]

    # -- search --------------------------------------------------------------
    def search(self, query: str, k: int = 8, doc_types=None, prefer_latest: bool = True) -> pd.DataFrame:
        q = self.vec.transform([query])
        lex = cosine_similarity(q, self.X).ravel()
        order_lex = np.argsort(-lex)
        rank = {i: r for r, i in enumerate(order_lex[:200])}
        score = {i: 1.0 / (60 + r) for i, r in rank.items()}
        if self.dense is not None:
            qd = self._st.encode([query], normalize_embeddings=True)
            ds = (self.dense @ qd.T).ravel()
            for r, i in enumerate(np.argsort(-ds)[:200]):
                score[i] = score.get(i, 0) + 1.0 / (60 + r)
        cand = sorted(score, key=lambda i: -score[i])
        out, seen = [], set()
        for i in cand:
            row = self.chunks.loc[i]
            if doc_types and row.doc_type not in doc_types:
                continue
            note = ""
            if prefer_latest and not row.is_latest_in_family:
                cp = row.counterpart_in_latest
                if cp is not None and not pd.isna(cp):
                    i = int(cp); row = self.chunks.loc[i]
                    note = "same provision also in superseded version"
                else:
                    note = "SUPERSEDED VERSION - no matching text in latest version (possibly amended)"
            if i in seen:
                continue
            seen.add(i)
            out.append(dict(chunk_id=row.chunk_id, title=row.title, ref_no=row.ref_no, doc_type=row.doc_type,
                            version_date=row.version_date, date_source=row.date_source, page=int(row.page),
                            is_latest=bool(row.is_latest_in_family), lexical=float(lex[i]),
                            fused=float(score.get(i, 0)), version_note=note, text=row.text))
            if len(out) >= k:
                break
        return pd.DataFrame(out)

    # -- provision lookup ----------------------------------------------------
    def provision(self, anchor: str, family: str = "MDR-2017") -> dict:
        """Locate a rule's anchor phrase in the latest and superseded versions of the rules."""
        a = _norm(anchor)
        fam = self.chunks[self.chunks.family == family]
        hits = fam[fam.norm.str.contains(re.escape(a), regex=True)]
        res = {"anchor": anchor, "latest": None, "superseded": None}
        for latest, key in ((True, "latest"), (False, "superseded")):
            h = hits[hits.is_latest_in_family == latest]
            # prefer the hit inside the First Schedule (rule text occurs late in the document)
            if len(h):
                r = h.sort_values("page").iloc[-1]
                res[key] = dict(chunk_id=r.chunk_id, title=r.title, ref_no=r.ref_no, page=int(r.page),
                                version_date=r.version_date, text=r.text)
        res["found_in_both_versions"] = bool(res["latest"] and res["superseded"])
        res["status"] = ("consistent across versions" if res["found_in_both_versions"] else
                         "only in latest version" if res["latest"] else
                         "only in superseded version - verify" if res["superseded"] else "not located")
        return res


def _name_norm(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower())
    return re.sub(r"\s+", " ", s).strip()


class CatalogueMatcher:
    """Fuzzy matching of a proposed device against the official classification lists."""

    def __init__(self, catalogue: pd.DataFrame):
        self.cat = catalogue.reset_index(drop=True)
        self.v_name = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self.Xn = self.v_name.fit_transform(self.cat.device_name.fillna("").map(_name_norm))
        self.v_use = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        self.Xu = self.v_use.fit_transform(self.cat.intended_use.fillna(""))

    def match(self, name: str, purpose: str = "", k: int = 8, exclude_ids=None) -> pd.DataFrame:
        sn = cosine_similarity(self.v_name.transform([_name_norm(name or "")]), self.Xn).ravel()
        su = cosine_similarity(self.v_use.transform([purpose or ""]), self.Xu).ravel() if purpose else np.zeros_like(sn)
        comb = 0.75 * sn + 0.25 * su if purpose else sn
        df = self.cat.assign(name_sim=sn, use_sim=su, score=comb)
        if exclude_ids is not None:
            df = df[~df.entry_id.isin(exclude_ids)]
        return df.sort_values("score", ascending=False).head(k)
