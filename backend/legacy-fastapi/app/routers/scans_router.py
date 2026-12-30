import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_user, require_roles
from app.config import ALLOWED_EXTENSIONS, MAX_FILE_SIZE_BYTES, UPLOAD_DIR
from app.database import get_db
from app.field_extractor import extract_fields_from_ocr, reparse_field_metadata
from app.models import AuditLog, ExtractedField, Scan, ScanImage, User, Violation
from app.ocr_pipeline import run_ocr_on_image
from app.report_generator import (
    generate_annotated_image_bytes,
    generate_draft_notice_pdf,
    generate_draft_notice_word,
    generate_excel_report,
    generate_pdf_report,
    generate_word_report,
)
from app.rule_engine import evaluate_scan, load_rules
from app.schemas import (
    AuditLogOut,
    OfficerActionRequest,
    RevalidateRequest,
    ScanDetailOut,
    ScanSummaryOut,
)

router = APIRouter(prefix="/api/scans", tags=["Scans"])


def _repeat_offender_brands(db: Session) -> set:
    rows = (
        db.query(Scan.brand, func.count(Scan.id))
        .filter(Scan.overall_status == "NON-COMPLIANT")
        .group_by(Scan.brand)
        .having(func.count(Scan.id) >= 2)
        .all()
    )
    return {r[0].lower() for r in rows if r[0]}


def _serialize_scan_detail(scan: Scan, repeat_brands: set) -> ScanDetailOut:
    logs_out = []
    for log in scan.audit_logs:
        logs_out.append(
            AuditLogOut(
                id=log.id,
                scan_id=log.scan_id,
                user_id=log.user_id,
                user_name=log.user.full_name if log.user else None,
                user_role=log.user.role if log.user else None,
                action=log.action,
                previous_status=log.previous_status,
                new_status=log.new_status,
                remarks=log.remarks,
                created_at=log.created_at,
            )
        )

    return ScanDetailOut(
        id=scan.id,
        inspector_id=scan.inspector_id,
        inspector_name=scan.inspector.full_name if scan.inspector else None,
        product_name=scan.product_name,
        brand=scan.brand,
        category=scan.category,
        batch_no=scan.batch_no,
        location_state=scan.location_state,
        real_pack_width_mm=scan.real_pack_width_mm,
        is_width_estimated=scan.is_width_estimated,
        notes=scan.notes,
        overall_status=scan.overall_status,
        compliance_score=scan.compliance_score,
        action_status=scan.action_status,
        action_remarks=scan.action_remarks,
        ocr_raw_summary=scan.ocr_raw_summary,
        font_size_analysis=scan.font_size_analysis,
        is_demo_seed=scan.is_demo_seed,
        is_repeat_offender=scan.brand.lower() in repeat_brands,
        created_at=scan.created_at,
        updated_at=scan.updated_at,
        images=scan.images,
        extracted_fields=scan.extracted_fields,
        violations=scan.violations,
        audit_logs=logs_out,
    )


def _load_scan_or_404(db: Session, scan_id: int) -> Scan:
    scan = (
        db.query(Scan)
        .options(
            joinedload(Scan.inspector),
            joinedload(Scan.images),
            joinedload(Scan.extracted_fields),
            joinedload(Scan.violations),
            joinedload(Scan.audit_logs).joinedload(AuditLog.user),
        )
        .filter(Scan.id == scan_id)
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    return scan


def _assert_scan_access(scan: Scan, current_user: User):
    if current_user.role == "inspector" and scan.inspector_id != current_user.id:
        raise HTTPException(status_code=403, detail="Inspectors can only access their own scans")


@router.post("", response_model=ScanDetailOut, status_code=status.HTTP_201_CREATED)
async def create_scan(
    product_name: str = Form(...),
    brand: str = Form(...),
    category: str = Form("other"),
    batch_no: Optional[str] = Form(None),
    location_state: str = Form(...),
    real_pack_width_mm: Optional[float] = Form(None),
    notes: Optional[str] = Form(None),
    panel_types: str = Form("[]"),
    principal_index: int = Form(0),
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["inspector", "admin"])),
):
    if not files:
        raise HTTPException(status_code=400, detail="At least one label image is required")

    try:
        parsed_panels = json.loads(panel_types) if panel_types else []
    except json.JSONDecodeError:
        parsed_panels = []

    if category not in {"food", "cosmetic", "electronics", "other"}:
        raise HTTPException(status_code=400, detail="Invalid category. Must be food, cosmetic, electronics, or other")

    saved_files = []
    for idx, upload in enumerate(files):
        ext = Path(upload.filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type '{ext}' for '{upload.filename}'. Allowed: jpg, jpeg, png, webp",
            )
        content = await upload.read()
        if len(content) > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=400,
                detail=f"File '{upload.filename}' exceeds 10 MB size limit",
            )
        if len(content) == 0:
            raise HTTPException(status_code=400, detail=f"File '{upload.filename}' is empty")

        unique_name = f"{uuid.uuid4().hex}{ext}"
        dest = UPLOAD_DIR / unique_name
        dest.write_bytes(content)

        panel = parsed_panels[idx] if idx < len(parsed_panels) else ("front" if idx == principal_index else "other")
        is_pdp = (idx == principal_index) or (panel == "front")
        saved_files.append(
            {
                "dest": dest,
                "original_filename": upload.filename or unique_name,
                "panel_type": panel,
                "is_pdp": is_pdp,
            }
        )

    is_width_estimated = real_pack_width_mm is None or real_pack_width_mm <= 0

    scan = Scan(
        inspector_id=current_user.id,
        product_name=product_name.strip(),
        brand=brand.strip(),
        category=category,
        batch_no=batch_no.strip() if batch_no else None,
        location_state=location_state.strip(),
        real_pack_width_mm=real_pack_width_mm if not is_width_estimated else None,
        is_width_estimated=is_width_estimated,
        notes=notes.strip() if notes else None,
        overall_status="NEEDS REVIEW",
        compliance_score=0,
        action_status="Pending",
    )
    db.add(scan)
    db.flush()

    image_ocr_records = []
    image_dicts_for_rules = []
    all_texts = []
    total_words = 0
    engines_used = set()

    for item in saved_files:
        ocr_res = run_ocr_on_image(item["dest"], UPLOAD_DIR)
        img_rec = ScanImage(
            scan_id=scan.id,
            file_path=str(item["dest"]),
            preprocessed_path=ocr_res.get("preprocessed_path"),
            original_filename=item["original_filename"],
            panel_type=item["panel_type"],
            is_principal_display_panel=item["is_pdp"],
            width_px=ocr_res.get("width_px"),
            height_px=ocr_res.get("height_px"),
            contrast_score=ocr_res.get("contrast_score"),
            ocr_lines={"lines": ocr_res.get("lines", []), "blocks": ocr_res.get("blocks", [])},
        )
        db.add(img_rec)
        db.flush()

        total_words += len(ocr_res.get("words", []))
        engines_used.add(ocr_res.get("ocr_engine", "easyocr"))
        if ocr_res.get("full_text"):
            all_texts.append(ocr_res["full_text"])

        image_ocr_records.append(
            {
                "image_id": img_rec.id,
                "panel_type": img_rec.panel_type,
                "is_principal_display_panel": img_rec.is_principal_display_panel,
                "width_px": img_rec.width_px,
                "contrast_score": img_rec.contrast_score,
                "lines": ocr_res.get("lines", []),
                "blocks": ocr_res.get("blocks", []),
                "full_text": ocr_res.get("full_text", ""),
            }
        )
        image_dicts_for_rules.append(
            {
                "id": img_rec.id,
                "panel_type": img_rec.panel_type,
                "is_principal_display_panel": img_rec.is_principal_display_panel,
                "width_px": img_rec.width_px,
                "contrast_score": img_rec.contrast_score,
            }
        )

    rules_data = load_rules()
    extracted = extract_fields_from_ocr(image_ocr_records, rules_data.get("config", {}))

    for f in extracted:
        db.add(
            ExtractedField(
                scan_id=scan.id,
                image_id=f.get("image_id"),
                field_name=f["field_name"],
                display_label=f["display_label"],
                extracted_value=f.get("extracted_value"),
                confidence=f.get("confidence", 0.0),
                bbox=f.get("bbox"),
                panel_type=f.get("panel_type"),
                needs_manual_verify=f.get("needs_manual_verify", False),
                is_manually_verified=False,
                extra_meta=f.get("extra_meta"),
            )
        )

    combined_text = "\n".join(all_texts)
    eval_res = evaluate_scan(
        fields=extracted,
        images=image_dicts_for_rules,
        all_ocr_text=combined_text,
        real_pack_width_mm=scan.real_pack_width_mm,
    )

    for v in eval_res["violations"]:
        db.add(
            Violation(
                scan_id=scan.id,
                image_id=v.get("image_id"),
                rule_id=v["rule_id"],
                rule_name=v["rule_name"],
                severity=v["severity"],
                legal_reference=v["legal_reference"],
                field_name=v.get("field_name"),
                explanation=v["explanation"],
                remediation=v.get("remediation"),
                bbox=v.get("bbox"),
            )
        )

    scan.overall_status = eval_res["overall_status"]
    scan.compliance_score = eval_res["compliance_score"]
    scan.font_size_analysis = eval_res["font_size_analysis"]
    scan.ocr_raw_summary = {
        "total_words": total_words,
        "engines": sorted(engines_used),
        "combined_text": combined_text,
    }

    db.add(
        AuditLog(
            scan_id=scan.id,
            user_id=current_user.id,
            action="SCAN_CREATED",
            previous_status=None,
            new_status=scan.overall_status,
            remarks=f"Scanned {len(saved_files)} image(s). Score: {scan.compliance_score}/100.",
        )
    )

    db.commit()
    full_scan = _load_scan_or_404(db, scan.id)
    return _serialize_scan_detail(full_scan, _repeat_offender_brands(db))


@router.get("", response_model=List[ScanSummaryOut])
def list_scans(
    product_name: Optional[str] = Query(None),
    brand: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    violation_type: Optional[str] = Query(None),
    inspector_id: Optional[int] = Query(None),
    action_status: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Scan).options(
        joinedload(Scan.inspector),
        joinedload(Scan.violations),
        joinedload(Scan.extracted_fields),
    )

    if current_user.role == "inspector":
        query = query.filter(Scan.inspector_id == current_user.id)
    elif inspector_id is not None:
        query = query.filter(Scan.inspector_id == inspector_id)

    if product_name:
        query = query.filter(Scan.product_name.ilike(f"%{product_name.strip()}%"))
    if brand:
        query = query.filter(Scan.brand.ilike(f"%{brand.strip()}%"))
    if category:
        query = query.filter(Scan.category == category.strip().lower())
    if status_filter:
        query = query.filter(Scan.overall_status == status_filter.strip().upper())
    if action_status:
        query = query.filter(Scan.action_status == action_status.strip())
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from)
            query = query.filter(Scan.created_at >= dt_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to)
            if dt_to.hour == 0 and dt_to.minute == 0:
                dt_to = dt_to.replace(hour=23, minute=59, second=59)
            query = query.filter(Scan.created_at <= dt_to)
        except ValueError:
            pass
    if violation_type:
        vt = violation_type.strip()
        query = query.join(Scan.violations).filter(
            or_(Violation.rule_id.ilike(f"%{vt}%"), Violation.rule_name.ilike(f"%{vt}%"))
        ).distinct()

    scans = query.order_by(Scan.created_at.desc()).offset(offset).limit(limit).all()
    repeat_brands = _repeat_offender_brands(db)

    results = []
    for s in scans:
        crit_cnt = sum(1 for v in s.violations if v.severity == "critical")
        mv_cnt = sum(1 for f in s.extracted_fields if f.needs_manual_verify and not f.is_manually_verified)
        results.append(
            ScanSummaryOut(
                id=s.id,
                inspector_id=s.inspector_id,
                inspector_name=s.inspector.full_name if s.inspector else None,
                product_name=s.product_name,
                brand=s.brand,
                category=s.category,
                batch_no=s.batch_no,
                location_state=s.location_state,
                real_pack_width_mm=s.real_pack_width_mm,
                is_width_estimated=s.is_width_estimated,
                overall_status=s.overall_status,
                compliance_score=s.compliance_score,
                action_status=s.action_status,
                violations_count=len(s.violations),
                critical_count=crit_cnt,
                needs_manual_verify_count=mv_cnt,
                is_repeat_offender=s.brand.lower() in repeat_brands,
                created_at=s.created_at,
                updated_at=s.updated_at,
            )
        )
    return results


@router.get("/{scan_id}", response_model=ScanDetailOut)
def get_scan(
    scan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    scan = _load_scan_or_404(db, scan_id)
    _assert_scan_access(scan, current_user)
    return _serialize_scan_detail(scan, _repeat_offender_brands(db))


@router.patch("/{scan_id}/revalidate", response_model=ScanDetailOut)
def revalidate_scan(
    scan_id: int,
    payload: RevalidateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["inspector", "admin"])),
):
    scan = _load_scan_or_404(db, scan_id)
    _assert_scan_access(scan, current_user)

    prev_status = scan.overall_status
    rules_data = load_rules()
    rules_cfg = rules_data.get("config", {})

    if payload.real_pack_width_mm is not None and payload.real_pack_width_mm > 0:
        scan.real_pack_width_mm = payload.real_pack_width_mm
        scan.is_width_estimated = False

    if payload.notes is not None:
        scan.notes = payload.notes

    edits_by_name = {item.field_name: item for item in payload.fields}
    updated_field_names = []

    for f in scan.extracted_fields:
        if f.field_name in edits_by_name:
            item = edits_by_name[f.field_name]
            f.edited_value = item.value.strip() if item.value is not None else None
            f.extra_meta = reparse_field_metadata(f.field_name, f.edited_value, f.extra_meta, rules_cfg)
            if item.mark_verified:
                f.is_manually_verified = True
                f.needs_manual_verify = False
            updated_field_names.append(f.field_name)

    fields_for_eval = [
        {
            "field_name": f.field_name,
            "display_label": f.display_label,
            "extracted_value": f.extracted_value,
            "edited_value": f.edited_value,
            "confidence": f.confidence,
            "bbox": f.bbox,
            "image_id": f.image_id,
            "panel_type": f.panel_type,
            "needs_manual_verify": f.needs_manual_verify,
            "is_manually_verified": f.is_manually_verified,
            "extra_meta": f.extra_meta,
        }
        for f in scan.extracted_fields
    ]

    images_for_eval = [
        {
            "id": img.id,
            "panel_type": img.panel_type,
            "is_principal_display_panel": img.is_principal_display_panel,
            "width_px": img.width_px,
            "contrast_score": img.contrast_score,
        }
        for img in scan.images
    ]

    combined_text = (scan.ocr_raw_summary or {}).get("combined_text", "")
    eval_res = evaluate_scan(
        fields=fields_for_eval,
        images=images_for_eval,
        all_ocr_text=combined_text,
        real_pack_width_mm=scan.real_pack_width_mm,
    )

    # Replace violations
    db.query(Violation).filter(Violation.scan_id == scan.id).delete()
    for v in eval_res["violations"]:
        db.add(
            Violation(
                scan_id=scan.id,
                image_id=v.get("image_id"),
                rule_id=v["rule_id"],
                rule_name=v["rule_name"],
                severity=v["severity"],
                legal_reference=v["legal_reference"],
                field_name=v.get("field_name"),
                explanation=v["explanation"],
                remediation=v.get("remediation"),
                bbox=v.get("bbox"),
            )
        )

    scan.overall_status = eval_res["overall_status"]
    scan.compliance_score = eval_res["compliance_score"]
    scan.font_size_analysis = eval_res["font_size_analysis"]
    scan.updated_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            scan_id=scan.id,
            user_id=current_user.id,
            action="REVALIDATED",
            previous_status=prev_status,
            new_status=scan.overall_status,
            remarks=f"Manually verified/edited fields: {', '.join(updated_field_names) or 'none'}. New score: {scan.compliance_score}/100.",
        )
    )

    db.commit()
    refreshed = _load_scan_or_404(db, scan.id)
    return _serialize_scan_detail(refreshed, _repeat_offender_brands(db))


@router.post("/{scan_id}/action", response_model=ScanDetailOut)
def take_officer_action(
    scan_id: int,
    payload: OfficerActionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["officer", "admin"])),
):
    scan = _load_scan_or_404(db, scan_id)
    prev_action = scan.action_status
    scan.action_status = payload.action_status
    scan.action_remarks = payload.remarks
    scan.updated_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            scan_id=scan.id,
            user_id=current_user.id,
            action="ACTION_STATUS_UPDATED",
            previous_status=prev_action,
            new_status=payload.action_status,
            remarks=payload.remarks or f"Action status updated to {payload.action_status}",
        )
    )

    db.commit()
    refreshed = _load_scan_or_404(db, scan.id)
    return _serialize_scan_detail(refreshed, _repeat_offender_brands(db))


@router.get("/{scan_id}/history")
def get_scan_history(
    scan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    scan = _load_scan_or_404(db, scan_id)
    _assert_scan_access(scan, current_user)

    query = db.query(Scan).options(joinedload(Scan.violations)).filter(
        or_(
            func.lower(Scan.brand) == scan.brand.lower(),
            func.lower(Scan.product_name) == scan.product_name.lower(),
        )
    )
    if current_user.role == "inspector":
        query = query.filter(Scan.inspector_id == current_user.id)

    related = query.order_by(Scan.created_at.desc()).limit(30).all()
    brand_non_compliant = sum(
        1 for s in related if s.brand.lower() == scan.brand.lower() and s.overall_status == "NON-COMPLIANT"
    )

    return {
        "brand": scan.brand,
        "product_name": scan.product_name,
        "total_brand_scans": sum(1 for s in related if s.brand.lower() == scan.brand.lower()),
        "brand_non_compliant_count": brand_non_compliant,
        "is_repeat_offender": brand_non_compliant >= 2,
        "history": [
            {
                "id": s.id,
                "product_name": s.product_name,
                "brand": s.brand,
                "location_state": s.location_state,
                "overall_status": s.overall_status,
                "compliance_score": s.compliance_score,
                "action_status": s.action_status,
                "violations_count": len(s.violations),
                "created_at": s.created_at,
                "is_current": s.id == scan.id,
            }
            for s in related
        ],
    }


@router.get("/{scan_id}/report/{fmt}")
def download_report(
    scan_id: int,
    fmt: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    scan = _load_scan_or_404(db, scan_id)
    _assert_scan_access(scan, current_user)

    fmt_lower = fmt.lower()
    if fmt_lower == "pdf":
        data = generate_pdf_report(scan)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="legalmetro_scan_{scan.id}.pdf"'},
        )
    if fmt_lower in ("xlsx", "excel"):
        data = generate_excel_report(scan)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="legalmetro_scan_{scan.id}.xlsx"'},
        )
    if fmt_lower in ("docx", "word"):
        data = generate_word_report(scan)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="legalmetro_scan_{scan.id}.docx"'},
        )
    raise HTTPException(status_code=400, detail="Format must be pdf, xlsx, or docx")


@router.get("/{scan_id}/notice/{fmt}")
def download_draft_notice(
    scan_id: int,
    fmt: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["officer", "admin"])),
):
    scan = _load_scan_or_404(db, scan_id)
    fmt_lower = fmt.lower()
    if fmt_lower == "pdf":
        data = generate_draft_notice_pdf(scan, current_user.full_name)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="draft_notice_scan_{scan.id}.pdf"'},
        )
    if fmt_lower in ("docx", "word"):
        data = generate_draft_notice_word(scan, current_user.full_name)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="draft_notice_scan_{scan.id}.docx"'},
        )
    raise HTTPException(status_code=400, detail="Notice format must be pdf or docx")


@router.get("/images/{image_id}/raw")
def get_raw_image(image_id: int, db: Session = Depends(get_db)):
    img = db.query(ScanImage).filter(ScanImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found")
    path = Path(img.file_path)
    if not path.exists():
        alt = UPLOAD_DIR / path.name
        if alt.exists():
            path = alt
        else:
            raise HTTPException(status_code=404, detail="Image file missing on disk")
    return FileResponse(path)


@router.get("/images/{image_id}/annotated")
def get_annotated_image(
    image_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    img = db.query(ScanImage).filter(ScanImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found")
    scan = _load_scan_or_404(db, img.scan_id)
    _assert_scan_access(scan, current_user)
    data = generate_annotated_image_bytes(img, scan)
    if data is None:
        raise HTTPException(status_code=404, detail="Image file missing")
    return Response(content=data, media_type="image/png")
