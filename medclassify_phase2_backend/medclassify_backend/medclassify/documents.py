"""Document registry, text extraction (with OCR fallback), chunking and amendment parsing.

Every chunk carries provenance (document, page, version date, date source) so that
retrieved evidence is traceable and version-aware.
"""
from __future__ import annotations
import json, re, shutil, subprocess, tempfile
from dataclasses import dataclass, asdict
from pathlib import Path
import pandas as pd

# ---------------------------------------------------------------------------
# Registry of the source documents shipped in the CDSCO corpus.
# date_source tells the reviewer how trustworthy the version date is:
#   "gazette_text"  - read from the notification itself
#   "filename"      - taken from the file name
#   "pdf_metadata"  - PDF modification date (weak; verify against the CDSCO site)
#   None            - unknown
# ---------------------------------------------------------------------------
REGISTRY = [
    # file name, title, doc_type, family, ref no., version date, date_source
    ("Medical Devices Rules, 2017.pdf", "Medical Devices Rules, 2017 (original notification)",
     "rules", "MDR-2017", "G.S.R. 78(E)", "2017-01-31", "gazette_text"),
    ("MDR_2017_AsAmended_GSR777E_2022.pdf.pdf", "Medical Devices Rules, 2017 - consolidated, as amended vide G.S.R. 777(E)",
     "rules", "MDR-2017", "G.S.R. 777(E)", "2022-10-14", "gazette_text"),
    ("MDR_GSR 729(E) dt_01.08.2018 _Amendment of Performance evaluation report of in-vitro diagnostic medical devices.pdf",
     "Amendment - performance evaluation report of IVD devices", "amendment", "MDR-2017-amendment", "G.S.R. 729(E)", "2018-08-01", "gazette_text"),
    ("MDR_G.S.R.224(E) dt_18.03.2019_Amendment in Environmental requirements for mfg. of Medical Devices_Annexure- A of the Fifth Schedule of MDR, 2017.pdf",
     "Amendment - environmental requirements, Annexure A of Fifth Schedule", "amendment", "MDR-2017-amendment", "G.S.R. 224(E)", "2019-03-18", "gazette_text"),
    ("MDR_G.S.R. 318(E) dt_18.04.2019_Amendment in Rule 91 &  Second Schedule for fees of free sale certificate in the MDR, 2017.pdf",
     "Amendment - rule 91 and Second Schedule (free sale certificate fees)", "amendment", "MDR-2017-amendment", "G.S.R. 318(E)", "2019-04-18", "gazette_text"),
    ("MDR_G.S.R.652(E) dt_13.09.2019_Amendment in Form MD-10 to replace the SLA as issuing authority with CLA in MDR, 2017.pdf",
     "Amendment - Form MD-10 issuing authority", "amendment", "MDR-2017-amendment", "G.S.R. 652(E)", "2019-09-13", "gazette_text"),
    ("Gsr102eRegistration of certain medical devices.pdf",
     "Amendment - registration of certain medical devices (Chapter IIIA)", "amendment", "MDR-2017-amendment", "G.S.R. 102(E)", "2020-02-11", "gazette_text"),
    ("MDR_G.S.R. 19(E) dt_18.01.2022_Amendment in rules 19B, 19C,19D &19E of MDR 2017.pdf",
     "Amendment - rules 19B, 19C, 19D and 19E", "amendment", "MDR-2017-amendment", "G.S.R. 19(E)", "2022-01-18", "filename"),
    ("MDR_G.S.R. 174(E) dt_04.03.2022_Amendment of rule 36(3) MDR to include United Kingdom under MDR,2017.pdf",
     "Amendment - rule 36(3), inclusion of United Kingdom", "amendment", "MDR-2017-amendment", "G.S.R. 174(E)", "2022-03-04", "gazette_text"),
    ("G.S.R. 409(E), 2 June 2023.pdf", "Medical Devices (Amendment) Rules, 2023",
     "amendment", "MDR-2017-amendment", "G.S.R. 409(E)", "2023-06-02", "gazette_text"),
    ("Final Classification of MD.pdf", "Final classification of medical devices (category-wise)",
     "classification_list", "classification-list", None, "2020-09-04", "pdf_metadata"),
    ("Risk based classification list of Class A(non-sterile and non-measuring) medical device.pdf",
     "Risk classification list - Class A (non-sterile, non-measuring)", "classification_list", "classification-list", "MED-16014(12)/1/2024", "2025-10-31", "pdf_metadata"),
    ("Interventional Radiology Risk Classification List_27.11.2025.pdf", "Risk classification list - Interventional Radiology",
     "classification_list", "classification-list", "MED-16014(12)/1/2024", "2025-11-27", "filename"),
    ("Radiotherapy Risk Classification List_27.11.2025 (1).pdf", "Risk classification list - Radiotherapy",
     "classification_list", "classification-list", None, "2025-11-27", "filename"),
    ("Risk classification list of medical devices pertaining to Oncology.pdf", "Risk classification list - Oncology",
     "classification_list", "classification-list", None, "2026-01-02", "pdf_metadata"),
    ("Guidance document on Medical Device Software under MDR-2017.pdf", "Guidance document on Medical Device Software under MDR 2017",
     "guidance", "guidance", None, None, None),
    ("Essential_Principles_for_safety_47.pdf", "Essential Principles for safety and performance of medical devices",
     "guidance", "guidance", None, None, None),
    ("2005.10.06_S.O. 1468(E)_Notified Sterile Medical device.pdf", "S.O. 1468(E) - notified sterile devices",
     "notification", "notification", "S.O. 1468(E)", "2005-10-06", "gazette_text"),
    ("2016.01.25_S.O. 237(E)_Notification for Ablation device.pdf", "S.O. 237(E) - ablation device notified as drug",
     "notification", "notification", "S.O. 237(E)", "2016-01-25", "gazette_text"),
]
REG_COLS = ["file_name", "title", "doc_type", "family", "ref_no", "version_date", "date_source"]


def build_registry(corpus_dir: str | Path) -> pd.DataFrame:
    corpus_dir = Path(corpus_dir)
    found = {p.name: p for p in corpus_dir.rglob("*.pdf")}
    reg = pd.DataFrame(REGISTRY, columns=REG_COLS)
    reg["path"] = reg.file_name.map(lambda n: str(found[n]) if n in found else None)
    # Unknown PDFs dropped into the corpus are still indexed, with unknown metadata.
    extra = [n for n in found if n not in set(reg.file_name)]
    if extra:
        reg = pd.concat([reg, pd.DataFrame([dict(file_name=n, title=Path(n).stem, doc_type="unknown",
                                                 family="unknown", ref_no=None, version_date=_date_from_name(n),
                                                 date_source="filename" if _date_from_name(n) else None,
                                                 path=str(found[n])) for n in extra])], ignore_index=True)
    reg.insert(0, "doc_id", [f"DOC-{i:02d}" for i in range(len(reg))])
    # Consolidated text is the current version of the MDR family; the original is superseded.
    reg["is_latest_in_family"] = False
    for fam, d in reg[reg.family == "MDR-2017"].groupby("family"):
        reg.loc[d.version_date.idxmax(), "is_latest_in_family"] = True
    reg.loc[reg.family != "MDR-2017", "is_latest_in_family"] = True
    return reg


def _date_from_name(name):
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", name)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


# ---------------------------------------------------------------------------
# Page text extraction with OCR fallback for scanned pages
# ---------------------------------------------------------------------------
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def _ocr_page(pdf_path: str, page_no: int) -> str:
    if not shutil.which("tesseract") or not shutil.which("pdftoppm"):
        return ""
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "p"
        subprocess.run(["pdftoppm", "-r", "200", "-f", str(page_no), "-l", str(page_no), "-png",
                        pdf_path, str(out)], check=False, capture_output=True)
        pngs = list(Path(td).glob("*.png"))
        if not pngs:
            return ""
        r = subprocess.run(["tesseract", str(pngs[0]), "-", "-l", "eng"], capture_output=True, text=True)
        return r.stdout


def _english_only(text: str) -> str:
    """Gazette notifications are bilingual; keep lines that are mostly Latin script."""
    keep = []
    for line in text.splitlines():
        if not line.strip():
            keep.append("")
            continue
        dev = len(_DEVANAGARI.findall(line))
        if dev / max(1, len(line.strip())) < 0.2:
            keep.append(line)
    return "\n".join(keep)


def extract_pages(pdf_path: str, ocr: bool = True, min_chars: int = 40) -> list[dict]:
    import pdfplumber
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            txt = page.extract_text() or ""
            method = "text"
            if len(txt.strip()) < min_chars and ocr:
                o = _ocr_page(pdf_path, i)
                if len(o.strip()) > len(txt.strip()):
                    txt, method = o, "ocr"
            txt = _english_only(txt)
            txt = re.sub(r"Central Drugs Standard Control Organization, Ministry of Health and Family Welfare, Govt\. of India Page \d+ of \d+", "", txt)
            pages.append(dict(page=i, text=txt, method=method))
    return pages


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------
def chunk_pages(pages: list[dict], max_chars: int = 1200, overlap: int = 200) -> list[dict]:
    """Paragraph-aware chunks that never cross a page boundary (keeps citations exact)."""
    chunks = []
    for p in pages:
        text = re.sub(r"[ \t]+", " ", p["text"]).strip()
        if len(text) < 30:
            continue
        paras = [x.strip() for x in re.split(r"\n\s*\n|\n(?=\s*\(?[ivxlc]+\)|\s*\([a-z]\)|\s*\d+\.\s)", text) if x and x.strip()]
        buf = ""
        for para in paras:
            if len(buf) + len(para) + 1 <= max_chars:
                buf = (buf + "\n" + para).strip()
            else:
                if buf:
                    chunks.append(dict(page=p["page"], text=buf, method=p["method"]))
                tail = buf[-overlap:] if buf else ""
                buf = (tail + "\n" + para).strip()
                while len(buf) > max_chars:
                    chunks.append(dict(page=p["page"], text=buf[:max_chars], method=p["method"]))
                    buf = buf[max_chars - overlap:]
        if buf:
            chunks.append(dict(page=p["page"], text=buf, method=p["method"]))
    return chunks


def build_corpus(registry: pd.DataFrame, ocr: bool = True, skip_types=("classification_list",)) -> pd.DataFrame:
    """Chunk every registered document. Classification lists are indexed separately as the
    structured catalogue, so by default they are skipped here."""
    rows = []
    for _, d in registry.iterrows():
        if not d.path or d.doc_type in skip_types:
            continue
        pages = extract_pages(d.path, ocr=ocr)
        for j, c in enumerate(chunk_pages(pages)):
            rows.append(dict(chunk_id=f"{d.doc_id}-{j:04d}", doc_id=d.doc_id, title=d.title,
                             doc_type=d.doc_type, family=d.family, ref_no=d.ref_no,
                             version_date=d.version_date, date_source=d.date_source,
                             is_latest_in_family=bool(d.is_latest_in_family),
                             page=c["page"], extraction=c["method"], text=c["text"]))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Amendment parsing: which provisions of the MDR does each notification touch?
# ---------------------------------------------------------------------------
_PROV_RE = re.compile(
    r"In the (?:said rules|Medical Devices Rules,? 2017)(?:\s*\([^)]*\))?,?\s*(?:in\s+(?:the\s+Appendix,\s*in\s+)?)?"
    r"((?:rule\s+\d+[A-Z]*(?:\s*,\s*in\s+sub-rule\s*\(\w+\))?)|(?:the\s+\w+\s+Schedule(?:\s*,\s*in\s+(?:Part\s+[IVX]+|Annexure\s*\S+))?)|(?:Form\s+[A-Z]+-\d+)|(?:Chapter\s+[IVXL]+[A-Z]*))",
    re.I)
_INSERT_CHAPTER = re.compile(r"(CHAPTER\s+[IVXL]+[A-Z]*)\s+shall be inserted", re.I)  # e.g. Chapter IIIA


def parse_amendments(registry: pd.DataFrame, corpus: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, d in registry[registry.doc_type == "amendment"].iterrows():
        text = "\n".join(corpus[corpus.doc_id == d.doc_id].sort_values("chunk_id").text)
        flat = re.sub(r"\s+", " ", text)
        provs = []
        for m in _PROV_RE.finditer(flat):
            p = re.sub(r"\s+", " ", m.group(1)).strip().rstrip(",")
            p = re.sub(r"(?i)^the\s+", "", p)
            provs.append(p)
        for m in _INSERT_CHAPTER.finditer(flat):
            provs.append("Chapter " + m.group(1).split()[-1].upper() + " (inserted)")
        provs = list(dict.fromkeys(provs))
        touches_classification = any(re.search(r"(?i)\brule\s+4\b|First Schedule", p) for p in provs) or \
            bool(re.search(r"(?i)First Schedule|classification of medical devices", flat))
        rows.append(dict(doc_id=d.doc_id, ref_no=d.ref_no, version_date=d.version_date, title=d.title,
                         provisions_amended="; ".join(provs) if provs else "(not parsed - review manually)",
                         mentions_classification=touches_classification))
    return pd.DataFrame(rows).sort_values("version_date").reset_index(drop=True)


def amendments_after_consolidation(registry: pd.DataFrame, amendments: pd.DataFrame) -> pd.DataFrame:
    cons = registry[(registry.family == "MDR-2017") & registry.is_latest_in_family].version_date.max()
    a = amendments.copy()
    a["after_consolidated_text"] = a.version_date > cons
    return a
