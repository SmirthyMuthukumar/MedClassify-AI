"""One-call build of every Phase-1 data artefact from the CDSCO corpus folder."""
from __future__ import annotations
import json, re, time
from pathlib import Path
import pandas as pd

from .catalogue import build_catalogue
from .documents import build_registry, build_corpus, parse_amendments, amendments_after_consolidation
from .conflicts import catalogue_conflicts, schedule_version_diff


def coverage_report(catalogue: pd.DataFrame, list_dir: Path) -> pd.DataFrame:
    """Declared device counts per category (category-wise list) vs rows parsed."""
    import pdfplumber
    f = next(Path(list_dir).glob("Final Classification of MD.pdf"), None)
    if f is None:
        return pd.DataFrame()
    declared = []
    with pdfplumber.open(str(f)) as pdf:
        for i, p in enumerate(pdf.pages, start=1):
            t = p.extract_text() or ""
            m = re.search(r"Name of Category:\s*(.+?)\s*Total No\. of Devices:\s*(\d+)?", t, re.S)
            if m:
                declared.append(dict(category_page=i, category=re.sub(r"\s+", " ", m.group(1)).strip(),
                                     declared=int(m.group(2)) if m.group(2) else None))
    d = pd.DataFrame(declared)
    sub = catalogue[catalogue.source_file == f.name]
    # parsed rows belonging to each category = rows between this category page and the next
    bounds = list(d.category_page) + [10 ** 6]
    d["parsed"] = [int(((sub.source_page > a) & (sub.source_page < b)).sum()) for a, b in zip(bounds[:-1], bounds[1:])]
    d["status"] = [("ok" if (x is None or x == y) else "MISMATCH") if y else "NOT PARSED (scanned/missing)"
                   for x, y in zip(d.declared, d.parsed)]
    return d


def build_all(corpus_dir: str | Path, out_dir: str | Path, ocr: bool = True, verbose: bool = True) -> dict:
    corpus_dir, out = Path(corpus_dir), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    log = (lambda *a: print(f"[{time.time() - t0:6.1f}s]", *a)) if verbose else (lambda *a: None)

    list_dir = next((p for p in corpus_dir.rglob("02_Classification_Lists") if p.is_dir()), corpus_dir)
    cat = build_catalogue(list_dir); cat.to_csv(out / "device_catalogue.csv", index=False)
    log(f"catalogue: {len(cat)} entries from {cat.source_file.nunique()} lists")

    reg = build_registry(corpus_dir); reg.to_csv(out / "doc_registry.csv", index=False)
    log(f"registry: {len(reg)} documents ({reg.path.notna().sum()} found)")

    chunks = build_corpus(reg, ocr=ocr); chunks.to_json(out / "chunks.jsonl", orient="records", lines=True)
    log(f"corpus: {len(chunks)} chunks ({(chunks.extraction == 'ocr').sum()} via OCR)")

    am = amendments_after_consolidation(reg, parse_amendments(reg, chunks)); am.to_csv(out / "amendments.csv", index=False)
    cc = catalogue_conflicts(cat, reg); cc.to_csv(out / "catalogue_conflicts.csv", index=False)
    sd = schedule_version_diff(chunks); sd.to_csv(out / "first_schedule_version_diff.csv", index=False)
    cov = coverage_report(cat, list_dir); cov.to_csv(out / "catalogue_coverage.csv", index=False)
    log(f"conflicts: {len(cc)} device names with >1 class; schedule clauses compared: {len(sd)}")

    summary = dict(catalogue_entries=len(cat), class_counts=cat.risk_class.value_counts().to_dict(),
                   documents=len(reg), chunks=len(chunks), amendments=len(am),
                   catalogue_conflicts=len(cc), schedule_clauses=len(sd),
                   schedule_changed=int((sd.status != "unchanged").sum()),
                   coverage_problems=cov[cov.status != "ok"].to_dict("records") if len(cov) else [])
    (out / "build_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    return dict(catalogue=cat, registry=reg, chunks=chunks, amendments=am, conflicts=cc,
                schedule_diff=sd, coverage=cov, summary=summary)


def load_all(data_dir: str | Path) -> dict:
    d = Path(data_dir)
    keep = dict(keep_default_na=False, na_values=[""])   # risk class "NA" must stay a string
    return dict(catalogue=pd.read_csv(d / "device_catalogue.csv", **keep), registry=pd.read_csv(d / "doc_registry.csv"),
                chunks=pd.read_json(d / "chunks.jsonl", lines=True), amendments=pd.read_csv(d / "amendments.csv"),
                conflicts=pd.read_csv(d / "catalogue_conflicts.csv", **keep),
                schedule_diff=pd.read_csv(d / "first_schedule_version_diff.csv"),
                coverage=pd.read_csv(d / "catalogue_coverage.csv"))
