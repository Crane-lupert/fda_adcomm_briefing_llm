"""FDA briefing PDF discovery + text extraction.

Day 1 stub: anchor regex + role classifier helpers.
Day 2 added: find_briefing_pdfs(meeting_url) live discovery.
Day 3 will add: download_pdf, extract_text (pdfminer.six), OCR fallback.
"""

from __future__ import annotations

import hashlib
import re
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from . import manifest as M

_COORD_SHARED = Path("<internal>/portfolio-coordination/shared-utils")
if str(_COORD_SHARED) not in sys.path:
    sys.path.insert(0, str(_COORD_SHARED))

from shared_utils.atomic_io import atomic_write_bytes  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
PDF_DIR = REPO_ROOT / "data" / "briefing_pdf"
PARSED_CACHE = REPO_ROOT / "data" / "cache" / "parsed"

FDA_BASE = "https://www.fda.gov"
import os
USER_AGENT = os.environ.get(
    "FDA_USER_AGENT",
    "fda-adcomm-briefing-llm research / contact: research@example.com",
)
DEFAULT_RATE_SLEEP_SEC = 0.7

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


def _http_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        timeout=30.0,
        follow_redirects=True,
    )


def _link_context(a) -> str:
    """Return descriptive text near a media link.

    FDA pages put the link description in either the anchor itself, the
    surrounding `<li>` / `<p>`, or a preceding label (e.g. bold span).
    We collect a window of nearby text to feed `classify_role`.
    """
    text = a.get_text(" ", strip=True) or ""
    parent = a.parent
    parent_text = parent.get_text(" ", strip=True) if parent else ""
    prev = a.find_previous(string=True)
    prev_text = str(prev).strip() if prev else ""
    return " | ".join(filter(None, [text, parent_text[:300], prev_text[:120]]))


def classify_role(filename: str, link_text: str) -> str:
    s = f"{filename} {link_text}".lower()
    if "sponsor" in s or "applicant" in s or "company" in s:
        return "sponsor"
    if "fda briefing" in s or "fda staff" in s or "agency briefing" in s:
        return "fda_prepared"
    if "briefing" in s:
        return "joint"
    return "unknown"


def _is_briefing_pdf_url(canonical: str) -> bool:
    """Match modern (/media/<id>/download) and legacy (/downloads/.../UCM<id>.pdf) FDA briefing PDFs."""
    cl = canonical.lower()
    if "/media/" in cl and "/download" in cl:
        return True
    if "/downloads/advisorycommittees/committeesmeetingmaterials/" in cl and cl.endswith(".pdf"):
        return True
    return False


def _extract_briefing_links(html: str, base_for_relative: str) -> list[tuple[str, str]]:
    """Return (pdf_url, link_context) for each briefing PDF link in `html`.

    Supports modern (`/media/<id>/download`) and legacy
    (`/downloads/AdvisoryCommittees/.../UCM<id>.pdf`) FDA URL conventions,
    in both live and Wayback-cached pages.
    """
    soup = BeautifulSoup(html, "lxml")
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        canonical = href
        m = re.match(r"https?://web\.archive\.org/web/\d+[a-z_]*/(.+)", href)
        if m:
            canonical = m.group(1)
        # Also handle path-only Wayback rewrites within a cached page.
        m2 = re.match(r"/web/\d+[a-z_]*/(.+)", href)
        if m2:
            inner = m2.group(1)
            canonical = inner if inner.startswith("http") else "https://" + inner.lstrip("/")
        if not _is_briefing_pdf_url(canonical):
            continue
        canonical_full = urljoin(FDA_BASE, canonical).split("?")[0].split("#")[0]
        if canonical_full in seen:
            continue
        seen.add(canonical_full)
        ctx = _link_context(a)
        if "briefing" not in ctx.lower():
            continue
        if href.startswith("http"):
            download_url = href.split("?")[0].split("#")[0]
        else:
            download_url = urljoin(base_for_relative, href).split("?")[0].split("#")[0]
        out.append((download_url, ctx))
    return out


def _fetch_briefings_from(client: httpx.Client, url: str, meeting_id: str) -> list[BriefingDoc]:
    try:
        resp = client.get(url)
    except httpx.RequestError:
        return []
    if resp.status_code != 200:
        return []
    out: list[BriefingDoc] = []
    for download_url, ctx in _extract_briefing_links(resp.text, url):
        out.append(BriefingDoc(
            meeting_id=meeting_id,
            role=classify_role(download_url, ctx),
            pdf_url=download_url,
            status="discovered",
        ))
    return out


def _wayback_lookup(client: httpx.Client, url: str, year_hint: str = "") -> str | None:
    """Resolve `url` to its closest Wayback Machine snapshot URL.

    Returns None if no snapshot exists. The Wayback availability API uses
    `timestamp` as a YYYY[MM[DD...]] string indicating preferred date.
    """
    api = "https://archive.org/wayback/available"
    params = {"url": url}
    if year_hint:
        params["timestamp"] = year_hint
    try:
        resp = client.get(api, params=params, timeout=15.0)
    except httpx.RequestError:
        return None
    if resp.status_code != 200:
        return None
    try:
        data = resp.json()
    except ValueError:
        return None
    snap = data.get("archived_snapshots", {}).get("closest", {})
    if not snap.get("available"):
        return None
    return snap.get("url")


def _wayback_prefix_from(parent_wayback_url: str) -> str:
    """Extract '/web/<ts>/' prefix from a Wayback URL for re-prefixing."""
    m = re.match(r"(https?://web\.archive\.org/web/\d+[a-z_]*)/", parent_wayback_url)
    return m.group(1) if m else "https://web.archive.org/web/2015"


def find_briefing_pdfs(
    client: httpx.Client,
    meeting_url: str,
    meeting_id: str,
    *,
    fallback_url: str | None = None,
    year_hint: str = "",
    use_wayback_fallback: bool = True,
) -> list[BriefingDoc]:
    """Scan a meeting announcement page for `/media/<id>/download` links.

    Four-step fallback chain:
      1. Try live `meeting_url`.
      2. If empty AND `fallback_url` is a Wayback URL, construct
         `<wayback-prefix>/<meeting_url>` and try that (covers legacy
         meetings where canonical FDA URL is decommissioned but the
         Wayback parent's timestamp is known good).
      3. If empty, try `fallback_url` directly.
      4. If still empty AND `use_wayback_fallback`, query Wayback
         availability API for a snapshot of `meeting_url`.
    """
    docs = _fetch_briefings_from(client, meeting_url, meeting_id)
    if docs:
        return docs
    if fallback_url and "web.archive.org" in fallback_url and meeting_url.startswith("http"):
        prefix = _wayback_prefix_from(fallback_url)
        wb_meeting_url = f"{prefix}/{meeting_url}"
        docs = _fetch_briefings_from(client, wb_meeting_url, meeting_id)
        if docs:
            return docs
    if fallback_url:
        docs = _fetch_briefings_from(client, fallback_url, meeting_id)
        if docs:
            return docs
    if use_wayback_fallback:
        snap = _wayback_lookup(client, meeting_url, year_hint=year_hint)
        if snap:
            docs = _fetch_briefings_from(client, snap, meeting_id)
            if docs:
                return docs
    return []


def download_pdf(
    client: httpx.Client,
    doc: BriefingDoc,
    *,
    overwrite: bool = False,
) -> BriefingDoc:
    """Download `doc.pdf_url` to data/briefing_pdf/<meeting_id>/<hash>.pdf.

    Idempotent: skips download if local file exists and overwrite=False.
    """
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    meeting_dir = PDF_DIR / doc.meeting_id
    meeting_dir.mkdir(parents=True, exist_ok=True)
    url_hash = hashlib.sha1(doc.pdf_url.encode("utf-8")).hexdigest()[:12]
    local = meeting_dir / f"{doc.role}_{url_hash}.pdf"
    if local.exists() and not overwrite:
        doc.local_path = str(local)
        doc.status = "cached"
        return doc
    try:
        resp = client.get(doc.pdf_url)
    except httpx.RequestError as e:
        doc.status = f"error:{type(e).__name__}"
        return doc
    if resp.status_code != 200:
        doc.status = f"http:{resp.status_code}"
        return doc
    if not resp.content[:4].startswith(b"%PDF") and "pdf" not in resp.headers.get("content-type", "").lower():
        doc.status = "non_pdf_response"
        return doc
    atomic_write_bytes(local, resp.content)
    doc.local_path = str(local)
    doc.status = "downloaded"
    return doc


def discover_briefings_for_meetings(meeting_records: list[dict], limit: int | None = None, sleep_sec: float = DEFAULT_RATE_SLEEP_SEC) -> list[BriefingDoc]:
    """Run find_briefing_pdfs across calendar manifest entries.

    Uses `discovered_at_url` as fallback when the canonical `page_url` is
    a stale Wayback-derived FDA URL that 404s on live FDA today.

    Logs each discovered briefing to manifest_briefing_fetch.jsonl with
    status='discovered'.
    """
    out: list[BriefingDoc] = []
    M.ensure_data_dir()
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    with _http_client() as c:
        for i, r in enumerate(meeting_records):
            if limit is not None and i >= limit:
                break
            mid = r.get("meeting_id") or f"undated-{i}"
            url = r.get("page_url")
            if not url:
                continue
            fallback = r.get("discovered_at_url") if r.get("source") == "wayback" else None
            docs = find_briefing_pdfs(c, url, mid, fallback_url=fallback)
            for d in docs:
                M.append_jsonl("briefing_fetch", asdict(d))
            out.extend(docs)
            time.sleep(sleep_sec)
    return out


def text_hash_path(meeting_id: str, role: str) -> Path:
    PARSED_CACHE.mkdir(parents=True, exist_ok=True)
    return PARSED_CACHE / f"{meeting_id}__{role}.txt"


def extract_text(local_pdf_path: str | Path, *, max_chars: int = 2_000_000) -> str:
    """Extract text from a PDF via pdfminer.six. Returns up to `max_chars`.

    Imports pdfminer lazily because it pulls in cryptography (~5s import time)
    and we only need it on the parse pass — the discovery / download pass
    runs daemon-free without it.
    """
    from pdfminer.high_level import extract_text as _pdfminer_extract
    text = _pdfminer_extract(str(local_pdf_path))
    return text[:max_chars] if text else ""


def text_cache_path(meeting_id: str, role: str, url_hash: str) -> Path:
    PARSED_CACHE.mkdir(parents=True, exist_ok=True)
    return PARSED_CACHE / f"{meeting_id}__{role}__{url_hash}.txt"


def extract_and_cache(record: dict) -> dict:
    """Extract a downloaded briefing's text and write to PARSED_CACHE.

    Idempotent: returns existing cache content if present and non-empty.
    Updates `record` in place with text_chars + parsed_path + status.
    """
    local = record.get("local_path")
    if not local or not Path(local).exists():
        record["status"] = "no_pdf"
        return record
    url_hash = hashlib.sha1(record["pdf_url"].encode("utf-8")).hexdigest()[:12]
    cache = text_cache_path(record["meeting_id"], record["role"], url_hash)
    if cache.exists() and cache.stat().st_size > 0:
        record["parsed_path"] = str(cache)
        record["text_chars"] = cache.stat().st_size
        record["status"] = "parsed_cached"
        return record
    try:
        text = extract_text(local)
    except Exception as e:
        record["status"] = f"parse_error:{type(e).__name__}"
        return record
    if not text:
        record["status"] = "empty_text"
        return record
    cache.write_text(text, encoding="utf-8")
    record["parsed_path"] = str(cache)
    record["text_chars"] = len(text)
    record["status"] = "parsed"
    return record


def detect_scanned_pdf(local_pdf_path: str | Path) -> bool:
    """Return True if a PDF is likely scanned (image-only, OCR needed).

    Heuristic: page count > 5 but extracted text < 500 chars/page average.
    Used to flag candidates for LLM-OCR fallback before they enter the
    n=20 oracle sample (which would be polluted by un-extractable content).
    """
    try:
        from pdfminer.pdfparser import PDFParser
        from pdfminer.pdfdocument import PDFDocument
        from pdfminer.high_level import extract_text as _extract
    except Exception:
        return False
    try:
        with open(local_pdf_path, "rb") as f:
            parser = PDFParser(f)
            doc = PDFDocument(parser)
            page_count = sum(1 for _ in doc.catalog.get("Pages", {}).resolve().get("Kids", [])) if doc.catalog else 0
    except Exception:
        page_count = 0
    text = _extract(str(local_pdf_path)) or ""
    if page_count >= 5 and len(text) < page_count * 500:
        return True
    if page_count == 0 and len(text) < 2000:
        return True
    return False


def reclassify_role_from_text(record: dict) -> str:
    """Re-derive role by inspecting the first 3000 chars of parsed text.

    FDA-prepared briefings invariably open with 'FDA Briefing Document',
    'Memorandum', or have an FDA letterhead phrase. Sponsor briefings open
    with the company name + 'Briefing Document' / 'Briefing Package'.
    """
    parsed = record.get("parsed_path")
    if not parsed or not Path(parsed).exists():
        return record.get("role", "unknown")
    head = Path(parsed).read_text(encoding="utf-8", errors="ignore")[:3000].lower()
    if "fda briefing document" in head or "memorandum" in head[:500] or "fda staff" in head[:1500]:
        return "fda_prepared"
    if "sponsor briefing" in head or "applicant briefing" in head:
        return "sponsor"
    if "briefing document" in head and any(w in head[:500] for w in ("inc.", "corporation", "pharmaceuticals", "ltd.", "biosciences", "therapeutics")):
        return "sponsor"
    return record.get("role", "joint")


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
