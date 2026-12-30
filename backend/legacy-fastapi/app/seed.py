import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import UPLOAD_DIR
from app.field_extractor import FIELD_DISPLAY_LABELS
from app.models import AuditLog, ExtractedField, Scan, ScanImage, User, Violation
from app.rule_engine import load_rules

DEMO_USERS = [
    {
        "username": "inspector1",
        "email": "inspector1@consumeraffairs.gov.in",
        "full_name": "Rajesh Kumar (Field Inspector)",
        "role": "inspector",
        "department": "Legal Metrology Field Unit — Delhi NCR",
        "password": "Inspector@123",
    },
    {
        "username": "officer1",
        "email": "officer1@consumeraffairs.gov.in",
        "full_name": "Priya Sharma (Enforcement Officer)",
        "role": "officer",
        "department": "Controller of Legal Metrology — HQ",
        "password": "Officer@123",
    },
    {
        "username": "admin1",
        "email": "admin1@consumeraffairs.gov.in",
        "full_name": "Dr. Vikram Patel (System Admin)",
        "role": "admin",
        "department": "Dept. of Consumer Affairs — IT & Compliance",
        "password": "Admin@123",
    },
]

STATES = [
    "Maharashtra",
    "Delhi",
    "Karnataka",
    "Tamil Nadu",
    "Gujarat",
    "Uttar Pradesh",
    "West Bengal",
    "Rajasthan",
    "Telangana",
    "Kerala",
]

CATALOG = [
    # Repeat-offender / mixed brands
    ("Masala Roasted Peanuts", "QuickBite Foods", "food"),
    ("Crunchy Aloo Bhujia", "QuickBite Foods", "food"),
    ("Herbal Face Wash Gel", "GlowAura Cosmetics", "cosmetic"),
    ("Vitamin C Night Serum", "GlowAura Cosmetics", "cosmetic"),
    ("USB-C Fast Wall Adapter 25W", "VoltEdge Electronics", "electronics"),
    ("Wireless Bluetooth Earbuds", "VoltEdge Electronics", "electronics"),
    ("Cold Pressed Mustard Oil", "DesiSpice Agro", "food"),
    ("Premium Garam Masala", "DesiSpice Agro", "food"),
    # Mostly compliant brands
    ("Organic Basmati Rice", "PureHarvest Organics", "food"),
    ("Whole Wheat Chakki Atta", "PureHarvest Organics", "food"),
    ("Aloe Vera Moisturizing Cream", "VedaCare Herbals", "cosmetic"),
    ("Neem Purifying Soap", "VedaCare Herbals", "cosmetic"),
    ("LED Smart Bulb 9W", "BharatTech Appliances", "electronics"),
    ("Extension Surge Strip 4-Socket", "BharatTech Appliances", "electronics"),
    ("Pure Cow Ghee", "NaturaFresh Dairy", "food"),
    ("Microfiber Cleaning Cloth Pack", "HomeEase Utilities", "other"),
    ("Stainless Steel Insulated Flask", "HomeEase Utilities", "other"),
    ("Imported Belgian Dark Chocolate", "ChocoLuxe Imports", "food"),
]


def _create_synthetic_label_image(
    filename: str,
    product_name: str,
    brand: str,
    lines_with_boxes: List[Dict],
    low_contrast: bool = False,
) -> Path:
    """Create a realistic packaged commodity label PNG so seeded scans have real images and aligned bboxes."""
    dest = UPLOAD_DIR / filename
    w, h = 800, 560
    bg_color = (232, 232, 232) if low_contrast else (248, 250, 252)
    fg_color = (165, 165, 165) if low_contrast else (15, 23, 42)
    accent_color = (150, 150, 150) if low_contrast else (30, 58, 138)

    img = Image.new("RGB", (w, h), bg_color)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=16)
    except TypeError:
        font = ImageFont.load_default()

    # Outer package border and header banner
    draw.rectangle([(18, 18), (w - 18, h - 18)], outline=accent_color, width=3)
    draw.rectangle([(18, 18), (w - 18, 88)], fill=accent_color)
    draw.text((36, 36), f"{brand.upper()} — {product_name}", fill=(255, 255, 255), font=font)
    draw.text((36, 60), "PRINCIPAL DISPLAY & MANDATORY DECLARATIONS PANEL", fill=(219, 234, 254), font=font)

    for item in lines_with_boxes:
        bx = item["bbox"]
        draw.rectangle(
            [(bx["x"] - 6, bx["y"] - 4), (bx["x"] + bx["w"] + 6, bx["y"] + bx["h"] + 4)],
            outline=(203, 213, 225),
            width=1,
        )
        draw.text((bx["x"], bx["y"] + 4), item["text"], fill=fg_color, font=font)

    img.save(dest, format="PNG")
    return dest


def seed_database(db: Session):
    """Seed one demo user per role and 65 realistic inspection records if database is empty."""
    users_by_role: Dict[str, User] = {}
    for u_data in DEMO_USERS:
        existing = db.query(User).filter(User.username == u_data["username"]).first()
        if not existing:
            user = User(
                username=u_data["username"],
                email=u_data["email"],
                full_name=u_data["full_name"],
                role=u_data["role"],
                department=u_data["department"],
                hashed_password=hash_password(u_data["password"]),
                is_active=True,
            )
            db.add(user)
            db.flush()
            users_by_role[u_data["role"]] = user
        else:
            users_by_role[u_data["role"]] = existing

    db.commit()

    existing_scans = db.query(Scan).count()
    if existing_scans > 0:
        return

    rules_data = load_rules()
    rules_by_id = {r["id"]: r for r in rules_data.get("rules", [])}

    rng = random.Random(2011)
    now = datetime.now(timezone.utc)
    inspector = users_by_role["inspector"]
    officer = users_by_role["officer"]

    # Create 4 reusable synthetic label images so disk stays clean and every scan has a crisp image
    label_templates = {
        "COMPLIANT": _create_synthetic_label_image(
            "demo_label_compliant.png",
            "Sample Packaged Commodity",
            "PureHarvest / VedaCare",
            [
                {"text": "Net Qty: 500 g", "bbox": {"x": 44, "y": 115, "w": 220, "h": 34}},
                {"text": "MRP Rs. 180.00 (Inclusive of all taxes)", "bbox": {"x": 44, "y": 168, "w": 390, "h": 30}},
                {"text": "Mfg. Date: 08/2026 | Batch: B-402", "bbox": {"x": 44, "y": 220, "w": 320, "h": 28}},
                {"text": "Mfd. by: PureHarvest Foods Pvt Ltd, Plot 14, Pune - 411001", "bbox": {"x": 44, "y": 274, "w": 560, "h": 30}},
                {"text": "Customer Care: 1800-220-4500 | care@pureharvest.in", "bbox": {"x": 44, "y": 330, "w": 520, "h": 28}},
                {"text": "Country of Origin: India", "bbox": {"x": 44, "y": 384, "w": 260, "h": 26}},
            ],
            low_contrast=False,
        ),
        "NON-COMPLIANT": _create_synthetic_label_image(
            "demo_label_non_compliant.png",
            "Non-Compliant Sample Pack",
            "QuickBite / GlowAura",
            [
                {"text": "Net Wt: 200 gms approx.", "bbox": {"x": 44, "y": 115, "w": 240, "h": 14}},
                {"text": "MRP Rs. 249.00", "bbox": {"x": 44, "y": 168, "w": 200, "h": 26}},
                {"text": "Pkd: 13/2026", "bbox": {"x": 44, "y": 220, "w": 180, "h": 24}},
                {"text": "Packed by: QuickBite Enterprises, Industrial Estate, Mumbai", "bbox": {"x": 44, "y": 274, "w": 540, "h": 28}},
            ],
            low_contrast=False,
        ),
        "NEEDS REVIEW": _create_synthetic_label_image(
            "demo_label_needs_review.png",
            "Low Contrast / Manual Review Pack",
            "DesiSpice / HomeEase",
            [
                {"text": "Net Qty: 250 g", "bbox": {"x": 44, "y": 115, "w": 200, "h": 28}},
                {"text": "MRP ₹ 125.00 (Incl. of all taxes)", "bbox": {"x": 44, "y": 168, "w": 360, "h": 28}},
                {"text": "Mfg: Sep 2026", "bbox": {"x": 44, "y": 220, "w": 190, "h": 26}},
                {"text": "Mfd. by: DesiSpice Agro Ltd, Jaipur - 302001", "bbox": {"x": 44, "y": 274, "w": 490, "h": 28}},
                {"text": "Customer Care: care@desispice.in", "bbox": {"x": 44, "y": 330, "w": 340, "h": 26}},
            ],
            low_contrast=True,
        ),
    }

    violation_scenarios = [
        ["LM_CONS_001", "LM_FMT_001"],
        ["LM_PRES_005", "LM_FMT_002", "LM_CONS_003"],
        ["LM_PRES_003", "LM_PRES_004"],
        ["LM_CONS_001", "LM_READ_001", "LM_PLACE_001"],
        ["LM_CONS_002", "LM_FMT_001"],
        ["LM_PRES_006", "LM_FMT_003"],
        ["LM_PRES_001", "LM_CONS_001"],
    ]

    action_statuses_nc = ["Pending", "Warning Issued", "Notice Issued", "Fine Imposed", "Resolved"]

    for i in range(65):
        product_name, brand, category = CATALOG[i % len(CATALOG)]
        state = STATES[(i * 3 + rng.randint(0, 2)) % len(STATES)]
        days_ago = rng.randint(1, 175)
        created_at = now - timedelta(days=days_ago, hours=rng.randint(1, 20))

        # Make certain brands repeat offenders realistically
        is_offender_brand = brand in {"QuickBite Foods", "GlowAura Cosmetics", "VoltEdge Electronics", "DesiSpice Agro"}
        roll = rng.random()
        if is_offender_brand:
            if roll < 0.65:
                status = "NON-COMPLIANT"
            elif roll < 0.85:
                status = "NEEDS REVIEW"
            else:
                status = "COMPLIANT"
        else:
            if roll < 0.62:
                status = "COMPLIANT"
            elif roll < 0.82:
                status = "NEEDS REVIEW"
            else:
                status = "NON-COMPLIANT"

        chosen_rule_ids: List[str] = []
        if status == "NON-COMPLIANT":
            chosen_rule_ids = list(violation_scenarios[i % len(violation_scenarios)])
            if "Imports" in brand and "LM_PRES_006" not in chosen_rule_ids:
                chosen_rule_ids.append("LM_PRES_006")
        elif status == "NEEDS REVIEW":
            chosen_rule_ids = ["LM_READ_002"] if i % 2 == 0 else ["LM_READ_002", "LM_READ_003"]

        score = 100
        for rid in chosen_rule_ids:
            sev = rules_by_id.get(rid, {}).get("severity", "minor")
            score -= 25 if sev == "critical" else (15 if sev == "major" else 5)
        score = max(0, score)

        action_status = "Resolved" if status == "COMPLIANT" else action_statuses_nc[i % len(action_statuses_nc)]
        action_remarks = (
            f"Enforcement action '{action_status}' logged by Compliance Division."
            if action_status != "Pending"
            else None
        )

        scan = Scan(
            inspector_id=inspector.id,
            product_name=product_name,
            brand=brand,
            category=category,
            batch_no=f"B{2026}{100 + i}",
            location_state=state,
            real_pack_width_mm=120.0 if i % 3 != 0 else None,
            is_width_estimated=(i % 3 == 0),
            notes="Routine market surveillance inspection under Legal Metrology (PC) Rules, 2011.",
            overall_status=status,
            compliance_score=score,
            action_status=action_status,
            action_remarks=action_remarks,
            font_size_analysis={
                "measured_height_px": 14 if "LM_READ_001" in chosen_rule_ids else 30,
                "image_width_px": 800,
                "estimated_height_mm": 1.35 if "LM_READ_001" in chosen_rule_ids else 4.5,
                "min_required_mm": 2.0,
                "pack_width_mm_used": 120.0,
                "is_width_estimated": (i % 3 == 0),
                "pack_size_label": "Medium Pack (51g/ml to 200g/ml)",
                "passed": "LM_READ_001" not in chosen_rule_ids,
            },
            ocr_raw_summary={"total_words": 28, "engines": ["easyocr"], "combined_text": f"{brand} {product_name}"},
            is_demo_seed=True,
            created_at=created_at,
            updated_at=created_at,
        )
        db.add(scan)
        db.flush()

        tpl_path = label_templates[status]
        img_rec = ScanImage(
            scan_id=scan.id,
            file_path=str(tpl_path),
            preprocessed_path=str(tpl_path),
            original_filename=tpl_path.name,
            panel_type="front",
            is_principal_display_panel=True,
            width_px=800,
            height_px=560,
            contrast_score=28.4 if "LM_READ_003" in chosen_rule_ids else 64.2,
            ocr_lines={"lines": [], "blocks": []},
            created_at=created_at,
        )
        db.add(img_rec)
        db.flush()

        # Populate extracted fields
        low_conf = 0.58 if status == "NEEDS REVIEW" else 0.91
        fields_payload = [
            (
                "manufacturer",
                None if "LM_PRES_001" in chosen_rule_ids else (
                    f"Mfd. by: {brand} Pvt Ltd, Industrial Area, {state}"
                    if "LM_FMT_001" in chosen_rule_ids
                    else f"Mfd. by: {brand} Pvt Ltd, Plot 22, {state} - 400001"
                ),
                0.89,
                {"x": 44, "y": 274, "w": 540, "h": 28},
                {"has_pin_code": "LM_FMT_001" not in chosen_rule_ids},
            ),
            (
                "net_quantity",
                "200 gms" if "LM_FMT_002" in chosen_rule_ids else "250 g",
                low_conf,
                {"x": 44, "y": 115, "w": 220, "h": 28},
                {"numeric_value": 250, "unit_normalized": "g", "is_standard_unit": "LM_FMT_002" not in chosen_rule_ids, "is_pdp": "LM_PLACE_001" not in chosen_rule_ids},
            ),
            (
                "mrp",
                None if "LM_PRES_003" in chosen_rule_ids else (
                    "MRP Rs. 249.00" if "LM_CONS_001" in chosen_rule_ids else "MRP ₹ 180.00 (Inclusive of all taxes)"
                ),
                0.92,
                {"x": 44, "y": 168, "w": 360, "h": 28},
                {"has_inclusive_taxes": "LM_CONS_001" not in chosen_rule_ids, "all_mrps": [180.0, 210.0] if "LM_CONS_002" in chosen_rule_ids else [180.0], "is_pdp": True},
            ),
            (
                "mfg_date",
                None if "LM_PRES_004" in chosen_rule_ids else (
                    "Pkd: 13/2026" if "LM_FMT_003" in chosen_rule_ids else "Mfg: 08/2026"
                ),
                low_conf if i % 2 == 0 else 0.88,
                {"x": 44, "y": 220, "w": 240, "h": 26},
                {"is_valid_date": "LM_FMT_003" not in chosen_rule_ids},
            ),
            (
                "consumer_care",
                None if "LM_PRES_005" in chosen_rule_ids else "Customer Care: 1800-220-4500 | care@brand.in",
                0.86,
                {"x": 44, "y": 330, "w": 480, "h": 26},
                {"has_phone": True, "has_email": True},
            ),
            (
                "country_of_origin",
                None if "LM_PRES_006" in chosen_rule_ids else "Country of Origin: India",
                0.90,
                {"x": 44, "y": 384, "w": 260, "h": 26},
                {"is_imported": "Imports" in brand, "country": "India"},
            ),
        ]

        for fname, val, conf, bbox, meta in fields_payload:
            db.add(
                ExtractedField(
                    scan_id=scan.id,
                    image_id=img_rec.id,
                    field_name=fname,
                    display_label=FIELD_DISPLAY_LABELS[fname],
                    extracted_value=val,
                    confidence=conf,
                    bbox=bbox,
                    panel_type="back" if (fname == "net_quantity" and "LM_PLACE_001" in chosen_rule_ids) else "front",
                    needs_manual_verify=(val is None or conf < 0.70),
                    is_manually_verified=False,
                    extra_meta=meta,
                )
            )

        for rid in chosen_rule_ids:
            rule = rules_by_id.get(rid)
            if rule:
                db.add(
                    Violation(
                        scan_id=scan.id,
                        image_id=img_rec.id,
                        rule_id=rule["id"],
                        rule_name=rule["name"],
                        severity=rule["severity"],
                        legal_reference=rule["legal_reference"],
                        field_name=rule.get("field"),
                        explanation=rule["description"],
                        remediation=rule.get("remediation"),
                    )
                )

        db.add(
            AuditLog(
                scan_id=scan.id,
                user_id=inspector.id,
                action="SCAN_CREATED",
                previous_status=None,
                new_status=status,
                remarks=f"Automated compliance inspection recorded ({score}/100).",
                created_at=created_at,
            )
        )
        if status == "NON-COMPLIANT" and action_status != "Pending":
            db.add(
                AuditLog(
                    scan_id=scan.id,
                    user_id=officer.id,
                    action="ACTION_STATUS_UPDATED",
                    previous_status="Pending",
                    new_status=action_status,
                    remarks=action_remarks,
                    created_at=created_at + timedelta(hours=3),
                )
            )

    db.commit()
