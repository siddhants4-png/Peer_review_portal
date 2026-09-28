"""Automated manuscript format compliance checking.

Verifies an uploaded PDF against a venues.FormatTemplate (IEEE conference,
ACM, AAAI, NeurIPS, ICLR, ...): page size, page count, embedded/Type 3 fonts,
dominant font family/size, column layout, and (best-effort) reference style.

Kept independent of Django's request cycle so it's unit-testable on its own.
"""

import io
import re
from collections import Counter
from dataclasses import dataclass, field

import pdfplumber
from pypdf import PdfReader
from pypdf.generic import IndirectObject

LETTER_PT = (612, 792)
A4_PT = (595, 842)
PAGE_SIZE_TOLERANCE_PT = 8

REFERENCES_HEADING_RE = re.compile(r"^\s*(references|bibliography)\s*$", re.IGNORECASE)
BRACKET_CITATION_RE = re.compile(r"^\s*\[\d+\]")
SUBSET_PREFIX_RE = re.compile(r"^[A-Z]{6}\+")


@dataclass
class FormatCheckResult:
    passed: bool
    page_count: int | None
    issues: list[str] = field(default_factory=list)
    detail: dict = field(default_factory=dict)


def _page_size_label(width, height):
    if abs(width - LETTER_PT[0]) <= PAGE_SIZE_TOLERANCE_PT and abs(height - LETTER_PT[1]) <= PAGE_SIZE_TOLERANCE_PT:
        return "letter"
    if abs(width - A4_PT[0]) <= PAGE_SIZE_TOLERANCE_PT and abs(height - A4_PT[1]) <= PAGE_SIZE_TOLERANCE_PT:
        return "a4"
    return None


def _iter_fonts(reader):
    """Yield (font_name, subtype, embedded) for every font referenced across the document."""
    seen_refs = set()
    for page in reader.pages:
        resources = page.get("/Resources")
        if not resources:
            continue
        fonts = resources.get("/Font")
        if not fonts:
            continue
        fonts = fonts.get_object()
        for font_ref in fonts.values():
            key = font_ref.indirect_reference.idnum if isinstance(font_ref, IndirectObject) else id(font_ref)
            if key in seen_refs:
                continue
            seen_refs.add(key)
            font = font_ref.get_object()
            base_font = str(font.get("/BaseFont", "")).lstrip("/")
            subtype = str(font.get("/Subtype", "")).lstrip("/")
            descriptor = font.get("/FontDescriptor")
            embedded = False
            if descriptor is not None:
                descriptor = descriptor.get_object()
                embedded = any(k in descriptor for k in ("/FontFile", "/FontFile2", "/FontFile3"))
            elif subtype == "Type0":
                # Composite fonts carry the descriptor on their descendant font.
                descendants = font.get("/DescendantFonts")
                if descendants:
                    try:
                        desc_font = descendants.get_object()[0].get_object()
                        descriptor = desc_font.get("/FontDescriptor")
                        if descriptor is not None:
                            descriptor = descriptor.get_object()
                            embedded = any(k in descriptor for k in ("/FontFile", "/FontFile2", "/FontFile3"))
                    except (IndexError, KeyError):
                        pass
            yield base_font, subtype, embedded


def _clean_font_name(name):
    return SUBSET_PREFIX_RE.sub("", name or "").lower()


def _matches_keywords(font_name, keywords):
    cleaned = _clean_font_name(font_name)
    return any(kw.strip().lower() in cleaned for kw in keywords if kw.strip())


def _find_references_page_index(pages_text):
    for i, text in enumerate(pages_text):
        for line in text.splitlines():
            if REFERENCES_HEADING_RE.match(line.strip()):
                return i
    return None


def _guess_columns(page, page_width):
    """Cluster word start-x positions on a page into 1 or 2 columns."""
    try:
        words = page.extract_words()
    except Exception:
        return None
    if len(words) < 20:
        return None
    xs = [w["x0"] for w in words]
    midpoint = page_width / 2
    left = sum(1 for x in xs if x < midpoint - 20)
    right = sum(1 for x in xs if x > midpoint + 20)
    if left > 10 and right > 10:
        return 2
    return 1


def check_manuscript(fileobj, template, page_limit=None) -> FormatCheckResult:
    """`page_limit`, if given, overrides template.page_limit - a venue's own
    call for papers may set a different limit than the template's typical
    default."""
    issues = []
    detail = {}
    page_count = None

    fileobj.seek(0)
    raw = fileobj.read()

    # --- pypdf pass: page count, page size, font embedding/Type3 ---
    try:
        reader = PdfReader(io.BytesIO(raw))
        page_count = len(reader.pages)
        detail["page_count"] = page_count

        first_page = reader.pages[0]
        box = first_page.mediabox
        width, height = float(box.width), float(box.height)
        detected_size = _page_size_label(width, height)
        detail["page_size_pt"] = [round(width, 1), round(height, 1)]
        if template.page_size and detected_size != template.page_size:
            issues.append(
                f"Page size: detected {width:.0f}x{height:.0f}pt, which doesn't match the required "
                f"{template.get_page_size_display()}."
            )

        font_names = set()
        for base_font, subtype, embedded in _iter_fonts(reader):
            font_names.add(base_font)
            if subtype == "Type3":
                issues.append(
                    f"Fonts: '{base_font}' is a Type 3 (bitmap) font. IEEE/ACM require embedded "
                    "Type 1/TrueType/OpenType fonts, not Type 3."
                )
            elif subtype and subtype != "Type0" and not embedded:
                issues.append(f"Fonts: '{base_font}' is not embedded in the PDF.")
        detail["fonts_found"] = sorted(font_names)

        if template.font_keywords:
            keywords = template.font_keywords.split(",")
            matching = [f for f in font_names if _matches_keywords(f, keywords)]
            if font_names and not matching:
                issues.append(
                    f"Font family: detected {', '.join(sorted(font_names)) or 'no embedded text fonts'}, "
                    f"which doesn't match the required font ({template.get_font_display_label()})."
                )
    except Exception as exc:  # noqa: BLE001 - degrade gracefully on unreadable/encrypted PDFs
        issues.append(f"Could not fully parse the PDF to verify page size/fonts ({exc.__class__.__name__}).")

    # --- pdfplumber pass: dominant font size, columns, references section ---
    try:
        fileobj.seek(0)
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            pages_text = [p.extract_text() or "" for p in pdf.pages]
            ref_index = _find_references_page_index(pages_text)
            detail["references_page_index"] = ref_index

            size_counter: Counter = Counter()
            for p in pdf.pages:
                for ch in p.chars:
                    size_counter[round(ch["size"] * 2) / 2] += 1
            if size_counter:
                dominant_size = size_counter.most_common(1)[0][0]
                detail["dominant_font_size_pt"] = dominant_size
                if template.min_font_size_pt and dominant_size < float(template.min_font_size_pt) - 0.5:
                    issues.append(
                        f"Font size: dominant body text size is {dominant_size}pt, below the required "
                        f"minimum of {template.min_font_size_pt}pt."
                    )

            if template.columns:
                inner_pages = pdf.pages[1:] if len(pdf.pages) > 1 else pdf.pages
                column_votes = [
                    c for c in (_guess_columns(p, float(p.width)) for p in inner_pages) if c is not None
                ]
                if column_votes:
                    detected_columns = Counter(column_votes).most_common(1)[0][0]
                    detail["detected_columns"] = detected_columns
                    if detected_columns != template.columns:
                        issues.append(
                            f"Layout: detected approximately {detected_columns}-column text, but this "
                            f"venue requires a {template.columns}-column layout."
                        )

            if template.exclude_references_from_page_limit and ref_index is not None:
                effective_pages = ref_index + 1
            else:
                effective_pages = page_count
            detail["effective_page_count"] = effective_pages
            effective_limit = page_limit if page_limit is not None else template.page_limit
            detail["page_limit_used"] = effective_limit
            if effective_limit and effective_pages and effective_pages > effective_limit:
                scope = " (excluding references)" if template.exclude_references_from_page_limit else ""
                issues.append(
                    f"Page limit: manuscript is {effective_pages} pages{scope}, exceeding this venue's "
                    f"{effective_limit}-page limit."
                )

            if template.enforce_reference_style and ref_index is not None:
                ref_text = "\n".join(pages_text[ref_index:])
                candidate_lines = [ln for ln in ref_text.splitlines() if ln.strip()][1:]
                if candidate_lines:
                    numbered = sum(1 for ln in candidate_lines if BRACKET_CITATION_RE.match(ln))
                    ratio = numbered / len(candidate_lines)
                    detail["reference_bracket_ratio"] = round(ratio, 2)
                    if ratio < 0.3:
                        issues.append(
                            f"References: expected numbered-bracket citations (e.g. '[1] ...') as required by "
                            f"{template.name}, but the references section doesn't appear to use that format. "
                            "(Automated text check - if this looks wrong, ask the chair to review.)"
                        )
    except Exception as exc:  # noqa: BLE001
        issues.append(f"Could not fully parse the PDF to verify font size/columns/references ({exc.__class__.__name__}).")

    return FormatCheckResult(passed=not issues, page_count=page_count, issues=issues, detail=detail)
