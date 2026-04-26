"""FDA briefing PDF discovery + text extraction (skeleton).

Day 1: skeleton only. Day 2-3 fills in:
  - find_briefing_pdfs(meeting): scan AdComm meeting page HTML for PDF links
    matching FDA-prepared / sponsor briefing patterns.
  - download_pdf(url): HTTP GET → data/briefing_pdf/<meeting_id>/<basename>.pdf
  - extract_text(pdf_path): pdfminer.six → cached text; LLM OCR fallback for
    scanned PDFs (Day 4+).
  - section_anchors(text): identify Background / Safety / Efficacy /
    Data Quality / Precedent sections to feed 4-axis concern density LLM.

Day 1 stub keeps signatures so resume.py can detect manifest absence and
report the right next-action.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import manifest as M

REPO_ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = REPO_ROOT / "data" / "briefing_pdf"
PARSED_CACHE = REPO_ROOT / "data" / "cache" / "parsed"

BRIEFING_LINK_PATTERNS = [
    re.compile(r"briefing\s*(document|materials|package)?", re.I),
    re.compile(r"FDA\s*briefing", re.I),
    re.compile(r"sponsor\s*briefing", re.I),
    re.compile(r"applicant\s*briefing", re.I),
]

SECTION_ANCHORS_4AXIS = {
    "concern_density": [r"concern", r"deficienc", r"risk", r"limitation", r"uncertain"],
    "safety": [r"safety", r"adverse event", r"AE", r"SAE", r"toxicit", r"mortalit"],
    "efficacy": [r"efficacy", r"primary endpoint", r"secondary endpoint", r"hazard ratio", r"odds ratio", r"response rate"],
    "data_quality": [r"phase\s*[123]\s*design", r"sample size", r"power", r"ITT", r"per-protocol", r"missing", r"censored", r"interim"],
    "precedent": [r"prior approval", r"historical", r"comparable", r"benchmark", r"ANDA", r"NDA \d", r"BLA \d"],
}


@dataclass
class BriefingDoc:
    meeting_id: str
    role: str           # "fda_prepared" | "sponsor" | "joint" | "unknown"
    pdf_url: str
    local_path: str = ""
    parsed_path: str = ""
    text_chars: int = 0
    status: str = "discovered"


def find_briefing_pdfs_stub(meeting_url: str) -> list[BriefingDoc]:
    """Stub — Day 2-3 fills in. Returns empty list for Day 1 sanity."""
    return []


def classify_role(filename: str, link_text: str) -> str:
    s = f"{filename} {link_text}".lower()
    if "sponsor" in s or "applicant" in s:
        return "sponsor"
    if "fda" in s or "staff" in s or "agency" in s:
        return "fda_prepared"
    if "briefing" in s:
        return "joint"
    return "unknown"


def text_hash_path(meeting_id: str, role: str) -> Path:
    PARSED_CACHE.mkdir(parents=True, exist_ok=True)
    return PARSED_CACHE / f"{meeting_id}__{role}.txt"


def parse_pdf_stub(local_pdf_path: str) -> str:
    """Stub for Day 2-3. Will use pdfminer.six high_level.extract_text()."""
    return ""


def section_extract(text: str, axis: str) -> list[str]:
    """Return text spans where any anchor for `axis` matches.

    For Day 1 the regex compile is the contract — full implementation runs
    on parsed briefing text in Day 4 ahead of n=10 dry-run.
    """
    if axis not in SECTION_ANCHORS_4AXIS:
        raise ValueError(f"Unknown axis: {axis}. Known: {list(SECTION_ANCHORS_4AXIS)}")
    out: list[str] = []
    for pat in SECTION_ANCHORS_4AXIS[axis]:
        for m in re.finditer(pat, text, re.IGNORECASE):
            start = max(0, m.start() - 200)
            end = min(len(text), m.end() + 400)
            out.append(text[start:end])
    return out


def sanity_check_anchors() -> dict:
    """n=3 sanity over a synthetic briefing snippet. Day 1 deliverable."""
    sample = (
        "The FDA staff has identified several concerns regarding the safety profile "
        "of the investigational product. In particular, treatment-related adverse events "
        "(AEs) were reported at higher frequency. The Phase 3 design used a fixed sample "
        "size of 240 with 80% power to detect a hazard ratio of 0.65. Compared to prior "
        "approval of a similar therapy, the efficacy benefit appears smaller."
    )
    out = {axis: len(section_extract(sample, axis)) for axis in SECTION_ANCHORS_4AXIS}
    return {"sample_chars": len(sample), "matches_per_axis": out}


def log_dryrun_briefing(rec: BriefingDoc) -> None:
    from dataclasses import asdict
    M.append_jsonl("briefing_fetch", asdict(rec))


if __name__ == "__main__":
    import json as _j
    print(_j.dumps(sanity_check_anchors(), indent=2))
