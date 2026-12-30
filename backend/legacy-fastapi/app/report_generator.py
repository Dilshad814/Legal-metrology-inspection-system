import io
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import UPLOAD_DIR
from app.models import Scan


def _resolve_field_color(field, violations_by_field: set) -> tuple:
    """Return BGR color tuple for OpenCV annotation: red=violation, yellow=manual verify, green=OK."""
    if field.field_name in violations_by_field:
        return (40, 40, 220)  # Red in BGR
    if field.needs_manual_verify and not field.is_manually_verified:
        return (0, 180, 235)  # Amber/Yellow in BGR
    return (34, 160, 60)  # Green in BGR


def generate_annotated_image_bytes(image_record, scan: Scan) -> Optional[bytes]:
    """Render bounding box overlays onto an inspection image and return PNG bytes."""
    path = Path(image_record.file_path)
    if not path.exists():
        alt = UPLOAD_DIR / path.name
        if alt.exists():
            path = alt
        else:
            return None

    img = cv2.imread(str(path))
    if img is None:
        return None

    violations_by_field = {v.field_name for v in scan.violations if v.field_name}

    for field in scan.extracted_fields:
        if field.image_id != image_record.id or not field.bbox:
            continue
        b = field.bbox
        x, y, w, h = int(b.get("x", 0)), int(b.get("y", 0)), int(b.get("w", 0)), int(b.get("h", 0))
        color = _resolve_field_color(field, violations_by_field)
        cv2.rectangle(img, (x, y), (x + w, y + h), color, 3)

        label = f"{field.field_name} ({int(field.confidence * 100)}%)"
        cv2.rectangle(img, (x, max(0, y - 24)), (x + max(140, len(label) * 9), y), color, -1)
        cv2.putText(
            img,
            label,
            (x + 4, max(16, y - 7)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    ok, buf = cv2.imencode(".png", img)
    return buf.tobytes() if ok else None


def _status_badge_color(status: str):
    if status == "COMPLIANT":
        return colors.HexColor("#15803D")
    if status == "NON-COMPLIANT":
        return colors.HexColor("#B91C1C")
    return colors.HexColor("#B45309")


def generate_pdf_report(scan: Scan) -> bytes:
    """Generate an official Inspection Report PDF using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#0F172A"), spaceAfter=4)
    sub_style = ParagraphStyle("SubCustom", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#475569"), spaceAfter=10)
    h2_style = ParagraphStyle("H2Custom", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#1E3A8A"), spaceBefore=10, spaceAfter=6)
    cell_style = ParagraphStyle("CellCustom", parent=styles["Normal"], fontSize=8.5, leading=11)

    elements: List[Any] = []

    elements.append(Paragraph("Department of Consumer Affairs, Government of India", sub_style))
    elements.append(Paragraph(f"LegalMetro Checker — Inspection Report #{scan.id}", title_style))
    elements.append(Paragraph(f"Legal Metrology (Packaged Commodities) Rules, 2011 | Generated: {datetime.utcnow().strftime('%d %b %Y %H:%M UTC')}", sub_style))

    verdict_color = _status_badge_color(scan.overall_status)
    verdict_tbl = Table(
        [
            [
                Paragraph(f"<b>OVERALL VERDICT:</b> {scan.overall_status}", ParagraphStyle("V1", parent=styles["Normal"], textColor=colors.white, fontSize=10.5)),
                Paragraph(f"<b>COMPLIANCE SCORE:</b> {scan.compliance_score} / 100", ParagraphStyle("V2", parent=styles["Normal"], textColor=colors.white, fontSize=10.5)),
                Paragraph(f"<b>ACTION STATUS:</b> {scan.action_status}", ParagraphStyle("V3", parent=styles["Normal"], textColor=colors.white, fontSize=10.5)),
            ]
        ],
        colWidths=[65 * mm, 55 * mm, 60 * mm],
    )
    verdict_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), verdict_color),
                ("PADDING", (0, 0), (-1, -1), 8),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    elements.append(verdict_tbl)
    elements.append(Spacer(1, 8))

    elements.append(Paragraph("1. Commodity & Inspection Details", h2_style))
    inspector_name = scan.inspector.full_name if scan.inspector else f"User #{scan.inspector_id}"
    meta_rows = [
        ["Product Name", scan.product_name, "Brand", scan.brand],
        ["Category", scan.category.title(), "Batch No.", scan.batch_no or "N/A"],
        ["State / Location", scan.location_state, "Inspector", inspector_name],
        ["Inspection Date", scan.created_at.strftime("%d %b %Y %H:%M") if scan.created_at else "-", "Pack Width (mm)", f"{scan.real_pack_width_mm or 120.0} mm ({'ESTIMATE' if scan.is_width_estimated else 'Measured'})"],
    ]
    meta_tbl = Table(meta_rows, colWidths=[35 * mm, 55 * mm, 35 * mm, 55 * mm])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(meta_tbl)

    elements.append(Paragraph("2. Extracted Mandatory Declarations", h2_style))
    field_rows = [["Declaration Field", "Extracted / Verified Value", "Panel", "Conf.", "Status"]]
    for f in scan.extracted_fields:
        val = f.edited_value if f.edited_value is not None else (f.extracted_value or "NOT DETECTED")
        status_txt = "Manually Verified" if f.is_manually_verified else ("Manual Verify" if f.needs_manual_verify else "Verified")
        field_rows.append(
            [
                Paragraph(f.display_label, cell_style),
                Paragraph(str(val), cell_style),
                (f.panel_type or "-").upper(),
                f"{int(f.confidence * 100)}%",
                status_txt,
            ]
        )
    ftbl = Table(field_rows, colWidths=[45 * mm, 75 * mm, 18 * mm, 14 * mm, 28 * mm])
    ftbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(ftbl)

    elements.append(Paragraph("3. Compliance Violations & Legal References", h2_style))
    if scan.violations:
        v_rows = [["Rule ID", "Severity", "Legal Ref.", "Violation & Explanation"]]
        for v in scan.violations:
            v_rows.append(
                [
                    v.rule_id,
                    v.severity.upper(),
                    v.legal_reference,
                    Paragraph(f"<b>{v.rule_name}</b><br/>{v.explanation}", cell_style),
                ]
            )
        vtbl = Table(v_rows, colWidths=[24 * mm, 20 * mm, 32 * mm, 104 * mm])
        vtbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7F1D1D")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        elements.append(vtbl)
    else:
        elements.append(Paragraph("No violations flagged under Legal Metrology (Packaged Commodities) Rules, 2011.", styles["Normal"]))

    if scan.images:
        elements.append(Paragraph("4. Annotated Evidence Images", h2_style))
        for img_rec in scan.images:
            annotated_bytes = generate_annotated_image_bytes(img_rec, scan)
            if annotated_bytes:
                pil_img = Image.open(io.BytesIO(annotated_bytes))
                iw, ih = pil_img.size
                max_w = 155 * mm
                ratio = min(max_w / iw, (95 * mm) / ih)
                rl_img = RLImage(io.BytesIO(annotated_bytes), width=iw * ratio, height=ih * ratio)
                elements.append(Paragraph(f"Panel: {img_rec.panel_type.upper()} {'(Principal Display Panel)' if img_rec.is_principal_display_panel else ''} — {img_rec.original_filename}", sub_style))
                elements.append(rl_img)
                elements.append(Spacer(1, 6))

    doc.build(elements)
    return buffer.getvalue()


def generate_excel_report(scan: Scan) -> bytes:
    """Generate an Inspection Report workbook (.xlsx) using openpyxl."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Inspection Summary"

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    bold_font = Font(bold=True)

    ws.merge_cells("A1:E1")
    ws["A1"] = f"LegalMetro Checker — Inspection Report #{scan.id} (Department of Consumer Affairs)"
    ws["A1"].font = Font(bold=True, size=13, color="0F172A")

    details = [
        ("Product Name", scan.product_name),
        ("Brand", scan.brand),
        ("Category", scan.category.title()),
        ("Batch No.", scan.batch_no or "N/A"),
        ("State / Location", scan.location_state),
        ("Inspector", scan.inspector.full_name if scan.inspector else f"User #{scan.inspector_id}"),
        ("Inspection Date", scan.created_at.strftime("%d %b %Y %H:%M") if scan.created_at else "-"),
        ("Overall Verdict", scan.overall_status),
        ("Compliance Score", f"{scan.compliance_score}/100"),
        ("Action Status", scan.action_status),
    ]
    for row_idx, (k, v) in enumerate(details, start=3):
        ws.cell(row=row_idx, column=1, value=k).font = bold_font
        ws.cell(row=row_idx, column=2, value=v)

    start_fields = len(details) + 5
    ws.cell(row=start_fields - 1, column=1, value="Extracted Mandatory Declarations").font = Font(bold=True, size=12)
    f_headers = ["Field", "Extracted Value", "Edited/Verified Value", "Panel", "Confidence", "Manual Verify"]
    for col_idx, h in enumerate(f_headers, start=1):
        c = ws.cell(row=start_fields, column=col_idx, value=h)
        c.fill = header_fill
        c.font = header_font

    for idx, f in enumerate(scan.extracted_fields, start=start_fields + 1):
        ws.cell(row=idx, column=1, value=f.display_label)
        ws.cell(row=idx, column=2, value=f.extracted_value or "NOT DETECTED")
        ws.cell(row=idx, column=3, value=f.edited_value or "-")
        ws.cell(row=idx, column=4, value=(f.panel_type or "-").upper())
        ws.cell(row=idx, column=5, value=round(f.confidence * 100, 1))
        ws.cell(row=idx, column=6, value="Yes" if f.needs_manual_verify and not f.is_manually_verified else "No")

    ws_v = wb.create_sheet(title="Violations")
    v_headers = ["Rule ID", "Rule Name", "Severity", "Legal Reference", "Explanation", "Remediation"]
    for col_idx, h in enumerate(v_headers, start=1):
        c = ws_v.cell(row=1, column=col_idx, value=h)
        c.fill = PatternFill(start_color="7F1D1D", end_color="7F1D1D", fill_type="solid")
        c.font = header_font

    for idx, v in enumerate(scan.violations, start=2):
        ws_v.cell(row=idx, column=1, value=v.rule_id)
        ws_v.cell(row=idx, column=2, value=v.rule_name)
        ws_v.cell(row=idx, column=3, value=v.severity.upper())
        ws_v.cell(row=idx, column=4, value=v.legal_reference)
        ws_v.cell(row=idx, column=5, value=v.explanation).alignment = Alignment(wrap_text=True)
        ws_v.cell(row=idx, column=6, value=v.remediation or "").alignment = Alignment(wrap_text=True)

    from openpyxl.utils import get_column_letter

    for sheet in (ws, ws_v):
        for idx, col in enumerate(sheet.columns, start=1):
            max_len = max((len(str(cell.value or "")) for cell in col), default=12)
            sheet.column_dimensions[get_column_letter(idx)].width = min(max_len + 4, 48)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_word_report(scan: Scan) -> bytes:
    """Generate an Inspection Report (.docx) using python-docx."""
    doc = Document()
    title = doc.add_heading(f"LegalMetro Checker — Inspection Report #{scan.id}", level=0)
    title.runs[0].font.color.rgb = RGBColor(15, 23, 42)
    doc.add_paragraph("Department of Consumer Affairs, Government of India | Legal Metrology (Packaged Commodities) Rules, 2011")

    verdict_p = doc.add_paragraph()
    r = verdict_p.add_run(f"OVERALL VERDICT: {scan.overall_status}  |  SCORE: {scan.compliance_score}/100  |  ACTION STATUS: {scan.action_status}")
    r.bold = True
    r.font.size = Pt(11)

    doc.add_heading("1. Commodity & Inspection Details", level=1)
    tbl = doc.add_table(rows=4, cols=4)
    tbl.style = "Table Grid"
    inspector_name = scan.inspector.full_name if scan.inspector else f"User #{scan.inspector_id}"
    data = [
        ("Product Name", scan.product_name, "Brand", scan.brand),
        ("Category", scan.category.title(), "Batch No.", scan.batch_no or "N/A"),
        ("Location/State", scan.location_state, "Inspector", inspector_name),
        ("Inspection Date", scan.created_at.strftime("%d %b %Y") if scan.created_at else "-", "Pack Width", f"{scan.real_pack_width_mm or 120.0} mm"),
    ]
    for r_idx, row in enumerate(data):
        for c_idx, val in enumerate(row):
            tbl.cell(r_idx, c_idx).text = str(val)

    doc.add_heading("2. Extracted Mandatory Declarations", level=1)
    ftbl = doc.add_table(rows=1, cols=4)
    ftbl.style = "Table Grid"
    for i, h in enumerate(["Field", "Extracted / Verified Value", "Panel", "Confidence"]):
        ftbl.rows[0].cells[i].text = h
    for f in scan.extracted_fields:
        row_cells = ftbl.add_row().cells
        row_cells[0].text = f.display_label
        row_cells[1].text = str(f.edited_value if f.edited_value is not None else (f.extracted_value or "NOT DETECTED"))
        row_cells[2].text = (f.panel_type or "-").upper()
        row_cells[3].text = f"{int(f.confidence * 100)}%"

    doc.add_heading("3. Compliance Violations", level=1)
    if scan.violations:
        vtbl = doc.add_table(rows=1, cols=4)
        vtbl.style = "Table Grid"
        for i, h in enumerate(["Rule ID", "Severity", "Legal Reference", "Explanation"]):
            vtbl.rows[0].cells[i].text = h
        for v in scan.violations:
            row_cells = vtbl.add_row().cells
            row_cells[0].text = v.rule_id
            row_cells[1].text = v.severity.upper()
            row_cells[2].text = v.legal_reference
            row_cells[3].text = f"{v.rule_name}: {v.explanation}"
    else:
        doc.add_paragraph("No violations detected.")

    if scan.images:
        doc.add_heading("4. Annotated Evidence Images", level=1)
        for img_rec in scan.images:
            annotated_bytes = generate_annotated_image_bytes(img_rec, scan)
            if annotated_bytes:
                doc.add_paragraph(f"Panel: {img_rec.panel_type.upper()} — {img_rec.original_filename}")
                doc.add_picture(io.BytesIO(annotated_bytes), width=Inches(5.5))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_draft_notice_pdf(scan: Scan, officer_name: str) -> bytes:
    """Generate a formal Draft Show-Cause / Compliance Notice PDF addressed to the manufacturer."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("NoticeBody", parent=styles["Normal"], fontSize=10, leading=14, spaceAfter=8)
    bold_hdr = ParagraphStyle("NoticeHdr", parent=styles["Heading2"], fontSize=12, alignment=1, spaceAfter=4)

    mfg_field = next((f for f in scan.extracted_fields if f.field_name == "manufacturer"), None)
    mfg_addr = (mfg_field.edited_value or mfg_field.extracted_value) if mfg_field else None
    mfg_addr = mfg_addr or f"{scan.brand} (Address not declared on label)"

    elements = [
        Paragraph("GOVERNMENT OF INDIA", bold_hdr),
        Paragraph("DEPARTMENT OF CONSUMER AFFAIRS — LEGAL METROLOGY DIVISION", bold_hdr),
        Spacer(1, 8),
        Paragraph(f"<b>Ref No:</b> LM/{scan.location_state[:3].upper()}/{datetime.utcnow().year}/SCAN-{scan.id}", body),
        Paragraph(f"<b>Date:</b> {datetime.utcnow().strftime('%d %B %Y')}", body),
        Spacer(1, 6),
        Paragraph("<b>DRAFT SHOW-CAUSE NOTICE FOR NON-COMPLIANCE</b>", bold_hdr),
        Paragraph("(Issued under the Legal Metrology Act, 2009 & Legal Metrology (Packaged Commodities) Rules, 2011)", ParagraphStyle("Sub", parent=styles["Normal"], alignment=1, fontSize=9, spaceAfter=12)),
        Paragraph(f"<b>To,</b><br/>The Manufacturer / Packer / Importer:<br/>{mfg_addr}", body),
        Paragraph(f"<b>Subject:</b> Violation of Mandatory Declarations on Packaged Commodity — <i>{scan.product_name} ({scan.brand})</i>, Batch No: {scan.batch_no or 'N/A'}.", body),
        Paragraph(
            f"During an official inspection in <b>{scan.location_state}</b> recorded under Inspection ID <b>#{scan.id}</b>, "
            f"the packaged commodity listed above was examined against the Legal Metrology (Packaged Commodities) Rules, 2011. "
            f"The inspection recorded a compliance score of <b>{scan.compliance_score}/100 ({scan.overall_status})</b> and identified the following violation(s):",
            body,
        ),
    ]

    for idx, v in enumerate(scan.violations, start=1):
        elements.append(
            Paragraph(
                f"{idx}. <b>[{v.severity.upper()}] {v.rule_name}</b> ({v.legal_reference}): {v.explanation}",
                body,
            )
        )

    elements.extend(
        [
            Spacer(1, 8),
            Paragraph(
                "You are hereby called upon to show cause within <b>15 days</b> of receipt of this notice as to why enforcement/penal action "
                "under Section 18 and Section 36 of the Legal Metrology Act, 2009 should not be initiated against you.",
                body,
            ),
            Spacer(1, 16),
            Paragraph(f"<b>Authorized Enforcement Officer</b><br/>{officer_name}<br/>Department of Consumer Affairs ({scan.location_state})", body),
        ]
    )

    doc.build(elements)
    return buffer.getvalue()


def generate_draft_notice_word(scan: Scan, officer_name: str) -> bytes:
    """Generate a formal Draft Show-Cause Notice (.docx) addressed to the manufacturer."""
    doc = Document()
    doc.add_heading("GOVERNMENT OF INDIA", level=1)
    doc.add_heading("DEPARTMENT OF CONSUMER AFFAIRS — LEGAL METROLOGY DIVISION", level=2)
    doc.add_paragraph(f"Ref No: LM/{scan.location_state[:3].upper()}/{datetime.utcnow().year}/SCAN-{scan.id}   |   Date: {datetime.utcnow().strftime('%d %B %Y')}")
    doc.add_heading("DRAFT SHOW-CAUSE NOTICE (Legal Metrology (Packaged Commodities) Rules, 2011)", level=2)

    mfg_field = next((f for f in scan.extracted_fields if f.field_name == "manufacturer"), None)
    mfg_addr = (mfg_field.edited_value or mfg_field.extracted_value) if mfg_field else None
    mfg_addr = mfg_addr or f"{scan.brand} (Address not declared on label)"

    doc.add_paragraph(f"To,\nThe Manufacturer / Packer / Importer:\n{mfg_addr}")
    doc.add_paragraph(f"Subject: Non-Compliance under Legal Metrology (Packaged Commodities) Rules, 2011 — {scan.product_name} ({scan.brand}), Batch: {scan.batch_no or 'N/A'}")
    doc.add_paragraph(
        f"During inspection #{scan.id} in {scan.location_state}, the packaged commodity '{scan.product_name}' "
        f"scored {scan.compliance_score}/100 ({scan.overall_status}). The following violations were observed:"
    )

    for idx, v in enumerate(scan.violations, start=1):
        doc.add_paragraph(f"{idx}. [{v.severity.upper()}] {v.rule_name} ({v.legal_reference}) — {v.explanation}")

    doc.add_paragraph(
        "You are directed to submit a written explanation and corrective action plan within 15 days from the date of this notice, "
        "failing which compounding/prosecution action under the Legal Metrology Act, 2009 shall be initiated."
    )
    doc.add_paragraph(f"\nAuthorized Officer:\n{officer_name}\nDepartment of Consumer Affairs ({scan.location_state})")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
