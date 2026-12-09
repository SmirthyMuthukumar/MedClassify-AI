"""Version-aware conflict detection.

1. Catalogue conflicts  - the same device listed with different classes, within one
                          list or across lists; resolved (tentatively) by list date
                          only when dates are reliable enough to say so.
2. Match-time conflicts - the top catalogue matches for a query disagree.
3. Provision versions   - First Schedule clauses compared between the original
                          (G.S.R. 78(E), 2017) and consolidated (G.S.R. 777(E), 2022) texts.
4. Amendment currency   - notifications published after the consolidated text, and
                          whether they touch rule 4 / the First Schedule.
"""
from __future__ import annotations
import difflib
import re
import pandas as pd

STRONG_DATE_SOURCES = {"filename", "gazette_text"}


def catalogue_conflicts(cat: pd.DataFrame, registry: pd.DataFrame | None = None) -> pd.DataFrame:
    ds = {}
    if registry is not None:
        ds = dict(zip(registry.file_name, registry.date_source))
        dates = dict(zip(registry.file_name, registry.version_date))
        cat = cat.assign(list_date=cat.source_file.map(dates).fillna(cat.list_date))
    rows = []
    for key, d in cat[cat.risk_class.isin(list("ABCD"))].groupby("device_key"):
        if d.risk_class.nunique() < 2:
            continue
        files = d.source_file.unique()
        ctype = "intra-list" if len(files) == 1 else "cross-list"
        # version resolution: latest-dated list with a single class
        resolution, latest_class, basis = "unresolved", None, ""
        dd = d.dropna(subset=["list_date"])
        if len(files) > 1 and len(dd):
            latest_date = dd.list_date.max()
            latest = dd[dd.list_date == latest_date]
            older = dd[dd.list_date < latest_date]
            if latest.risk_class.nunique() == 1 and len(older):
                latest_class = latest.risk_class.iloc[0]
                strength = {ds.get(f, None) for f in latest.source_file} | {ds.get(f, None) for f in older.source_file}
                weak = not strength <= STRONG_DATE_SOURCES
                resolution = "latest-list-differs (dates weak: verify)" if weak else "superseded-by-latest-list"
                basis = f"latest list dated {latest_date}"
        rows.append(dict(device_key=key, device_name=d.device_name.iloc[0], classes=" / ".join(sorted(d.risk_class.unique())),
                         n_entries=len(d), conflict_type=ctype, resolution=resolution, latest_class=latest_class,
                         basis=basis,
                         entries="; ".join(f"{r.risk_class} [{r.source_file[:40]} p.{r.source_page}, {r.list_date}]"
                                           for r in d.itertuples())))
    return pd.DataFrame(rows).sort_values(["conflict_type", "device_key"]).reset_index(drop=True)


GENERIC_WORDS = {"device", "devices", "system", "systems", "unit", "kit", "set", "assembly", "equipment", "apparatus",
                 "instrument", "the", "and", "for", "of", "with", "a", "an", "medical"}


def _tokens(name: str) -> frozenset:
    w = re.findall(r"[a-z0-9]+", (name or "").lower())
    w = [x[:-1] if len(x) > 3 and x.endswith("s") and not x.endswith("ss") else x for x in w]  # crude singular
    return frozenset(x for x in w if x not in GENERIC_WORDS)


def same_device_name(a: str, b: str) -> bool:
    """Compare device names while allowing a narrow thermometer synonym."""
    tokens_a = set(_tokens(a))
    tokens_b = set(_tokens(b))

    # For thermometers only, digital/electronic may describe the same device type.
    if "thermometer" in tokens_a and "digital" in tokens_a:
        tokens_a.remove("digital")
        tokens_a.add("electronic")

    if "thermometer" in tokens_b and "digital" in tokens_b:
        tokens_b.remove("digital")
        tokens_b.add("electronic")

    return tokens_a == tokens_b and bool(tokens_a)

def match_conflicts(matches: pd.DataFrame, threshold: float = 0.90, query_name: str | None = None) -> dict:
    """Official-list lookup. Only entries whose name denotes the same device type as the
    query (same content words) count as a match; similar entries are reported as
    analogues - evidence for the reviewer, not a basis for a proposal."""
    if matches.empty:
        return dict(has_match=False, conflict=False, analogues=[])
    if query_name is not None:
        same = matches.device_name.map(lambda n: same_device_name(n, query_name))
    else:
        same = matches.name_sim >= 0.98
    strong = matches[same & (matches.name_sim >= threshold - 0.2)]
    analogues = matches[~same & (matches.name_sim >= 0.6)][["entry_id", "device_name", "risk_class", "name_sim"]] \
        .head(5).to_dict("records")
    if strong.empty:
        return dict(has_match=False, conflict=False, analogues=analogues)
    classes = sorted(strong.risk_class.unique())
    res = dict(has_match=True, conflict=len([c for c in classes if c in "ABCD"]) > 1, classes=classes, analogues=analogues,
               entries=strong[[c for c in ["entry_id", "device_name", "risk_class", "source_file", "source_page", "list_date",
                                           "list_date_source", "name_sim", "use_sim", "score"] if c in strong]]
               .to_dict("records"))
    if res["conflict"]:
        dated = strong.dropna(subset=["list_date"])
        if len(dated):
            latest = dated[dated.list_date == dated.list_date.max()]
            if latest.risk_class.nunique() == 1 and dated.list_date.nunique() > 1:
                res["latest_version_class"] = latest.risk_class.iloc[0]
                res["latest_version_date"] = latest.list_date.iloc[0]
                # the newest entry must carry a reliable date for the conflict to be treated as a version change
                res["dates_reliable"] = ("list_date_source" not in latest) or \
                    set(latest.list_date_source.fillna("unknown")) <= STRONG_DATE_SOURCES
                if not res["dates_reliable"]:
                    res["unresolved_reason"] = ("newest conflicting entry is dated only by PDF metadata "
                                                f"({res['latest_version_date']}); not treated as a version change")
                    res.pop("latest_version_class"); res.pop("latest_version_date")
    return res


# ---------------------------------------------------------------------------
# Provision-level comparison of First Schedule versions
# ---------------------------------------------------------------------------
_CLAUSE_RE = re.compile(r"\((?P<sub>[ivx]+)\)\s+(?P<head>[A-Z][^()]{5,120}?)(?=\s*\(a\)|\s+A[n]?\s)", re.S)


def join_chunks(texts: list) -> str:
    """Re-assemble overlapping chunks into running text (drops the repeated overlap)."""
    out = ""
    for t in texts:
        a = re.sub(r"\s+", " ", out[-400:])
        b = re.sub(r"\s+", " ", t)
        k = 0
        for n in range(min(len(a), len(b), 400), 20, -1):
            if a.endswith(b[:n]):
                k = n; break
        out = (re.sub(r"\s+", " ", out) + " " + b[k:]).strip()
    return out


def _schedule_text(chunks: pd.DataFrame, doc_title_contains: str) -> str:
    d = chunks[chunks.title.str.contains(doc_title_contains, regex=False)].sort_values(["page", "chunk_id"])
    t = join_chunks(d.text.tolist())
    t = re.sub(r"\s+", " ", t)
    i = [m.start() for m in re.finditer(r"(?i)first schedule\s*\[(?:see|refer) rule 4\]", t)]
    if not i:
        return ""
    t = t[i[-1]:]
    j = re.search(r"(?i)second schedule\s*\[", t)
    return t[: j.start()] if j else t


def _norm_clause(s):
    s = s.lower()
    s = re.sub(r"[“”\"'‘’.,;:—–\-]", " ", s)
    s = re.sub(r"\bmedica i\b", "medical", s)
    return re.sub(r"\s+", " ", s).strip()


def _split_clauses(t: str) -> dict:
    """Split schedule text into labelled clauses: Part/sub-paragraph/clause."""
    out = {}
    part = "I"
    parts = re.split(r"(?i)(part\s*ii\b)", t, maxsplit=1)
    for pi, body in enumerate([parts[0], parts[-1]] if len(parts) > 1 else [t]):
        part = "I" if pi == 0 else "II"
        subs = re.split(r"\s\((?=[ivx]+\)\s+[A-Z])", body)
        for s in subs[1:]:
            m = re.match(r"([ivx]+)\)\s+(.*)", s, re.S)
            if not m:
                continue
            sub, text = m.group(1), m.group(2)
            clauses = re.split(r"\s\((?=[a-g]\)\s+[A-Z])", " " + text)
            out[f"{part}-({sub})"] = clauses[0].strip()[:200]
            for c in clauses[1:]:
                mm = re.match(r"([a-g])\)\s+(.*)", c, re.S)
                if mm:
                    out[f"{part}-({sub})({mm.group(1)})"] = mm.group(2).strip()
    return out


def schedule_version_diff(chunks: pd.DataFrame) -> pd.DataFrame:
    old = _split_clauses(_schedule_text(chunks, "original notification"))
    new = _split_clauses(_schedule_text(chunks, "consolidated"))
    rows = []
    for k in sorted(set(old) | set(new), key=lambda x: (x[0], x)):
        a, b = old.get(k), new.get(k)
        if a and b:
            r = difflib.SequenceMatcher(None, _norm_clause(a).split(), _norm_clause(b).split()).ratio()
            status = "unchanged" if r >= 0.97 else "minor wording change" if r >= 0.85 else "CHANGED - review"
        else:
            r, status = None, "only in original" if a else "only in consolidated"
        rows.append(dict(clause=k, similarity=None if r is None else round(r, 3), status=status,
                         original=(a or "")[:300], consolidated=(b or "")[:300]))
    return pd.DataFrame(rows)


def amendment_currency(amendments: pd.DataFrame, cited_provisions=("rule 4", "First Schedule")) -> list:
    notes = []
    for a in amendments.itertuples():
        if not getattr(a, "after_consolidated_text", False):
            continue
        touches = any(p.lower() in str(a.provisions_amended).lower() for p in cited_provisions) or a.mentions_classification
        notes.append(dict(ref_no=a.ref_no, date=a.version_date, provisions=a.provisions_amended,
                          affects_classification=bool(touches),
                          note=("Published after the consolidated text; it amends the provisions used for "
                                "classification - re-check." if touches else
                                "Published after the consolidated text; parsed amendments do not touch rule 4 or the "
                                "First Schedule.")))
    return notes
