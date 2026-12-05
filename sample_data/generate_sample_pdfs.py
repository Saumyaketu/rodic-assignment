"""
Generates 25 realistic road-project PDFs (~300+ pages total) and manifest.json
covering every scenario in Assignment 3:
- Contract Conditions & Technical Specifications with numbered clauses (e.g. 4.12.3, 13.3, 20.1)
- Quality Control Manual with vector-grid tables
- 6 Circulars amending named clauses from specific effective dates
- 8 Minutes of Meetings (some 'all', some restricted to PKG-1, PKG-2, PKG-3)
- 2 Scanned image-only PDFs (no text layer -> requires OCR)
- 2 Same-rank disagreeing technical memos (Variant D)
- Additional guidelines & a demo replaceable specification
"""
import json
from pathlib import Path
import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
PDF_DIR = BASE_DIR / "pdfs"
MANIFEST_PATH = BASE_DIR / "manifest.json"


def _add_wrapped_page(
    doc: fitz.Document,
    header: str,
    title: str,
    paragraphs: list[str],
    page_footer_prefix: str = "NH-44 Expansion Project",
):
    page = doc.new_page(width=595, height=842)  # A4
    y = 48
    page.insert_text((48, y), header, fontsize=9, fontname="helv", color=(0.35, 0.35, 0.45))
    y += 22
    page.insert_text((48, y), title, fontsize=14, fontname="hebo", color=(0.08, 0.16, 0.32))
    y += 10
    page.draw_line((48, y), (547, y), color=(0.2, 0.35, 0.6), width=1.0)
    y += 20

    for para in paragraphs:
        rect = fitz.Rect(48, y, 547, 790)
        # Estimate needed height; if overflow, start a new page
        lines_est = max(2, len(para) // 78 + para.count("\n") + 1)
        needed = lines_est * 14 + 10
        if y + needed > 785:
            _draw_footer(page, page_footer_prefix, len(doc))
            page = doc.new_page(width=595, height=842)
            y = 54
            page.insert_text((48, y), f"{title} (contd.)", fontsize=11, fontname="hebo", color=(0.2, 0.25, 0.35))
            y += 22
            rect = fitz.Rect(48, y, 547, 790)
        rc = page.insert_textbox(rect, para, fontsize=10.5, fontname="helv", lineheight=1.35, color=(0.1, 0.1, 0.12))
        # Calculate actual advance conservatively
        actual_lines = max(1, (len(para) // 74) + para.count("\n") + 1)
        y += actual_lines * 14.5 + 10

    _draw_footer(page, page_footer_prefix, len(doc))


def _draw_footer(page: fitz.Page, prefix: str, page_num: int):
    page.draw_line((48, 804), (547, 804), color=(0.75, 0.78, 0.85), width=0.5)
    page.insert_text((48, 818), prefix, fontsize=8.5, fontname="helv", color=(0.45, 0.45, 0.5))
    page.insert_text((505, 818), f"Page {page_num}", fontsize=8.5, fontname="helv", color=(0.45, 0.45, 0.5))


def _draw_table_page(
    doc: fitz.Document,
    header: str,
    title: str,
    intro: str,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[int],
):
    page = doc.new_page(width=595, height=842)
    y = 48
    page.insert_text((48, y), header, fontsize=9, fontname="helv", color=(0.35, 0.35, 0.45))
    y += 22
    page.insert_text((48, y), title, fontsize=14, fontname="hebo", color=(0.08, 0.16, 0.32))
    y += 14
    page.insert_textbox(fitz.Rect(48, y, 547, y + 40), intro, fontsize=10, fontname="helv", color=(0.15, 0.15, 0.2))
    y += 38

    start_x = 48
    row_h = 28

    def draw_row(cells: list[str], top_y: float, is_header: bool = False):
        x = start_x
        for i, cell in enumerate(cells):
            w = col_widths[i]
            rect = fitz.Rect(x, top_y, x + w, top_y + row_h)
            fill = (0.14, 0.25, 0.48) if is_header else (0.97, 0.98, 1.0)
            page.draw_rect(rect, color=(0.3, 0.35, 0.45), fill=fill, width=0.7)
            txt_color = (1, 1, 1) if is_header else (0.1, 0.1, 0.14)
            font = "hebo" if is_header else "helv"
            page.insert_textbox(
                fitz.Rect(x + 4, top_y + 5, x + w - 4, top_y + row_h - 3),
                cell,
                fontsize=8.5 if not is_header else 8.8,
                fontname=font,
                color=txt_color,
            )
            x += w

    draw_row(headers, y, is_header=True)
    y += row_h
    for row in rows:
        draw_row(row, y, is_header=False)
        y += row_h

    _draw_footer(page, "Quality Control Manual - NH-44", len(doc))


def _create_scanned_image_pdf(out_path: Path, header: str, title: str, lines: list[str], stamp_note: str):
    """Creates a PDF containing ONLY rasterized PNG images (zero text layer -> triggers OCR)."""
    width, height = 1240, 1754  # ~150 DPI A4
    img = Image.new("RGB", (width, height), (250, 248, 242))
    draw = ImageDraw.Draw(img)

    try:
        font_lg = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
        font_md = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 24)
        font_sm = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
    except OSError:
        font_lg = ImageFont.load_default()
        font_md = ImageFont.load_default()
        font_sm = ImageFont.load_default()

    # Border & simulated scan header
    draw.rectangle([60, 60, width - 60, height - 60], outline=(80, 80, 95), width=3)
    draw.text((90, 95), header, fill=(90, 90, 110), font=font_sm)
    draw.text((90, 145), title, fill=(20, 40, 85), font=font_lg)
    draw.line([(90, 200), (width - 90, 200)], fill=(40, 70, 130), width=3)

    y = 240
    for line in lines:
        draw.text((90, y), line, fill=(25, 25, 30), font=font_md)
        y += 46

    # Stamp box
    draw.rectangle([90, y + 40, 660, y + 145], outline=(160, 35, 35), width=4)
    draw.text((115, y + 70), stamp_note, fill=(160, 35, 35), font=font_md)
    draw.text((90, height - 110), "SCANNED COPY - NO DIGITAL TEXT LAYER - PAGE 1", fill=(110, 110, 120), font=font_sm)

    img_path = out_path.with_suffix(".tmp.png")
    img.save(img_path, format="PNG")

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(fitz.Rect(0, 0, 595, 842), filename=str(img_path))
    doc.save(out_path)
    doc.close()
    img_path.unlink(missing_ok=True)


def _pad_filler_pages(doc: fitz.Document, prefix: str, start_clause_major: int, count: int):
    for i in range(count):
        cnum = f"{start_clause_major}.{i + 1}.1"
        _add_wrapped_page(
            doc,
            header=f"{prefix} - General Clauses",
            title=f"Section {start_clause_major}.{i + 1}: Standard Execution Provisions",
            paragraphs=[
                f"Clause {cnum}: The Contractor shall maintain complete site logs, daily progress registers, calibration records, and material batch certificates for all works executed under this section. Inspection requests shall be submitted at least 24 hours prior to testing.",
                f"Clause {start_clause_major}.{i + 1}.2: All survey benchmarks, reference pillars, and chainage markers along the corridor shall be preserved throughout the construction period. Any disturbed benchmark shall be re-established at the Contractor's expense and verified by the Authority's Engineer.",
                f"Clause {start_clause_major}.{i + 1}.3: Drainage outlets, cross-slope camber of 2.5%, and shoulder compaction checks shall be documented at 100 m intervals prior to placing subsequent pavement courses.",
            ],
            page_footer_prefix=prefix,
        )


def build_dataset():
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []

    # -------------------------------------------------------------------------
    # 1. Contract Conditions (NH-44) - ~30 pages with specific numbered clauses
    # -------------------------------------------------------------------------
    d1_path = PDF_DIR / "01_Contract_Conditions_NH44.pdf"
    d1 = fitz.open()
    _add_wrapped_page(
        d1,
        "CONTRACT DOCUMENT VOL-I | NH-44 FOUR-LANING PROJECT",
        "General Conditions of Contract - Preliminary & Definitions",
        [
            "Clause 1.1.1: 'Authority's Engineer' means the engineering firm appointed by NHAI to supervise construction, verify measurements, and certify stage payments across Packages PKG-1, PKG-2, and PKG-3.",
            "Clause 1.1.2: 'Defect Liability Period (DLP)' means a period of 60 months (5 years) commencing from the date of issuance of the Taking-Over Certificate for the complete highway stretch.",
            "Clause 2.3.1: Site handover shall occur in phases as per the Right-of-Way (RoW) schedule. Unencumbered access of at least 80% corridor length is required on the Appointed Date.",
        ],
        "Contract Conditions - NH-44",
    )
    _pad_filler_pages(d1, "Contract Conditions - NH-44", 3, 10)
    # Page 12: Clause 13.3 (Variant A exact verbatim lookup target!)
    _add_wrapped_page(
        d1,
        "CONTRACT DOCUMENT VOL-I | VARIATIONS AND ADJUSTMENTS",
        "Section 13: Variations, Daywork and Price Adjustments",
        [
            "Clause 13.1: Variations may be initiated by the Authority's Engineer at any time prior to issuing the Taking-Over Certificate, either by an instruction or by a request for the Contractor to submit a proposal.",
            "Clause 13.3: Value Engineering and Variation Procedure: The Contractor may, at any time, submit to the Engineer a written proposal which (in the Contractor's opinion) will, if adopted, (i) accelerate completion, (ii) reduce the cost to the Employer of executing, maintaining or operating the Works, (iii) improve the efficiency or value to the Employer of the completed Works, or (iv) otherwise be of benefit to the Employer. The proposal shall be prepared at the cost of the Contractor and shall include a detailed technical justification, revised drawings, and a lump-sum or schedule-of-rates cost impact statement. If a proposal approved by the Engineer results in a reduction in the Contract Value, the Contractor shall be entitled to receive 50% of the verified net savings as an incentive fee.",
            "Clause 13.4: Payment in Applicable Currencies shall follow the base exchange rates frozen 28 days prior to the bid submission deadline.",
        ],
        "Contract Conditions - NH-44",
    )
    # Page 13: Clause 15.2 (amended by Circular 06)
    _add_wrapped_page(
        d1,
        "CONTRACT DOCUMENT VOL-I | SECURITIES & RETENTION",
        "Section 15: Performance Security and Retention Money",
        [
            "Clause 15.1: Performance Security shall be furnished within 30 days of Letter of Acceptance in the form of an unconditional Bank Guarantee equal to 5% of the Accepted Contract Amount.",
            "Clause 15.2: Retention Money shall be deducted from each Interim Payment Certificate at the rate of 6% of certified gross work value, subject to a maximum cumulative cap of 5% of the Accepted Contract Amount. Half of the Retention Money shall be released upon issuance of the Taking-Over Certificate and the balance upon expiry of the Defect Liability Period.",
        ],
        "Contract Conditions - NH-44",
    )
    _pad_filler_pages(d1, "Contract Conditions - NH-44", 16, 4)
    # Page 18: Clause 20.1 (amended by Circular 02)
    _add_wrapped_page(
        d1,
        "CONTRACT DOCUMENT VOL-I | CLAIMS, DISPUTES AND ARBITRATION",
        "Section 20: Contractor's Claims and Notice Period",
        [
            "Clause 20.1: Contractor's Claims: If the Contractor considers himself to be entitled to any extension of the Time for Completion and/or any additional payment, under any Clause of these Conditions or otherwise in connection with the Contract, the Contractor shall give notice to the Engineer, describing the event or circumstance giving rise to the claim. The notice shall be given as soon as practicable, and not later than 28 days after the Contractor became aware, or should have become aware, of the event or circumstance.",
            "Clause 20.2: Failure to submit the initial claim notice within the stipulated period shall absolve the Employer of all liability unless the Engineer grants an exceptional condonation in writing.",
        ],
        "Contract Conditions - NH-44",
    )
    d1.save(d1_path)
    d1.close()
    manifest.append({
        "doc_key": "contract-conditions",
        "title": "Contract Conditions NH-44",
        "filename": d1_path.name,
        "doc_type": "contract_conditions",
        "date_of_issue": "2025-01-10",
        "effective_date": "2025-01-15",
        "package": "all",
    })

    # -------------------------------------------------------------------------
    # 2. Technical Specifications Roadworks (~32 pages, clauses 4.12.3, 5.2.1, 6.1.4, 7.8.2)
    # -------------------------------------------------------------------------
    d2_path = PDF_DIR / "02_Technical_Specifications_Roadworks.pdf"
    d2 = fitz.open()
    _add_wrapped_page(
        d2,
        "TECHNICAL SPECIFICATIONS VOL-II | SECTION 300-500",
        "Scope of Highway Pavement & Earthwork Specifications",
        [
            "Clause 3.1.1: All highway pavement layers from bottom to top—Embankment, Subgrade, Granular Sub-Base (GSB), Wet Mix Macadam (WMM), Dense Bituminous Macadam (DBM), and Bituminous Concrete (BC)—shall conform strictly to MORTH 5th Revision standards as modified herein.",
            "Clause 3.4.1: Embankment fill material shall have a maximum dry density (MDD) of not less than 1.75 g/cc when compacted to 95% of heavy compaction Proctor density.",
        ],
        "Technical Specifications - NH-44",
    )
    _pad_filler_pages(d2, "Technical Specifications - NH-44", 3, 6)
    # Page 8: Clause 4.12.3 (Amended by Circular 01)
    _add_wrapped_page(
        d2,
        "TECHNICAL SPECIFICATIONS VOL-II | GRANULAR SUB-BASE & WMM",
        "Section 4.12: Wet Mix Macadam (WMM) Material & Compaction",
        [
            "Clause 4.12.1: Crushed stone aggregates for Wet Mix Macadam shall be clean, hard, durable, and free from organic matter, soft particles, or clay lumps.",
            "Clause 4.12.3: Aggregate Impact Value and WMM Compaction: Coarse aggregates used in Wet Mix Macadam (WMM) shall have an Aggregate Impact Value (AIV) not exceeding 30%, and a combined Flakiness and Elongation Index not exceeding 35%. The compacted WMM layer shall achieve a field dry density of at least 98% of the maximum laboratory dry density (MDD) determined as per IS:2720 (Part 8).",
            "Clause 4.12.4: Rolling of WMM shall be carried out using a smooth wheeled vibratory roller of minimum 80 to 100 kN static weight.",
        ],
        "Technical Specifications - NH-44",
    )
    _pad_filler_pages(d2, "Technical Specifications - NH-44", 4, 5)
    # Page 14: Clause 5.2.1 (Amended by Circular 03)
    _add_wrapped_page(
        d2,
        "TECHNICAL SPECIFICATIONS VOL-II | BITUMINOUS BASES",
        "Section 5.2: Dense Bituminous Macadam (DBM)",
        [
            "Clause 5.2.1: DBM Binder and Bitumen Content: For Dense Bituminous Macadam (DBM) Grading-II, the minimum bitumen content by weight of total mix shall be 4.5%, using VG-30 paving grade bitumen conforming to IS:73. Air voids in the compacted Marshall specimen shall be maintained between 3% and 5%.",
            "Clause 5.2.2: Tack coat over primed granular surface shall be applied using rapid-setting cationic bitumen emulsion (RS-1) at 0.25 to 0.30 kg/sqm.",
        ],
        "Technical Specifications - NH-44",
    )
    # Page 15: Clause 6.1.4 (Amended by Circular 05)
    _add_wrapped_page(
        d2,
        "TECHNICAL SPECIFICATIONS VOL-II | WEARING COURSE",
        "Section 6.1: Bituminous Concrete (BC) Laying & Temperature",
        [
            "Clause 6.1.4: Bituminous Concrete Laying Temperature: Bituminous Concrete (BC) Grade-I shall be produced in a batch-type hot mix plant at 150°C to 165°C. The minimum laying temperature behind the paver screed prior to initial breakdown rolling shall not be less than 135°C. Any load arriving below 130°C shall be summarily rejected at site.",
            "Clause 6.1.5: Surface unevenness measured with a 3-metre straight edge shall not exceed 3 mm longitudinally.",
        ],
        "Technical Specifications - NH-44",
    )
    _pad_filler_pages(d2, "Technical Specifications - NH-44", 6, 4)
    # Page 20: Clause 7.8.2 (Amended by Circular 04)
    _add_wrapped_page(
        d2,
        "TECHNICAL SPECIFICATIONS VOL-II | SUBGRADE PREPARATION",
        "Section 7.8: Subgrade Strength and CBR Criteria",
        [
            "Clause 7.8.2: Subgrade Soaked CBR Requirement: The top 500 mm of the compacted subgrade directly beneath the pavement crust shall exhibit a minimum 4-day soaked California Bearing Ratio (CBR) of 8% when tested at 97% of maximum dry density.",
            "Clause 7.8.3: Expansive black cotton soils with free swell index exceeding 50% shall be replaced or stabilized with 3% hydrated lime.",
        ],
        "Technical Specifications - NH-44",
    )
    d2.save(d2_path)
    d2.close()
    manifest.append({
        "doc_key": "technical-spec",
        "title": "Technical Specifications Roadworks",
        "filename": d2_path.name,
        "doc_type": "technical_spec",
        "date_of_issue": "2025-01-12",
        "effective_date": "2025-01-15",
        "package": "all",
    })

    # -------------------------------------------------------------------------
    # 3. Quality Control Manual (with structured vector tables for Variant B!)
    # -------------------------------------------------------------------------
    d3_path = PDF_DIR / "03_Quality_Control_Manual.pdf"
    d3 = fitz.open()
    _add_wrapped_page(
        d3,
        "QUALITY ASSURANCE & CONTROL MANUAL | NH-44",
        "Chapter 1: Quality Management System & Laboratory Setup",
        [
            "Clause Q-1.1: Every package contractor shall establish a fully equipped NABL-calibrated field laboratory with compression testing machine, Marshall stability apparatus, Proctor compaction moulds, CBR apparatus, and nuclear density gauges.",
            "Clause Q-1.2: All Request for Inspection (RFI) approvals require verified test reports matching the minimum testing frequencies tabulated in Chapter 2.",
        ],
        "Quality Control Manual - NH-44",
    )
    # Page 2: Layer Test Frequency Table (Variant B primary target!)
    _draw_table_page(
        d3,
        "QUALITY CONTROL MANUAL | CHAPTER 2 - TESTING SCHEDULES",
        "Table 2.1: Mandatory Quality Control Test Frequency per Pavement Layer",
        "Table 2.1 specifies the minimum field and laboratory testing frequencies for each road pavement layer from bottom to top.",
        headers=["Layer", "Compaction Test Freq", "Gradation / Mix Freq", "Strength / Stability", "Thickness Tol."],
        rows=[
            ["Embankment", "1 test per 3000 sqm", "1 test per 3000 cum", "MDD >= 1.75 g/cc", "+/- 25 mm"],
            ["Subgrade", "1 test per 2000 sqm", "1 test per 1500 cum", "Soaked CBR >= 10%", "+/- 20 mm"],
            ["GSB", "1 test per 1000 sqm", "1 test per 400 cum", "CBR >= 30% (1/3000 cum)", "+/- 10 mm"],
            ["WMM", "1 test per 1000 sqm", "1 test per 200 cum", "AIV check 1/200 cum", "+/- 10 mm"],
            ["DBM", "1 core per 700 sqm", "2 tests per day/plant", "Marshall >= 9 kN", "+/- 6 mm"],
            ["BC", "1 core per 700 sqm", "2 tests per day/plant", "Marshall >= 12 kN", "+/- 4 mm"],
        ],
        col_widths=[78, 120, 120, 115, 66],
    )
    # Page 3: Concrete Grade Table
    _draw_table_page(
        d3,
        "QUALITY CONTROL MANUAL | CHAPTER 3 - STRUCTURAL CONCRETE",
        "Table 3.1: Structural Concrete Mix Design & Curing Requirements",
        "All bridge substructures, culverts, and retaining walls shall satisfy the concrete design parameters below.",
        headers=["Grade", "Min Cement (kg/m3)", "Max W/C Ratio", "28-Day Strength", "Min Curing Days"],
        rows=[
            ["M20", "300", "0.55", "20 MPa", "7 days"],
            ["M25", "320", "0.50", "25 MPa", "10 days"],
            ["M30", "350", "0.45", "30 MPa", "10 days"],
            ["M35", "380", "0.42", "35 MPa", "14 days"],
            ["M40", "400", "0.40", "40 MPa", "14 days"],
            ["M45", "420", "0.38", "45 MPa", "14 days"],
        ],
        col_widths=[80, 115, 95, 105, 104],
    )
    _pad_filler_pages(d3, "Quality Control Manual - NH-44", 4, 8)
    d3.save(d3_path)
    d3.close()
    manifest.append({
        "doc_key": "quality-manual",
        "title": "Quality Control Manual",
        "filename": d3_path.name,
        "doc_type": "quality_manual",
        "date_of_issue": "2025-01-25",
        "effective_date": "2025-02-01",
        "package": "all",
    })

    # -------------------------------------------------------------------------
    # 4-9. Six Circulars (each amending a named clause from an effective date)
    # -------------------------------------------------------------------------
    circulars = [
        {
            "file": "04_Circular_01_WMM_Compaction.pdf",
            "doc_key": "circular-01",
            "title": "Circular 01 - WMM Aggregate & Compaction Amendment",
            "issue": "2025-08-20",
            "effective": "2025-09-01",
            "amends_doc": "technical-spec",
            "amends_clause": "4.12.3",
            "body": [
                "CIRCULAR NO. NH44/TECH/2025/01 (Effective from 01 September 2025)",
                "Subject: Amendment to Technical Specifications Clause 4.12.3 (Wet Mix Macadam AIV & Compaction).",
                "In partial modification of Technical Specifications Roadworks Clause 4.12.3, the Competent Authority hereby orders the following revised acceptance limits for all packages:",
                "1. The maximum permissible Aggregate Impact Value (AIV) for Wet Mix Macadam (WMM) coarse aggregate is tightened from 30% to 24%.",
                "2. The minimum required field dry density for compacted WMM is increased from 98% to 98.5% of laboratory MDD.",
                "3. Combined Flakiness and Elongation Index limit remains unchanged at 35%.",
                "All other sub-clauses of Section 4.12 remain unaltered. This amendment takes effect from 2025-09-01.",
            ],
        },
        {
            "file": "05_Circular_02_Claims_Notice.pdf",
            "doc_key": "circular-02",
            "title": "Circular 02 - Contractor Claims Notice Period",
            "issue": "2025-10-20",
            "effective": "2025-11-01",
            "amends_doc": "contract-conditions",
            "amends_clause": "20.1",
            "body": [
                "CIRCULAR NO. NH44/CONT/2025/02 (Effective from 01 November 2025)",
                "Subject: Amendment to Contract Conditions NH-44 Clause 20.1 (Contractor's Claims Notice).",
                "To prevent premature disputes caused by delayed site records, Clause 20.1 of the Contract Conditions is hereby amended as follows:",
                "The maximum window for the Contractor to submit an initial written notice of claim to the Authority's Engineer is extended from 28 days to 42 days after the Contractor became aware of the event or circumstance.",
                "Detailed interim particulars shall continue to be filed every 14 days thereafter.",
            ],
        },
        {
            "file": "06_Circular_03_DBM_Bitumen.pdf",
            "doc_key": "circular-03",
            "title": "Circular 03 - DBM Minimum Bitumen Content",
            "issue": "2026-01-05",
            "effective": "2026-01-15",
            "amends_doc": "technical-spec",
            "amends_clause": "5.2.1",
            "body": [
                "CIRCULAR NO. NH44/TECH/2026/03 (Effective from 15 January 2026)",
                "Subject: Amendment to Technical Specifications Clause 5.2.1 (Dense Bituminous Macadam Binder & Content).",
                "Considering heavy axle load forecasts on NH-44, Clause 5.2.1 of Technical Specifications Roadworks is amended:",
                "1. Minimum bitumen content by weight of total mix for DBM Grading-II is increased from 4.5% to 4.7%.",
                "2. Paving grade bitumen VG-30 is replaced with VG-40 viscosity grade bitumen conforming to IS:73:2013.",
                "Existing approved job mix formulas using VG-30 shall be revised prior to the next DBM paving cycle.",
            ],
        },
        {
            "file": "07_Circular_04_Subgrade_CBR.pdf",
            "doc_key": "circular-04",
            "title": "Circular 04 - Subgrade Soaked CBR Revision",
            "issue": "2026-02-18",
            "effective": "2026-03-01",
            "amends_doc": "technical-spec",
            "amends_clause": "7.8.2",
            "body": [
                "CIRCULAR NO. NH44/TECH/2026/04 (Effective from 01 March 2026)",
                "Subject: Amendment to Technical Specifications Clause 7.8.2 (Subgrade Soaked CBR).",
                "Clause 7.8.2 of Technical Specifications Roadworks is hereby amended:",
                "The minimum 4-day soaked CBR for the top 500 mm subgrade layer is revised upward from 8% to 10% (tested at 97% MDD). Borrow areas failing to yield 10% soaked CBR shall undergo mechanical or lime stabilization.",
            ],
        },
        {
            "file": "08_Circular_05_BC_Temperature.pdf",
            "doc_key": "circular-05",
            "title": "Circular 05 - Bituminous Concrete Laying Temperature",
            "issue": "2026-04-20",
            "effective": "2026-05-01",
            "amends_doc": "technical-spec",
            "amends_clause": "6.1.4",
            "body": [
                "CIRCULAR NO. NH44/TECH/2026/05 (Effective from 01 May 2026)",
                "Subject: Amendment to Technical Specifications Clause 6.1.4 (BC Laying Temperature).",
                "Following adoption of Polymer Modified Bitumen (PMB-40) on main carriageway wearing courses, Clause 6.1.4 is amended as follows:",
                "The minimum laying temperature behind the paver screed for Bituminous Concrete (BC) Grade-I is raised from 135°C to 140°C, and the rejection threshold at site is raised from 130°C to 135°C.",
            ],
        },
        {
            "file": "09_Circular_06_Retention_Cap.pdf",
            "doc_key": "circular-06",
            "title": "Circular 06 - Retention Money Cap Reduction",
            "issue": "2026-05-20",
            "effective": "2026-06-01",
            "amends_doc": "contract-conditions",
            "amends_clause": "15.2",
            "body": [
                "CIRCULAR NO. NH44/FIN/2026/06 (Effective from 01 June 2026)",
                "Subject: Amendment to Contract Conditions Clause 15.2 (Retention Money).",
                "Pursuant to Ministry liquidity relief guidelines, Clause 15.2 of Contract Conditions NH-44 is amended:",
                "The maximum cumulative cap on Retention Money is reduced from 5% to 3% of the Accepted Contract Amount. Deduction rate per Interim Payment Certificate is reduced from 6% to 4%.",
            ],
        },
    ]

    for c in circulars:
        c_path = PDF_DIR / c["file"]
        cdoc = fitz.open()
        _add_wrapped_page(cdoc, "OFFICIAL PROJECT CIRCULAR | NH-44", c["title"], c["body"], c["title"])
        cdoc.save(c_path)
        cdoc.close()
        manifest.append({
            "doc_key": c["doc_key"],
            "title": c["title"],
            "filename": c["file"],
            "doc_type": "circular",
            "date_of_issue": c["issue"],
            "effective_date": c["effective"],
            "package": "all",
            "amends_doc_key": c["amends_doc"],
            "amends_clause": c["amends_clause"],
        })

    # -------------------------------------------------------------------------
    # 10-17. Eight Minutes of Meetings (3 'all', 2 'PKG-1', 2 'PKG-2', 1 'PKG-3')
    # -------------------------------------------------------------------------
    moms = [
        ("10_MoM_01_Kickoff_All.pdf", "mom-01-all", "MoM 01 - Project Kickoff (All Packages)", "2025-02-15", "all", [
            "MINUTES OF MEETING #01 (ALL PACKAGES) - Date: 15 Feb 2025",
            "1. Monthly Progress Review (MPR) shall be held on the 5th working day of every month at the Head Office conference room.",
            "2. All RFIs must be logged digitally with geo-tagged site photographs and chainage limits.",
        ]),
        ("11_MoM_02_Monsoon_Safety_All.pdf", "mom-02-all", "MoM 02 - Monsoon Preparedness (All Packages)", "2025-06-10", "all", [
            "MINUTES OF MEETING #02 (ALL PACKAGES) - Date: 10 Jun 2025",
            "1. Bituminous paving (DBM/BC) shall remain suspended whenever ambient rainfall exceeds 2 mm/hr or pavement surface has standing moisture.",
            "2. Temporary side drains shall be desilted every 15 days during June to September.",
        ]),
        ("12_MoM_03_Audit_Review_All.pdf", "mom-03-all", "MoM 03 - Quality Audit Review (All Packages)", "2025-12-05", "all", [
            "MINUTES OF MEETING #03 (ALL PACKAGES) - Date: 05 Dec 2025",
            "1. Third-party independent core density verification shall cover at least 5% of completed DBM and BC stretches.",
            "2. Batching plant printouts must be attached to every structural concrete pour card.",
        ]),
        ("13_MoM_PKG1_Bridge_Foundations.pdf", "mom-pkg1-01", "MoM PKG-1 - Bridge Foundations & Utility Shifting", "2026-01-20", "PKG-1", [
            "MINUTES OF PACKAGE-1 REVIEW MEETING - Date: 20 Jan 2026 (RESTRICTED TO PKG-1)",
            "1. Major Bridge at Km 12+400: Pier P-4 bored cast-in-situ pile depth is finalized at 22.0 metres below scour level due to fractured quartzitic strata.",
            "2. 11 kV overhead utility line shifting between Km 11+800 and Km 13+100 is scheduled for completion by 15 March 2026.",
        ]),
        ("14_MoM_PKG1_Quarry_Approval.pdf", "mom-pkg1-02", "MoM PKG-1 - Basalt Quarry & Crusher Approval", "2026-02-12", "PKG-1", [
            "MINUTES OF PACKAGE-1 QUARRY COMMITTEE - Date: 12 Feb 2026 (RESTRICTED TO PKG-1)",
            "1. Basalt Quarry Q-1B at Lakhanpur (18 km lead from PKG-1 camp) is approved for WMM and DBM aggregates after passing petrographic soundness tests.",
            "2. Daily crusher output allocation for PKG-1 is fixed at 1,800 MT.",
        ]),
        ("15_MoM_PKG2_Land_Acquisition.pdf", "mom-pkg2-01", "MoM PKG-2 - ROB Compensation & Culvert Redesign", "2026-02-25", "PKG-2", [
            "MINUTES OF PACKAGE-2 REVIEW MEETING - Date: 25 Feb 2026 (RESTRICTED TO PKG-2)",
            "1. Railway Over Bridge (ROB) at Km 24+600: Right-of-Way compensation for Survey No. 114/B is approved at INR 4.85 Crore; possession to be handed over on 10 April 2026.",
            "2. Box culvert at Km 27+350 is redesigned from single-cell 3m x 3m to twin-cell 4m x 3m to match peak monsoon discharge.",
        ]),
        ("16_MoM_PKG2_Toll_Plaza.pdf", "mom-pkg2-02", "MoM PKG-2 - Toll Plaza Canopy & Lane Geometry", "2026-03-18", "PKG-2", [
            "MINUTES OF PACKAGE-2 TOLL INFRASTRUCTURE MEETING - Date: 18 Mar 2026 (RESTRICTED TO PKG-2)",
            "1. Toll Plaza at Km 31+200 shall have 12 FASTag lanes (6+6) with standard lane width of 3.75 metres and an extra-wide 4.50 metre ODC lane on each direction.",
            "2. Steel canopy foundation bolts shall be grade 8.8 high-strength anchor bolts embedded 900 mm into M35 pedestals.",
        ]),
        ("17_MoM_PKG3_Tunnel_Drainage.pdf", "mom-pkg3-01", "MoM PKG-3 - Cut-and-Cover Tunnel Drainage", "2026-04-02", "PKG-3", [
            "MINUTES OF PACKAGE-3 TECHNICAL MEETING - Date: 02 Apr 2026 (RESTRICTED TO PKG-3)",
            "1. Cut-and-cover underpass at Km 48+900 requires a dedicated 450 mm HDPE perforated sub-surface drainage gallery with twin submersible sump pumps of 15 HP capacity each.",
        ]),
    ]
    for fname, dkey, title, dt, pkg, body in moms:
        mp = PDF_DIR / fname
        mdoc = fitz.open()
        _add_wrapped_page(mdoc, f"MINUTES OF MEETING | PACKAGE: {pkg}", title, body, title)
        mdoc.save(mp)
        mdoc.close()
        manifest.append({
            "doc_key": dkey,
            "title": title,
            "filename": fname,
            "doc_type": "minutes",
            "date_of_issue": dt,
            "effective_date": dt,
            "package": pkg,
        })

    # -------------------------------------------------------------------------
    # 18-19. Two Scanned Image-Only PDFs (Zero text layer -> needs OCR!)
    # -------------------------------------------------------------------------
    s1_path = PDF_DIR / "18_Scanned_Geotech_Clearance_Note.pdf"
    _create_scanned_image_pdf(
        s1_path,
        header="GEOTECHNICAL INVESTIGATION UNIT - NH-44",
        title="Borehole BH-7 Foundation Clearance Note",
        lines=[
            "Location: Km 18+200 (Minor Bridge Abutment A1)",
            "Investigation Date: 14 February 2026",
            "Strata Encountered: Hard Granite Bedrock at 9.4m depth",
            "Core Recovery / RQD: 88% Core Recovery, RQD = 74%",
            "Directive: Piles at Borehole BH-7 (Km 18+200) require a",
            "minimum rock socketing depth of 3.5 metres into unweathered",
            "granite strata. Safe bearing capacity verified at 1200 kN/sqm.",
        ],
        stamp_note="APPROVED FOR CONSTRUCTION - GEOTECH LAB",
    )
    manifest.append({
        "doc_key": "scanned-geotech-bh7",
        "title": "Scanned Geotech Clearance Note (BH-7)",
        "filename": s1_path.name,
        "doc_type": "technical_spec",
        "date_of_issue": "2026-02-14",
        "effective_date": "2026-02-15",
        "package": "all",
    })

    s2_path = PDF_DIR / "19_Scanned_Lab_Calibration_Directive.pdf"
    _create_scanned_image_pdf(
        s2_path,
        header="CENTRAL QUALITY LABORATORY - NH-44",
        title="Nuclear Density Gauge (NDG-04) Calibration Directive",
        lines=[
            "Equipment ID: Nuclear Density Gauge NDG-04 (Troxler 3440)",
            "Calibration Certificate No: NABL-2026-8841",
            "Rule 1: NDG-04 field calibration is valid strictly for 90 days",
            "from the date of laboratory standardization.",
            "Rule 2: Every 500 metres of compacted WMM or Subgrade",
            "must be cross-checked against the Sand Replacement Method.",
            "Deviation exceeding 1.5% invalidates the NDG stretch log.",
        ],
        stamp_note="MANDATORY LAB DIRECTIVE - QA/QC",
    )
    manifest.append({
        "doc_key": "scanned-ndg-calibration",
        "title": "Scanned Lab Calibration Directive (NDG-04)",
        "filename": s2_path.name,
        "doc_type": "quality_manual",
        "date_of_issue": "2026-03-05",
        "effective_date": "2026-03-05",
        "package": "all",
    })

    # -------------------------------------------------------------------------
    # 20-21. Two Same-Rank Disagreeing Documents (Variant D!)
    # Neither amends the other; same authority_rank (minutes = 40)
    # -------------------------------------------------------------------------
    v1_path = PDF_DIR / "20_Tech_Memo_A_Expansion_Joint_PKG1.pdf"
    v1 = fitz.open()
    _add_wrapped_page(
        v1,
        "TECHNICAL COORDINATION MEMO | PACKAGE: PKG-1",
        "Memo A: Minor Bridge Expansion Joint Gap Specification",
        [
            "TECHNICAL MEMO NO. PKG1/STR/MEMO-A (Issued: 10 February 2026)",
            "Subject: Strip-Seal Expansion Joint Gap Width for Minor Bridges in PKG-1.",
            "For all minor bridges under Package PKG-1 (spans 12 m to 20 m), the nominal preset expansion joint gap width at 25°C mean bridge temperature shall be fixed at 40 mm with elastomeric strip seal profile.",
        ],
        "Tech Memo A - PKG-1",
    )
    v1.save(v1_path)
    v1.close()
    manifest.append({
        "doc_key": "memo-a-joint",
        "title": "Tech Memo A - Expansion Joint Gap (PKG-1)",
        "filename": v1_path.name,
        "doc_type": "minutes",
        "date_of_issue": "2026-02-10",
        "effective_date": "2026-02-10",
        "package": "PKG-1",
    })

    v2_path = PDF_DIR / "21_Tech_Memo_B_Expansion_Joint_PKG1.pdf"
    v2 = fitz.open()
    _add_wrapped_page(
        v2,
        "TECHNICAL COORDINATION MEMO | PACKAGE: PKG-1",
        "Memo B: Minor Bridge Expansion Joint Gap Specification",
        [
            "TECHNICAL MEMO NO. PKG1/HWY/MEMO-B (Issued: 20 April 2026)",
            "Subject: Strip-Seal Expansion Joint Gap Width for Minor Bridges in PKG-1.",
            "For all minor bridges under Package PKG-1 (spans 12 m to 20 m), the nominal preset expansion joint gap width at 25°C mean bridge temperature shall be fixed at 50 mm with modular strip seal assembly.",
        ],
        "Tech Memo B - PKG-1",
    )
    v2.save(v2_path)
    v2.close()
    manifest.append({
        "doc_key": "memo-b-joint",
        "title": "Tech Memo B - Expansion Joint Gap (PKG-1)",
        "filename": v2_path.name,
        "doc_type": "minutes",
        "date_of_issue": "2026-04-20",
        "effective_date": "2026-04-20",
        "package": "PKG-1",
    })

    # -------------------------------------------------------------------------
    # 22-25. Four Additional Guidelines & Replaceable Spec Demo
    # -------------------------------------------------------------------------
    extras = [
        ("22_Environmental_EMP_Guidelines.pdf", "emp-guidelines", "Environmental Management Plan (EMP)", "technical_spec", "2025-02-10", "all", [
            "ENVIRONMENTAL MANAGEMENT PLAN | NH-44",
            "Clause EMP-1.1: Compensatory tree plantation shall be undertaken at a mandatory ratio of 1:10 (ten saplings planted for every single mature tree felled), with 3-year survival monitoring.",
            "Clause EMP-1.2: Ambient PM10 dust levels at active batching plants and haul roads shall be controlled below 100 ug/cum using water sprinklers twice daily.",
        ]),
        ("23_Traffic_Safety_Workzone_Manual.pdf", "traffic-safety", "Traffic Safety & Workzone Manual", "technical_spec", "2025-02-12", "all", [
            "WORKZONE TRAFFIC SAFETY MANUAL (IRC:SP:55) | NH-44",
            "Clause TS-2.1: Advance warning retro-reflective signage shall be installed 200 metres prior to any active lane diversion or construction zone.",
            "Clause TS-2.2: Maximum permissible vehicle speed inside active highway workzones is restricted to 30 km/h, enforced via rumble strips and solar blinkers spaced at 15 m intervals.",
        ]),
        ("24_Drainage_Culvert_Design_Note.pdf", "drainage-design", "Drainage & Culvert Design Note", "technical_spec", "2025-03-01", "all", [
            "DRAINAGE & CROSS-DRAINAGE DESIGN NOTE | NH-44",
            "Clause DR-4.1: Minimum earth cushion cover over RCC box culverts carrying highway traffic shall be 600 mm unless designed as zero-cushion deck slab structures.",
            "Clause DR-4.2: All cross-drainage RCC pipes under carriageway shall strictly be NP4 heavy-duty class conforming to IS:458.",
        ]),
        ("25_Temporary_Diversion_Spec.pdf", "temp-diversion-spec", "Temporary Diversion Road Specification", "technical_spec", "2025-03-10", "all", [
            "TEMPORARY DIVERSION ROAD SPECIFICATION | NH-44",
            "Clause TD-1.1: Minimum carriageway width for a two-lane temporary traffic diversion around bridge construction sites shall be 5.5 metres with 1.0 metre earthen shoulders on each side.",
            "Clause TD-1.2: Diversion surface shall receive a 50 mm bituminous premix carpet with seal coat for dust-free all-weather operation.",
        ]),
    ]
    for fname, dkey, title, dtype, dt, pkg, body in extras:
        ep = PDF_DIR / fname
        edoc = fitz.open()
        _add_wrapped_page(edoc, f"{title.upper()} | NH-44", title, body, title)
        _pad_filler_pages(edoc, title, 9, 4)
        edoc.save(ep)
        edoc.close()
        manifest.append({
            "doc_key": dkey,
            "title": title,
            "filename": fname,
            "doc_type": dtype,
            "date_of_issue": dt,
            "effective_date": dt,
            "package": pkg,
        })

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    total_pages = 0
    for item in manifest:
        with fitz.open(PDF_DIR / item["filename"]) as d:
            total_pages += len(d)
    print(f"Generated {len(manifest)} PDFs totaling {total_pages} pages in {PDF_DIR}")


if __name__ == "__main__":
    build_dataset()
