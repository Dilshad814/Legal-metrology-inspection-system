import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import RULES_PATH

_CACHED_RULES: Optional[Dict[str, Any]] = None


def load_rules(force_reload: bool = False) -> Dict[str, Any]:
    """Load compliance rules and thresholds exclusively from rules.json."""
    global _CACHED_RULES
    if _CACHED_RULES is None or force_reload:
        with open(RULES_PATH, "r", encoding="utf-8") as f:
            _CACHED_RULES = json.load(f)
    return _CACHED_RULES


def _effective_value(field: Dict[str, Any]) -> Optional[str]:
    edited = field.get("edited_value")
    if edited is not None:
        return edited.strip() or None
    val = field.get("extracted_value")
    return val.strip() if isinstance(val, str) and val.strip() else None


def _compute_font_size_analysis(
    net_qty_field: Optional[Dict[str, Any]],
    images: List[Dict[str, Any]],
    real_pack_width_mm: Optional[float],
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Convert net quantity bbox height from pixels to mm and compare against configurable thresholds."""
    default_width = float(config.get("default_pack_width_mm", 120.0))
    is_estimated = real_pack_width_mm is None or real_pack_width_mm <= 0
    pack_width_mm = float(real_pack_width_mm) if not is_estimated else default_width

    thresholds_cfg = config.get("font_size_thresholds", {})
    min_required_mm = float(thresholds_cfg.get("default_min_height_mm", 2.0))
    pack_size_label = "Standard Pack"

    if not net_qty_field or not _effective_value(net_qty_field):
        return {
            "measured_height_px": None,
            "estimated_height_mm": None,
            "min_required_mm": min_required_mm,
            "pack_width_mm_used": pack_width_mm,
            "is_width_estimated": is_estimated,
            "estimation_note": config.get("default_pack_width_note") if is_estimated else "Measured using user-provided real pack width.",
            "pack_size_label": pack_size_label,
            "passed": None,
        }

    meta = net_qty_field.get("extra_meta") or {}
    bbox = net_qty_field.get("bbox") or {}
    height_px = meta.get("bbox_height_px") or bbox.get("h")

    # Find matching image width in pixels
    image_width_px = meta.get("image_width_px")
    if not image_width_px and net_qty_field.get("image_id"):
        for img in images:
            if img.get("id") == net_qty_field.get("image_id"):
                image_width_px = img.get("width_px")
                break
    if not image_width_px and images:
        image_width_px = images[0].get("width_px")

    # Determine required min height based on net quantity pack size
    num_val = meta.get("numeric_value")
    unit = (meta.get("unit_normalized") or "").lower()
    if unit in ("kg", "l") and num_val is not None:
        qty_in_g_ml = float(num_val) * 1000.0
    elif unit in ("g", "ml") and num_val is not None:
        qty_in_g_ml = float(num_val)
    else:
        qty_in_g_ml = None

    if unit == "pcs":
        min_required_mm = float(thresholds_cfg.get("pcs_min_height_mm", min_required_mm))
        pack_size_label = "Count-based Pack (pcs)"
    elif qty_in_g_ml is not None:
        for tier in thresholds_cfg.get("by_pack_size", []):
            if qty_in_g_ml <= float(tier["max_qty_g_or_ml"]):
                min_required_mm = float(tier["min_height_mm"])
                pack_size_label = tier.get("label", pack_size_label)
                break

    estimated_height_mm = None
    passed = None
    if height_px and image_width_px and image_width_px > 0:
        mm_per_px = pack_width_mm / float(image_width_px)
        estimated_height_mm = round(float(height_px) * mm_per_px, 2)
        passed = estimated_height_mm >= min_required_mm

    return {
        "measured_height_px": height_px,
        "image_width_px": image_width_px,
        "estimated_height_mm": estimated_height_mm,
        "min_required_mm": min_required_mm,
        "pack_width_mm_used": pack_width_mm,
        "is_width_estimated": is_estimated,
        "estimation_note": config.get("default_pack_width_note") if is_estimated else "Measured using user-provided real pack width.",
        "pack_size_label": pack_size_label,
        "passed": passed,
    }


def evaluate_scan(
    fields: List[Dict[str, Any]],
    images: List[Dict[str, Any]],
    all_ocr_text: str,
    real_pack_width_mm: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Evaluate extracted fields and image metrics solely using rules.json.
    Returns violations, font_size_analysis, compliance_score, and overall_status.
    """
    rules_data = load_rules()
    config = rules_data.get("config", {})
    rules = rules_data.get("rules", [])

    field_map = {f["field_name"]: f for f in fields}
    low_conf_threshold = float(config.get("low_confidence_threshold", 0.70))
    low_contrast_threshold = float(config.get("low_contrast_threshold", 35.0))
    standard_units = set(config.get("standard_si_units", ["g", "kg", "ml", "l", "pcs"]))
    misleading_phrases = config.get("misleading_phrases", [])
    imported_keywords = config.get("imported_keywords", [])

    font_analysis = _compute_font_size_analysis(
        field_map.get("net_quantity"),
        images,
        real_pack_width_mm,
        config,
    )

    has_pdp_image = any(img.get("is_principal_display_panel") for img in images)
    all_text_lower = (all_ocr_text or "").lower()
    is_imported_product = any(kw.lower() in all_text_lower for kw in imported_keywords)
    origin_meta = (field_map.get("country_of_origin") or {}).get("extra_meta") or {}
    if origin_meta.get("is_imported"):
        is_imported_product = True

    violations: List[Dict[str, Any]] = []

    for rule in rules:
        check_type = rule.get("check_type")
        target_field_name = rule.get("field")
        field = field_map.get(target_field_name) if target_field_name else None
        val = _effective_value(field) if field else None
        meta = (field or {}).get("extra_meta") or {}

        violated = False
        explanation = rule.get("description", "")
        v_image_id = field.get("image_id") if field else None
        v_bbox = field.get("bbox") if field else None

        if check_type == "required":
            if not val:
                violated = True
                explanation = f"{rule['description']} (Declaration '{target_field_name}' was not detected on any panel.)"

        elif check_type == "conditional_required_imported":
            if is_imported_product and not val:
                violated = True
                explanation = f"{rule['description']} (Import indicators were found, but Country of Origin is missing.)"

        elif check_type == "pin_code_regex":
            if val:
                pattern = rule.get("pattern", r"\b[1-9][0-9]{5}\b")
                if not re.search(pattern, val):
                    violated = True
                    explanation = f"{rule['description']} (Extracted address: '{val}' lacks a 6-digit PIN code.)"

        elif check_type == "standard_unit":
            if val:
                unit_raw = (meta.get("unit_raw") or "").lower().rstrip(".")
                is_std = meta.get("is_standard_unit")
                if unit_raw and (unit_raw not in standard_units or is_std is False):
                    violated = True
                    explanation = f"{rule['description']} (Found non-standard unit '{unit_raw}' in '{val}'.)"
                elif not meta.get("numeric_value"):
                    violated = True
                    explanation = f"{rule['description']} (Could not parse valid numeric quantity and SI unit from '{val}'.)"

        elif check_type == "date_validity":
            if val:
                if not meta.get("is_valid_date"):
                    violated = True
                    explanation = f"{rule['description']} (Extracted date '{val}' is incomplete or invalid.)"

        elif check_type == "consumer_care_contact":
            if val:
                has_phone = bool(meta.get("has_phone"))
                has_email = bool(meta.get("has_email"))
                if not (has_phone and has_email):
                    missing = []
                    if not has_phone:
                        missing.append("telephone number")
                    if not has_email:
                        missing.append("email address")
                    violated = True
                    explanation = f"{rule['description']} (Missing: {', '.join(missing)}.)"

        elif check_type == "mrp_inclusive_taxes":
            if val:
                pattern = rule.get("pattern", r"(?i)(incl\.?|inclusive)\s*(of)?\s*all\s*tax(es)?")
                if not meta.get("has_inclusive_taxes") and not re.search(pattern, val):
                    violated = True
                    explanation = f"{rule['description']} (MRP '{val}' does not state 'Inclusive of all taxes'.)"

        elif check_type == "conflicting_mrp":
            all_mrps = meta.get("all_mrps") or []
            unique_mrps = sorted({round(float(x), 2) for x in all_mrps if x is not None})
            if len(unique_mrps) > 1:
                violated = True
                explanation = f"{rule['description']} (Conflicting MRP values detected: {', '.join(f'₹{m:.2f}' for m in unique_mrps)}.)"

        elif check_type == "misleading_phrases":
            # Search across OCR text AND edited field values
            combined_texts = [all_ocr_text or ""] + [
                _effective_value(f) or "" for f in fields
            ]
            combined_lower = "\n".join(combined_texts).lower()
            found_phrases = [p for p in misleading_phrases if re.search(rf"\b{re.escape(p.lower())}\b", combined_lower)]
            if found_phrases:
                violated = True
                explanation = f"{rule['description']} (Detected prohibited/qualifying phrase(s): {', '.join(found_phrases)}.)"

        elif check_type == "pdp_placement":
            if val and has_pdp_image:
                panel_type = (field.get("panel_type") or "").lower()
                is_pdp_field = bool(meta.get("is_pdp")) or panel_type == "front"
                # Only flag placement when the declaration was localized on a non-front panel
                if panel_type and not is_pdp_field:
                    violated = True
                    explanation = (
                        f"{rule['description']} (Currently detected on '{panel_type}' panel "
                        "instead of the Principal Display Panel.)"
                    )

        elif check_type == "font_height":
            if val and font_analysis.get("passed") is False:
                est_mm = font_analysis.get("estimated_height_mm")
                req_mm = font_analysis.get("min_required_mm")
                est_flag = " [ESTIMATE - pack width assumed 120mm]" if font_analysis.get("is_width_estimated") else ""
                violated = True
                explanation = (
                    f"{rule['description']} (Measured height {est_mm} mm < required {req_mm} mm "
                    f"for {font_analysis.get('pack_size_label')}.{est_flag})"
                )

        elif check_type == "low_ocr_confidence":
            low_fields = [
                f["display_label"]
                for f in fields
                if _effective_value(f)
                and not f.get("is_manually_verified")
                and float(f.get("confidence", 0.0)) < low_conf_threshold
            ]
            if low_fields:
                violated = True
                explanation = (
                    f"{rule['description']} (Low-confidence fields below {low_conf_threshold:.2f}: "
                    f"{', '.join(low_fields)}.)"
                )

        elif check_type == "low_contrast":
            low_contrast_imgs = [
                img for img in images
                if img.get("contrast_score") is not None and float(img["contrast_score"]) < low_contrast_threshold
            ]
            if low_contrast_imgs:
                violated = True
                scores_txt = ", ".join(
                    f"{img.get('panel_type', 'image')} ({img.get('contrast_score')})"
                    for img in low_contrast_imgs
                )
                v_image_id = low_contrast_imgs[0].get("id")
                explanation = (
                    f"{rule['description']} (Contrast score below {low_contrast_threshold}: {scores_txt}.)"
                )

        if violated:
            violations.append(
                {
                    "rule_id": rule["id"],
                    "rule_name": rule["name"],
                    "severity": rule["severity"],
                    "legal_reference": rule["legal_reference"],
                    "field_name": target_field_name,
                    "explanation": explanation,
                    "remediation": rule.get("remediation"),
                    "image_id": v_image_id,
                    "bbox": v_bbox,
                }
            )

    # Compute compliance score from rules.json config
    scoring_cfg = config.get("scoring", {})
    score = int(scoring_cfg.get("base_score", 100))
    deductions = scoring_cfg.get("deductions", {"critical": 25, "major": 15, "minor": 5})
    min_score = int(scoring_cfg.get("min_score", 0))

    for v in violations:
        score -= int(deductions.get(v["severity"], 5))
    score = max(min_score, min(100, score))

    has_critical_or_major = any(v["severity"] in ("critical", "major") for v in violations)
    needs_manual = any(
        (not f.get("is_manually_verified"))
        and (
            not _effective_value(f)
            or float(f.get("confidence", 0.0)) < low_conf_threshold
        )
        for f in fields
        if f.get("field_name") != "country_of_origin" or is_imported_product
    )

    if has_critical_or_major:
        overall_status = "NON-COMPLIANT"
    elif violations or needs_manual:
        overall_status = "NEEDS REVIEW"
    else:
        overall_status = "COMPLIANT"

    return {
        "violations": violations,
        "font_size_analysis": font_analysis,
        "compliance_score": score,
        "overall_status": overall_status,
    }
