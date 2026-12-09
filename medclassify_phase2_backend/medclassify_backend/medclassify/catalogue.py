"""Parse CDSCO risk-classification list PDFs into a structured device catalogue.

Each row: device_name, intended_use, risk_class, category, source_file,
source_page, serial_no, list_title, list_date (version marker).
"""
from __future__ import annotations
import re, os
from pathlib import Path
import pandas as pd

CLASS_RE = re.compile(r"^\s*(?:class\s*)?([ABCD]|NA|N/A|Not\s+classified)\s*$", re.I)
SERIAL_RE = re.compile(r"^\s*(\d{1,4})\s*\.?\s*$")
CATEGORY_RE = re.compile(r"CATEGORY\s*[:\-]\s*([A-Z&,()/ \-]+)", re.I)

# Known list metadata. list_date is the publication/notice date used as the version key.
# If a file is not listed here, the date is inferred from the filename (dd.mm.yyyy) or left blank.
LIST_META = {
    "Final Classification of MD.pdf": {
        "list_title": "Final Classification of Medical Devices (category-wise, Annexure II)",
        "list_date": None, "default_class": None, "detect_category": True},
    "Interventional Radiology Risk Classification List_27.11.2025.pdf": {
        "list_title": "Risk Classification List - Interventional Radiology",
        "list_date": "2025-11-27", "default_class": None, "category": "Interventional and Radiology"},
    "Radiotherapy Risk Classification List_27.11.2025 (1).pdf": {
        "list_title": "Risk Classification List - Radiotherapy",
        "list_date": "2025-11-27", "default_class": None, "category": "Radiotherapy"},
    "Risk based classification list of Class A(non-sterile and non-measuring) medical device.pdf": {
        "list_title": "Risk classification list of Class A (non-sterile, non-measuring) devices",
        "list_date": None, "default_class": "A", "category": "Not categorised (Class A list)"},
    "Risk classification list of medical devices pertaining to Oncology.pdf": {
        "list_title": "Risk Classification List - Oncology",
        "list_date": None, "default_class": None, "category": "Oncology"},
}

def _clean(s):
    if s is None:
        return ""
    s = s.replace("\n", " ")
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"(\w)- (\w)", r"\1-\2", s)   # "x- ray" -> "x-ray"
    return s.strip()

def _date_from_name(name):
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", name)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None

KNOWN_CATEGORIES = ["Anesthesiology","Pain Management","Cardiovascular","Dental","Ear, Nose, Throat",
    "Gastroenterological","Urological","General Hospital","Operation Theater","Respiratory",
    "Neurological","Personnel use","Obstetrical and Gynecological","Ophthalmic","Rehabilitation",
    "Physical support","Interventional and Radiology","Rheumatology","Dermatology","Pediatric",
    "Oncology","Radiotherapy","Nephrology","Software"]

def _detect_category(page_text, current):
    m = CATEGORY_RE.search(page_text or "")
    if m:
        return m.group(1).strip().title()
    head = (page_text or "")[:200].upper()
    for c in KNOWN_CATEGORIES:
        key = c.upper().split(" ")[0]
        if head.lstrip().startswith(key) or head.lstrip().startswith("CATEGORY: " + key):
            return c
    return current

def _region_cells(page, top, bottom, xcuts):
    """Words in a vertical band, bucketed into columns by x boundaries -> list of cell strings."""
    if bottom - top < 4:
        return None
    crop = page.crop((0, top, page.width, bottom))
    words = crop.extract_words(keep_blank_chars=False, use_text_flow=False)
    if not words:
        return None
    cols = [[] for _ in range(len(xcuts) - 1)]
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        xc = (w["x0"] + w["x1"]) / 2
        for i in range(len(xcuts) - 1):
            if xcuts[i] - 2 <= xc < xcuts[i + 1] + 2:
                cols[i].append(w["text"]); break
    return [_clean(" ".join(c)) for c in cols]

def _row_to_record(cells, default_class):
    cells_ne = [c for c in cells if c]
    if len(cells_ne) < 2:
        return None
    m = SERIAL_RE.match(cells_ne[0])
    if not m:
        return None
    rest = cells_ne[1:]
    risk = None
    if rest and CLASS_RE.match(rest[-1]):
        risk = CLASS_RE.match(rest[-1]).group(1).upper(); rest = rest[:-1]
        if risk not in "ABCD":
            risk = "NA"   # listed but not assigned a class in the source
    elif default_class:
        risk = default_class
    if risk is None or not rest:
        return None
    return dict(serial_no=int(m.group(1)), device_name=rest[0],
                intended_use=" ".join(rest[1:]), risk_class=risk)

def parse_list(pdf_path: str | Path) -> pd.DataFrame:
    import pdfplumber
    pdf_path = Path(pdf_path)
    meta = LIST_META.get(pdf_path.name, {})
    list_date = meta.get("list_date") or _date_from_name(pdf_path.name)
    default_class = meta.get("default_class")
    category = meta.get("category")
    rows = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        xcuts = None
        for pno, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            if meta.get("detect_category"):
                category = _detect_category(text, category)
            tables = page.find_tables()
            page_rows = []
            for ti, tb in enumerate(tables):
                data = tb.extract()
                try:
                    cand = sorted({round(c[0]) for c in tb.cells} | {round(tb.bbox[2])})
                    if len(cand) >= 3:
                        xcuts = cand
                except Exception:
                    pass
                # continuation text above the first table -> belongs to previous row
                if ti == 0 and xcuts and rows:
                    head = _region_cells(page, 0, tb.bbox[1], xcuts)
                    head_rec = _row_to_record(head, default_class) if head else None
                    if head_rec:
                        page_rows.append(head_rec)
                    elif head and not any(SERIAL_RE.match(c) for c in head if c) and \
                       not re.search(r"S\.?\s*No|Sr\.?\s*No|Device", " ".join(head), re.I):
                        prev = rows[-1]
                        extra = " ".join(c for c in head[2:] if c and not CLASS_RE.match(c))
                        if extra and len(extra) < 600:
                            prev["intended_use"] = (prev["intended_use"] + " " + extra).strip()
                for raw in data:
                    rec = _row_to_record([_clean(c) for c in raw], default_class)
                    if rec:
                        page_rows.append(rec)
                # orphan row below the last table (row without closing border)
                if ti == len(tables) - 1 and xcuts:
                    tail = _region_cells(page, tb.bbox[3], page.height - 30, xcuts)
                    if tail:
                        rec = _row_to_record(tail, default_class)
                        if rec:
                            rec["_tail"] = True
                            page_rows.append(rec)
            for rec in page_rows:
                rec.update(category=category, source_file=pdf_path.name, source_page=pno,
                           list_title=meta.get("list_title", pdf_path.stem), list_date=list_date)
                rows.append(rec)
    df = pd.DataFrame(rows)
    if "_tail" in df:
        df = df.drop(columns="_tail")
    return df

def build_catalogue(list_dir: str | Path) -> pd.DataFrame:
    frames = [parse_list(p) for p in sorted(Path(list_dir).glob("*.pdf"))]
    df = pd.concat([f for f in frames if len(f)], ignore_index=True)
    df = _repair_wrapped_words(df)
    df["category"] = df["category"].replace(CATEGORY_FIX)
    df["device_key"] = df["device_name"].map(normalise_name)
    df.insert(0, "entry_id", [f"CAT-{i:05d}" for i in range(len(df))])
    return df

CATEGORY_FIX = {"Radiotheraphy": "Radiotherapy", "Ent": "Ear, Nose, Throat (ENT)", "Dermatology And": "Dermatology and Plastic Surgery",
                "Urological": "Urology", "Gastroenterological": "Gastroenterology", "Personnel use": "Personal Use",
                "Pediatric": "Pediatrics and Neonatology", "Nephrology": "Nephrology and Renal Care",
                "Operation Theater": "Operation Theatre"}


def normalise_name(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def _repair_wrapped_words(df: pd.DataFrame) -> pd.DataFrame:
    """Narrow PDF columns split words without hyphens ("immobilizatio n").
    Merge adjacent fragments when the joined form is a known word and the
    second fragment is not (vocabulary = all words in the catalogue)."""
    from collections import Counter
    vocab = Counter(w.lower() for t in pd.concat([df.device_name, df.intended_use]).fillna("")
                    for w in re.findall(r"[A-Za-z]+", t))
    def fix(text):
        toks = text.split(" ")
        out = []
        i = 0
        while i < len(toks):
            if i + 1 < len(toks):
                a, b = toks[i], toks[i + 1]
                a_, b_ = re.sub(r"\W", "", a).lower(), re.sub(r"\W", "", b).lower()
                joined = a_ + b_
                if a_.isalpha() and b_.isalpha() and vocab.get(joined, 0) >= 1 and \
                   (vocab.get(b_, 0) <= 1 or vocab.get(a_, 0) <= 1) and len(joined) > 5:
                    out.append(a + b); i += 2; continue
            out.append(toks[i]); i += 1
        return " ".join(out)
    df = df.copy()
    df["device_name"] = df["device_name"].map(fix)
    df["intended_use"] = df["intended_use"].fillna("").map(fix)
    return df
