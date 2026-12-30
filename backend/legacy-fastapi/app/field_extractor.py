import re
from typing import Any, Dict, List, Optional, Tuple

FIELD_DISPLAY_LABELS = {
    "manufacturer": "Manufacturer / Packer / Importer Details",
    "net_quantity": "Net Quantity",
    "mrp": "Maximum Retail Price (MRP)",
    "mfg_date": "Month & Year of Manufacture / Packing",
    "consumer_care": "Consumer Care Details",
    "country_of_origin": "Country of Origin",
}

PIN_REGEX = re.compile(r"\b([1-9][0-9]{5})\b")
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
PHONE_REGEX = re.compile(
    r"(?:\+91[\-\s]?|0)?(?:1800[\-\s]?\d{3,4}[\-\s]?\d{3,4}|[6-9]\d{9}|\d{3,4}[\-\s]?\d{6,8})"
)

NET_QTY_KEYWORDS = re.compile(
    r"(?i)\b(?:net\s*qty\.?|net\s*quantity|net\s*wt\.?|net\s*weight|net\s*vol\.?|net\s*volume|net\s*content|contents|शुद्ध\s*मात्रा|नेट\s*वजन)\b"
)
NET_QTY_VAL_REGEX = re.compile(
    r"(?i)\b(\d+(?:\.\d+)?)\s*(kg|kgs|g|gms|gm|ml\.?|l|ltrs?|pcs|nos|units?|pc|u|n)\b"
)

MRP_KEYWORDS = re.compile(
    r"(?i)\b(?:m\.?r\.?p\.?|max\.?\s*retail\s*price|maximum\s*retail\s*price|retail\s*price|अधिकतम\s*खुदरा\s*मूल्य)\b"
)
MRP_PRICE_REGEX = re.compile(
    r"(?i)(?:m\.?r\.?p\.?\s*[:\-]?\s*)?(?:rs\.?|₹|inr)\s*[:\-]?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)|(?:m\.?r\.?p\.?)\s*[:\-]?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)"
)
MRP_INCLUSIVE_REGEX = re.compile(
    r"(?i)(?:incl\.?|inclusive)\s*(?:of)?\s*all\s*tax(?:es)?|सभी\s*करों\s*सहित"
)

MFG_KEYWORDS = re.compile(
    r"(?i)\b(?:mfg\.?|mfd\.?|pkd\.?|packed\s*on|date\s*of\s*mfg|date\s*of\s*manufacture|date\s*of\s*packing|imported\s*on|import\s*date|best\s*before|उत्पादन)\b"
)
DATE_NUMERIC_REGEX = re.compile(r"\b(\d{1,2})\s*[/\-]\s*(20\d{2})\b")
DATE_MONTH_NAME_REGEX = re.compile(
    r"(?i)\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)[a-z]*[\s,\-/]*(20\d{2})\b"
)

MFG_BY_KEYWORDS = re.compile(
    r"(?i)\b(?:mfd\.?\s*by|manufactured\s*by|packed\s*by|pkd\.?\s*by|marketed\s*by|mktd\.?\s*by|imported\s*by|निर्माता|पैकर)\b"
)
CONSUMER_CARE_KEYWORDS = re.compile(
    r"(?i)\b(?:customer\s*care|consumer\s*care|grievance|helpline|toll\s*free|complaint|feedback|ग्राहक\s*सेवा)\b"
)
ORIGIN_KEYWORDS = re.compile(
    r"(?i)(?:country\s+of\s+origin|made\s+in|product\s+of|origin\s*[:\-]|manufactured\s+in)"
)
ORIGIN_VALUE_REGEX = re.compile(
    r"(?i)(?:country\s+of\s+origin|made\s+in|product\s+of|manufactured\s+in)\s*[:\-]?\s*([A-Za-z][A-Za-z\s]{1,35})"
)
STOP_NEXT_FIELD_REGEX = re.compile(
    r"(?i)\b(?:m\.?r\.?p\.?|net\s*qty|net\s*wt|mfg\.?|pkd\.?|customer\s*care|consumer\s*care|country\s+of\s+origin|batch\s*no)\b"
)

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

UNIT_NORMALIZATION = {
    "g": "g", "gm": "g", "gms": "g",
    "kg": "kg", "kgs": "kg",
    "ml": "ml", "ml.": "ml",
    "l": "l", "ltr": "l", "ltrs": "l",
    "pcs": "pcs", "pc": "pcs", "nos": "pcs", "unit": "pcs", "units": "pcs", "u": "pcs", "n": "pcs",
}


def _union_bbox(bboxes: List[Dict[str, Any]]) -> Optional[Dict[str, int]]:
    valid = [b for b in bboxes if b and "x" in b]
    if not valid:
        return None
    x1 = min(b["x"] for b in valid)
    y1 = min(b["y"] for b in valid)
    x2 = max(b["x"] + b["w"] for b in valid)
    y2 = max(b["y"] + b["h"] for b in valid)
    return {"x": x1, "y": y1, "w": max(1, x2 - x1), "h": max(1, y2 - y1)}


def _normalize_unit(raw_unit: str) -> str:
    return UNIT_NORMALIZATION.get(raw_unit.lower().strip(), raw_unit.lower().strip())


def _parse_date_token(text: str) -> Tuple[Optional[int], Optional[int], bool, Optional[str]]:
    m_num = DATE_NUMERIC_REGEX.search(text)
    if m_num:
        month = int(m_num.group(1))
        year = int(m_num.group(2))
        is_valid = 1 <= month <= 12 and 2010 <= year <= 2035
        return month, year, is_valid, m_num.group(0)

    m_name = DATE_MONTH_NAME_REGEX.search(text)
    if m_name:
        m_prefix = m_name.group(1)[:3].lower()
        month = MONTH_MAP.get(m_prefix)
        year = int(m_name.group(2))
        is_valid = month is not None and 2010 <= year <= 2035
        return month, year, is_valid, m_name.group(0)

    return None, None, False, None


def _flatten_lines(image_ocr_records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    flat: List[Dict[str, Any]] = []
    for rec in image_ocr_records:
        for idx, line in enumerate(rec.get("lines", [])):
            flat.append(
                {
                    "image_id": rec["image_id"],
                    "panel_type": rec["panel_type"],
                    "is_pdp": bool(rec.get("is_principal_display_panel")),
                    "width_px": rec.get("width_px"),
                    "line_pos": idx,
                    "text": line.get("text", ""),
                    "confidence": float(line.get("confidence", 0.0)),
                    "bbox": line.get("bbox"),
                }
            )
    return flat


def _extract_manufacturer(flat_lines: List[Dict[str, Any]]) -> Dict[str, Any]:
    for idx, line in enumerate(flat_lines):
        if MFG_BY_KEYWORDS.search(line["text"]):
            collected = [line]
            for offset in (1, 2, 3):
                if idx + offset >= len(flat_lines):
                    break
                nxt = flat_lines[idx + offset]
                if nxt["image_id"] != line["image_id"]:
                    break
                if STOP_NEXT_FIELD_REGEX.search(nxt["text"]):
                    break
                collected.append(nxt)
                if PIN_REGEX.search(nxt["text"]):
                    break

            combined_text = ", ".join(l["text"] for l in collected).strip()
            avg_conf = sum(l["confidence"] for l in collected) / len(collected)
            pin_m = PIN_REGEX.search(combined_text)
            return {
                "field_name": "manufacturer",
                "display_label": FIELD_DISPLAY_LABELS["manufacturer"],
                "extracted_value": combined_text,
                "confidence": round(avg_conf, 4),
                "bbox": _union_bbox([l["bbox"] for l in collected]),
                "image_id": line["image_id"],
                "panel_type": line["panel_type"],
                "extra_meta": {
                    "has_pin_code": bool(pin_m),
                    "pin_code": pin_m.group(1) if pin_m else None,
                    "is_pdp": line["is_pdp"],
                },
            }

    # Fallback: look for a line containing a 6-digit PIN code + India/address words
    for idx, line in enumerate(flat_lines):
        pin_m = PIN_REGEX.search(line["text"])
        if pin_m and not PHONE_REGEX.search(line["text"]):
            prev_line = flat_lines[idx - 1] if idx > 0 and flat_lines[idx - 1]["image_id"] == line["image_id"] else None
            parts = [prev_line, line] if prev_line else [line]
            combined = ", ".join(p["text"] for p in parts)
            avg_conf = sum(p["confidence"] for p in parts) / len(parts)
            return {
                "field_name": "manufacturer",
                "display_label": FIELD_DISPLAY_LABELS["manufacturer"],
                "extracted_value": combined,
                "confidence": round(avg_conf, 4),
                "bbox": _union_bbox([p["bbox"] for p in parts]),
                "image_id": line["image_id"],
                "panel_type": line["panel_type"],
                "extra_meta": {
                    "has_pin_code": True,
                    "pin_code": pin_m.group(1),
                    "is_pdp": line["is_pdp"],
                },
            }

    return {
        "field_name": "manufacturer",
        "display_label": FIELD_DISPLAY_LABELS["manufacturer"],
        "extracted_value": None,
        "confidence": 0.0,
        "bbox": None,
        "image_id": None,
        "panel_type": None,
        "extra_meta": {"has_pin_code": False, "pin_code": None, "is_pdp": False},
    }


def _extract_net_quantity(flat_lines: List[Dict[str, Any]], standard_units: List[str]) -> Dict[str, Any]:
    candidates: List[Tuple[int, Dict[str, Any]]] = []
    for line in flat_lines:
        has_kw = bool(NET_QTY_KEYWORDS.search(line["text"]))
        m = NET_QTY_VAL_REGEX.search(line["text"])
        if m:
            raw_num = float(m.group(1))
            raw_unit = m.group(2)
            norm_unit = _normalize_unit(raw_unit)
            score = (10 if has_kw else 0) + (5 if line["is_pdp"] else 0)
            candidates.append(
                (
                    score,
                    {
                        "field_name": "net_quantity",
                        "display_label": FIELD_DISPLAY_LABELS["net_quantity"],
                        "extracted_value": f"{m.group(1)} {raw_unit}",
                        "confidence": round(line["confidence"], 4),
                        "bbox": line["bbox"],
                        "image_id": line["image_id"],
                        "panel_type": line["panel_type"],
                        "extra_meta": {
                            "numeric_value": raw_num,
                            "unit_raw": raw_unit.lower(),
                            "unit_normalized": norm_unit,
                            "is_standard_unit": raw_unit.lower().rstrip(".") in standard_units,
                            "bbox_height_px": line["bbox"]["h"] if line["bbox"] else None,
                            "image_width_px": line.get("width_px"),
                            "is_pdp": line["is_pdp"],
                        },
                    },
                )
            )

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]

    return {
        "field_name": "net_quantity",
        "display_label": FIELD_DISPLAY_LABELS["net_quantity"],
        "extracted_value": None,
        "confidence": 0.0,
        "bbox": None,
        "image_id": None,
        "panel_type": None,
        "extra_meta": {
            "numeric_value": None,
            "unit_raw": None,
            "unit_normalized": None,
            "is_standard_unit": False,
            "bbox_height_px": None,
            "image_width_px": None,
            "is_pdp": False,
        },
    }


def _extract_mrp(flat_lines: List[Dict[str, Any]]) -> Dict[str, Any]:
    candidates: List[Tuple[int, Dict[str, Any]]] = []
    all_amounts: List[float] = []

    for idx, line in enumerate(flat_lines):
        has_kw = bool(MRP_KEYWORDS.search(line["text"]))
        m = MRP_PRICE_REGEX.search(line["text"])
        if m:
            amt_str = m.group(1) or m.group(2)
            try:
                amt = float(amt_str.replace(",", ""))
            except ValueError:
                continue

            # Ignore unlikely tiny/huge numbers unless explicitly tagged with MRP/Rs/₹
            if not has_kw and not re.search(r"(?i)(?:rs\.?|₹|inr)", line["text"]):
                continue

            if amt not in all_amounts:
                all_amounts.append(amt)

            # Check current line and next line for "inclusive of all taxes"
            context_lines = [line]
            has_incl = bool(MRP_INCLUSIVE_REGEX.search(line["text"]))
            if not has_incl and idx + 1 < len(flat_lines) and flat_lines[idx + 1]["image_id"] == line["image_id"]:
                if MRP_INCLUSIVE_REGEX.search(flat_lines[idx + 1]["text"]):
                    has_incl = True
                    context_lines.append(flat_lines[idx + 1])

            score = (10 if has_kw else 0) + (5 if line["is_pdp"] else 0) + (3 if has_incl else 0)
            candidates.append(
                (
                    score,
                    {
                        "field_name": "mrp",
                        "display_label": FIELD_DISPLAY_LABELS["mrp"],
                        "extracted_value": " | ".join(l["text"] for l in context_lines),
                        "confidence": round(sum(l["confidence"] for l in context_lines) / len(context_lines), 4),
                        "bbox": _union_bbox([l["bbox"] for l in context_lines]),
                        "image_id": line["image_id"],
                        "panel_type": line["panel_type"],
                        "extra_meta": {
                            "primary_amount": amt,
                            "has_inclusive_taxes": has_incl,
                            "is_pdp": line["is_pdp"],
                        },
                    },
                )
            )

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        best = candidates[0][1]
        best["extra_meta"]["all_mrps"] = all_amounts
        return best

    return {
        "field_name": "mrp",
        "display_label": FIELD_DISPLAY_LABELS["mrp"],
        "extracted_value": None,
        "confidence": 0.0,
        "bbox": None,
        "image_id": None,
        "panel_type": None,
        "extra_meta": {"primary_amount": None, "all_mrps": [], "has_inclusive_taxes": False, "is_pdp": False},
    }


def _extract_mfg_date(flat_lines: List[Dict[str, Any]]) -> Dict[str, Any]:
    candidates: List[Tuple[int, Dict[str, Any]]] = []
    for idx, line in enumerate(flat_lines):
        has_kw = bool(MFG_KEYWORDS.search(line["text"]))
        month, year, is_valid, raw_token = _parse_date_token(line["text"])

        # Check next line if keyword is on this line without date
        if has_kw and raw_token is None and idx + 1 < len(flat_lines) and flat_lines[idx + 1]["image_id"] == line["image_id"]:
            m2, y2, v2, t2 = _parse_date_token(flat_lines[idx + 1]["text"])
            if t2:
                combined = f"{line['text']} {flat_lines[idx + 1]['text']}"
                candidates.append(
                    (
                        12,
                        {
                            "field_name": "mfg_date",
                            "display_label": FIELD_DISPLAY_LABELS["mfg_date"],
                            "extracted_value": combined,
                            "confidence": round((line["confidence"] + flat_lines[idx + 1]["confidence"]) / 2.0, 4),
                            "bbox": _union_bbox([line["bbox"], flat_lines[idx + 1]["bbox"]]),
                            "image_id": line["image_id"],
                            "panel_type": line["panel_type"],
                            "extra_meta": {"month": m2, "year": y2, "is_valid_date": v2, "raw_date_token": t2},
                        },
                    )
                )
                continue

        if raw_token or has_kw:
            score = (10 if has_kw else 0) + (5 if raw_token else 0)
            candidates.append(
                (
                    score,
                    {
                        "field_name": "mfg_date",
                        "display_label": FIELD_DISPLAY_LABELS["mfg_date"],
                        "extracted_value": line["text"],
                        "confidence": round(line["confidence"], 4),
                        "bbox": line["bbox"],
                        "image_id": line["image_id"],
                        "panel_type": line["panel_type"],
                        "extra_meta": {"month": month, "year": year, "is_valid_date": is_valid, "raw_date_token": raw_token},
                    },
                )
            )

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]

    return {
        "field_name": "mfg_date",
        "display_label": FIELD_DISPLAY_LABELS["mfg_date"],
        "extracted_value": None,
        "confidence": 0.0,
        "bbox": None,
        "image_id": None,
        "panel_type": None,
        "extra_meta": {"month": None, "year": None, "is_valid_date": False, "raw_date_token": None},
    }


def _extract_consumer_care(flat_lines: List[Dict[str, Any]]) -> Dict[str, Any]:
    matched_lines: List[Dict[str, Any]] = []
    for idx, line in enumerate(flat_lines):
        if CONSUMER_CARE_KEYWORDS.search(line["text"]):
            matched_lines.append(line)
            for offset in (1, 2):
                if idx + offset < len(flat_lines) and flat_lines[idx + offset]["image_id"] == line["image_id"]:
                    nxt = flat_lines[idx + offset]
                    if STOP_NEXT_FIELD_REGEX.search(nxt["text"]):
                        break
                    if PHONE_REGEX.search(nxt["text"]) or EMAIL_REGEX.search(nxt["text"]) or "@" in nxt["text"]:
                        matched_lines.append(nxt)
            break

    # Fallback: find lines with phone or email anywhere
    if not matched_lines:
        for line in flat_lines:
            if EMAIL_REGEX.search(line["text"]) or PHONE_REGEX.search(line["text"]):
                matched_lines.append(line)

    if matched_lines:
        combined = " | ".join(l["text"] for l in matched_lines)
        phone_m = PHONE_REGEX.search(combined)
        email_m = EMAIL_REGEX.search(combined)
        avg_conf = sum(l["confidence"] for l in matched_lines) / len(matched_lines)
        return {
            "field_name": "consumer_care",
            "display_label": FIELD_DISPLAY_LABELS["consumer_care"],
            "extracted_value": combined,
            "confidence": round(avg_conf, 4),
            "bbox": _union_bbox([l["bbox"] for l in matched_lines]),
            "image_id": matched_lines[0]["image_id"],
            "panel_type": matched_lines[0]["panel_type"],
            "extra_meta": {
                "has_phone": bool(phone_m),
                "has_email": bool(email_m),
                "phone": phone_m.group(0) if phone_m else None,
                "email": email_m.group(0) if email_m else None,
            },
        }

    return {
        "field_name": "consumer_care",
        "display_label": FIELD_DISPLAY_LABELS["consumer_care"],
        "extracted_value": None,
        "confidence": 0.0,
        "bbox": None,
        "image_id": None,
        "panel_type": None,
        "extra_meta": {"has_phone": False, "has_email": False, "phone": None, "email": None},
    }


def _extract_country_of_origin(flat_lines: List[Dict[str, Any]], imported_keywords: List[str]) -> Dict[str, Any]:
    all_text_lower = "\n".join(l["text"].lower() for l in flat_lines)
    is_imported = any(kw.lower() in all_text_lower for kw in imported_keywords if "import" in kw.lower())

    for line in flat_lines:
        if ORIGIN_KEYWORDS.search(line["text"]):
            m = ORIGIN_VALUE_REGEX.search(line["text"])
            country = m.group(1).strip() if m else None
            if country and "india" not in country.lower():
                is_imported = True
            return {
                "field_name": "country_of_origin",
                "display_label": FIELD_DISPLAY_LABELS["country_of_origin"],
                "extracted_value": line["text"],
                "confidence": round(line["confidence"], 4),
                "bbox": line["bbox"],
                "image_id": line["image_id"],
                "panel_type": line["panel_type"],
                "extra_meta": {"is_imported": is_imported, "country": country},
            }

    return {
        "field_name": "country_of_origin",
        "display_label": FIELD_DISPLAY_LABELS["country_of_origin"],
        "extracted_value": None,
        "confidence": 0.0,
        "bbox": None,
        "image_id": None,
        "panel_type": None,
        "extra_meta": {"is_imported": is_imported, "country": None},
    }


def extract_fields_from_ocr(
    image_ocr_records: List[Dict[str, Any]],
    rules_config: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Extract all mandatory Legal Metrology fields across uploaded label images."""
    flat_lines = _flatten_lines(image_ocr_records)
    standard_units = rules_config.get("standard_si_units", ["g", "kg", "ml", "l", "pcs"])
    imported_keywords = rules_config.get("imported_keywords", ["imported by", "importer"])
    low_conf_threshold = float(rules_config.get("low_confidence_threshold", 0.70))

    fields = [
        _extract_manufacturer(flat_lines),
        _extract_net_quantity(flat_lines, standard_units),
        _extract_mrp(flat_lines),
        _extract_mfg_date(flat_lines),
        _extract_consumer_care(flat_lines),
        _extract_country_of_origin(flat_lines, imported_keywords),
    ]

    for f in fields:
        has_value = bool(f.get("extracted_value"))
        conf = float(f.get("confidence", 0.0))
        f["needs_manual_verify"] = (not has_value) or (conf < low_conf_threshold)

    return fields


def reparse_field_metadata(
    field_name: str,
    value: Optional[str],
    existing_meta: Optional[Dict[str, Any]],
    rules_config: Dict[str, Any],
) -> Dict[str, Any]:
    """Recompute structured field metadata when an inspector edits a field value manually."""
    meta = dict(existing_meta or {})
    text = (value or "").strip()
    standard_units = rules_config.get("standard_si_units", ["g", "kg", "ml", "l", "pcs"])

    if field_name == "manufacturer":
        pin_m = PIN_REGEX.search(text)
        meta["has_pin_code"] = bool(pin_m)
        meta["pin_code"] = pin_m.group(1) if pin_m else None

    elif field_name == "net_quantity":
        m = NET_QTY_VAL_REGEX.search(text)
        if m:
            raw_unit = m.group(2)
            meta["numeric_value"] = float(m.group(1))
            meta["unit_raw"] = raw_unit.lower()
            meta["unit_normalized"] = _normalize_unit(raw_unit)
            meta["is_standard_unit"] = raw_unit.lower().rstrip(".") in standard_units
        else:
            meta["numeric_value"] = None
            meta["unit_raw"] = None
            meta["unit_normalized"] = None
            meta["is_standard_unit"] = False

    elif field_name == "mrp":
        m = MRP_PRICE_REGEX.search(text)
        amt = None
        if m:
            amt_str = m.group(1) or m.group(2)
            try:
                amt = float(amt_str.replace(",", ""))
            except ValueError:
                amt = None
        meta["primary_amount"] = amt
        meta["all_mrps"] = [amt] if amt is not None else []
        meta["has_inclusive_taxes"] = bool(MRP_INCLUSIVE_REGEX.search(text))

    elif field_name == "mfg_date":
        month, year, is_valid, raw_token = _parse_date_token(text)
        meta["month"] = month
        meta["year"] = year
        meta["is_valid_date"] = is_valid
        meta["raw_date_token"] = raw_token

    elif field_name == "consumer_care":
        phone_m = PHONE_REGEX.search(text)
        email_m = EMAIL_REGEX.search(text)
        meta["has_phone"] = bool(phone_m)
        meta["has_email"] = bool(email_m)
        meta["phone"] = phone_m.group(0) if phone_m else None
        meta["email"] = email_m.group(0) if email_m else None

    elif field_name == "country_of_origin":
        m = ORIGIN_VALUE_REGEX.search(text)
        country = m.group(1).strip() if m else text
        meta["country"] = country or None
        if country and "india" not in country.lower():
            meta["is_imported"] = True

    return meta
