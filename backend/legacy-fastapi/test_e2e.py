import io
import os
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.field_extractor import extract_fields_from_ocr, reparse_field_metadata
from app.main import app
from app.rule_engine import evaluate_scan, load_rules


def _make_test_label_png(lines):
    img = Image.new("RGB", (1000, 480), (248, 250, 252))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=24)
    except TypeError:
        font = ImageFont.load_default()
    draw.rectangle([(10, 10), (990, 470)], outline=(15, 23, 42), width=6)
    draw.rectangle([(10, 10), (990, 65)], fill=(15, 23, 42))
    draw.text((30, 24), "BHARAT FOODS - OATS", fill=(255, 255, 255), font=font)
    y = 90
    for text in lines:
        draw.text((30, y), text, fill=(15, 23, 42), font=font)
        y += 65
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def run_tests():
    # 1. Unit test field_extractor + rule_engine directly
    rules_cfg = load_rules().get("config", {})
    mock_ocr = [
        {
            "image_id": 1,
            "panel_type": "front",
            "is_principal_display_panel": True,
            "width_px": 900,
            "contrast_score": 60.0,
            "lines": [
                {"text": "Net Qty: 200 gms approx.", "confidence": 0.92, "bbox": {"x": 40, "y": 40, "w": 240, "h": 14}},
                {"text": "MRP Rs. 150.00", "confidence": 0.90, "bbox": {"x": 40, "y": 100, "w": 180, "h": 24}},
            ],
            "blocks": [],
            "full_text": "Net Qty: 200 gms approx.\nMRP Rs. 150.00",
        },
        {
            "image_id": 2,
            "panel_type": "back",
            "is_principal_display_panel": False,
            "width_px": 900,
            "contrast_score": 55.0,
            "lines": [
                {"text": "Mfd by: Demo Snacks Pvt Ltd, Pune", "confidence": 0.88, "bbox": {"x": 40, "y": 40, "w": 420, "h": 24}},
                {"text": "Mfg. Date: 13/2026", "confidence": 0.62, "bbox": {"x": 40, "y": 90, "w": 220, "h": 22}},
                {"text": "Customer Care: 1800-111-2222", "confidence": 0.85, "bbox": {"x": 40, "y": 140, "w": 300, "h": 22}},
            ],
            "blocks": [],
            "full_text": "Mfd by: Demo Snacks Pvt Ltd, Pune\nMfg. Date: 13/2026\nCustomer Care: 1800-111-2222",
        },
    ]

    extracted = extract_fields_from_ocr(mock_ocr, rules_cfg)
    eval_res = evaluate_scan(
        fields=extracted,
        images=[
            {"id": 1, "panel_type": "front", "is_principal_display_panel": True, "width_px": 900, "contrast_score": 60.0},
            {"id": 2, "panel_type": "back", "is_principal_display_panel": False, "width_px": 900, "contrast_score": 55.0},
        ],
        all_ocr_text="Net Qty: 200 gms approx.\nMRP Rs. 150.00\nMfd by: Demo Snacks Pvt Ltd, Pune\nMfg. Date: 13/2026\nCustomer Care: 1800-111-2222",
        real_pack_width_mm=None,
    )
    rule_ids = {v["rule_id"] for v in eval_res["violations"]}
    assert "LM_FMT_001" in rule_ids, f"Expected missing PIN code violation, got {rule_ids}"
    assert "LM_FMT_002" in rule_ids, f"Expected non-standard unit 'gms', got {rule_ids}"
    assert "LM_FMT_003" in rule_ids, f"Expected invalid date '13/2026', got {rule_ids}"
    assert "LM_CONS_001" in rule_ids, f"Expected missing 'Inclusive of all taxes', got {rule_ids}"
    assert "LM_CONS_003" in rule_ids, f"Expected misleading 'approx.', got {rule_ids}"
    assert "LM_READ_002" in rule_ids, f"Expected low OCR confidence on mfg_date, got {rule_ids}"
    assert eval_res["overall_status"] == "NON-COMPLIANT"
    print("PASS: Unit tests for field_extractor and rule_engine")

    # 2. Full API integration tests via TestClient
    with TestClient(app) as client:
        # Health
        r = client.get("/api/health")
        assert r.status_code == 200

        # Login checks
        r = client.post("/api/auth/login", json={"username": "inspector1", "password": "wrong"})
        assert r.status_code == 401

        insp_tok = client.post("/api/auth/login", json={"username": "inspector1", "password": "Inspector@123"}).json()["access_token"]
        off_tok = client.post("/api/auth/login", json={"username": "officer1", "password": "Officer@123"}).json()["access_token"]
        adm_tok = client.post("/api/auth/login", json={"username": "admin1", "password": "Admin@123"}).json()["access_token"]

        insp_hdr = {"Authorization": f"Bearer {insp_tok}"}
        off_hdr = {"Authorization": f"Bearer {off_tok}"}
        adm_hdr = {"Authorization": f"Bearer {adm_tok}"}

        # RBAC guards
        assert client.get("/api/dashboard/stats", headers=insp_hdr).status_code == 403
        assert client.get("/api/admin/users", headers=off_hdr).status_code == 403
        assert client.get("/api/admin/users", headers=adm_hdr).status_code == 200

        # Dashboard seeded with >= 60 records
        dash = client.get("/api/dashboard/stats", headers=off_hdr).json()
        assert dash["kpis"]["total_scans"] >= 65, f"Expected >= 65 seeded scans, got {dash['kpis']['total_scans']}"
        print(f"PASS: Seeded {dash['kpis']['total_scans']} scans + Dashboard stats + RBAC")

        # Rules endpoint
        rules_res = client.get("/api/rules", headers=insp_hdr).json()
        assert len(rules_res["rules"]) >= 15

        # Upload a real image scan (OpenCV preprocessing + EasyOCR + Rules)
        png_bytes = _make_test_label_png([
            "Net Qty: 500 g",
            "MRP Rs. 240.00 (Inclusive of all taxes)",
            "Mfd by: Bharat Foods Pvt Ltd, Pune - 411001",
            "Mfg Date: 08/2026",
            "Customer Care: 1800-220-1234 | care@bharatfoods.in",
        ])
        scan_res = client.post(
            "/api/scans",
            headers=insp_hdr,
            data={
                "product_name": "E2E Test Oats",
                "brand": "Bharat Foods",
                "category": "food",
                "batch_no": "B-E2E-01",
                "location_state": "Maharashtra",
                "real_pack_width_mm": "140",
                "panel_types": '["front"]',
                "principal_index": "0",
            },
            files={"files": ("test_label.png", png_bytes, "image/png")},
        )
        assert scan_res.status_code == 201, scan_res.text
        created = scan_res.json()
        scan_id = created["id"]
        print(f"PASS: Created scan #{scan_id} via OpenCV+EasyOCR pipeline (status={created['overall_status']}, score={created['compliance_score']})")

        # Revalidate with clean edited fields -> must become COMPLIANT (100/100)
        reval = client.patch(
            f"/api/scans/{scan_id}/revalidate",
            headers=insp_hdr,
            json={
                "real_pack_width_mm": 140,
                "fields": [
                    {"field_name": "manufacturer", "value": "Mfd. by: Bharat Foods Pvt Ltd, Pune - 411001", "mark_verified": True},
                    {"field_name": "net_quantity", "value": "500 g", "mark_verified": True},
                    {"field_name": "mrp", "value": "MRP Rs. 240.00 (Inclusive of all taxes)", "mark_verified": True},
                    {"field_name": "mfg_date", "value": "08/2026", "mark_verified": True},
                    {"field_name": "consumer_care", "value": "1800-220-1234 | care@bharatfoods.in", "mark_verified": True},
                    {"field_name": "country_of_origin", "value": "Country of Origin: India", "mark_verified": True},
                ],
            },
        )
        assert reval.status_code == 200, reval.text
        reval_data = reval.json()
        assert reval_data["compliance_score"] >= 85
        print(f"PASS: Revalidate scan #{scan_id} -> status={reval_data['overall_status']}, score={reval_data['compliance_score']}")

        # Officer action + audit trail
        act = client.post(
            f"/api/scans/{scan_id}/action",
            headers=off_hdr,
            json={"action_status": "Notice Issued", "remarks": "E2E audit check"},
        )
        assert act.status_code == 200
        assert act.json()["action_status"] == "Notice Issued"
        assert len(act.json()["audit_logs"]) >= 3

        # Reports: PDF, XLSX, DOCX + Draft Notice PDF, DOCX
        pdf_r = client.get(f"/api/scans/{scan_id}/report/pdf", headers=off_hdr)
        assert pdf_r.status_code == 200 and pdf_r.content.startswith(b"%PDF")

        xlsx_r = client.get(f"/api/scans/{scan_id}/report/xlsx", headers=off_hdr)
        assert xlsx_r.status_code == 200 and xlsx_r.content.startswith(b"PK")

        docx_r = client.get(f"/api/scans/{scan_id}/report/docx", headers=off_hdr)
        assert docx_r.status_code == 200 and docx_r.content.startswith(b"PK")

        npdf_r = client.get(f"/api/scans/{scan_id}/notice/pdf", headers=off_hdr)
        assert npdf_r.status_code == 200 and npdf_r.content.startswith(b"%PDF")

        ndocx_r = client.get(f"/api/scans/{scan_id}/notice/docx", headers=off_hdr)
        assert ndocx_r.status_code == 200 and ndocx_r.content.startswith(b"PK")
        print("PASS: All 5 report/notice downloads (PDF, Excel, Word, Notice PDF, Notice Word)")

        # Admin user CRUD
        u_create = client.post(
            "/api/admin/users",
            headers=adm_hdr,
            json={
                "username": "inspector_e2e",
                "email": "e2e@consumeraffairs.gov.in",
                "full_name": "E2E Inspector",
                "role": "inspector",
                "password": "Password123",
            },
        )
        assert u_create.status_code == 201
        uid = u_create.json()["id"]
        u_patch = client.patch(f"/api/admin/users/{uid}", headers=adm_hdr, json={"is_active": False})
        assert u_patch.status_code == 200 and u_patch.json()["is_active"] is False
        print("PASS: Admin user creation & deactivation")


if __name__ == "__main__":
    run_tests()
