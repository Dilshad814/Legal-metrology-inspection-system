from collections import Counter, defaultdict
from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.auth import require_roles
from app.database import get_db
from app.models import Scan, User

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["officer", "admin"])),
):
    scans = (
        db.query(Scan)
        .options(joinedload(Scan.inspector), joinedload(Scan.violations))
        .order_by(Scan.created_at.desc())
        .all()
    )

    total_scans = len(scans)
    compliant_count = sum(1 for s in scans if s.overall_status == "COMPLIANT")
    non_compliant_count = sum(1 for s in scans if s.overall_status == "NON-COMPLIANT")
    needs_review_count = sum(1 for s in scans if s.overall_status == "NEEDS REVIEW")
    pending_actions_count = sum(
        1
        for s in scans
        if (s.overall_status == "NON-COMPLIANT" and s.action_status == "Pending")
        or s.overall_status == "NEEDS REVIEW"
    )

    compliant_pct = round((compliant_count / total_scans) * 100, 1) if total_scans else 0.0
    non_compliant_pct = round((non_compliant_count / total_scans) * 100, 1) if total_scans else 0.0

    # Top violation types
    violation_counter = Counter()
    category_violation_counts = Counter()
    brand_non_compliant_counts = Counter()
    state_violation_counts = Counter()
    state_scan_counts = Counter()
    trend_buckets = defaultdict(lambda: {"total": 0, "compliant": 0, "non_compliant": 0, "needs_review": 0})

    for s in scans:
        state_scan_counts[s.location_state] += 1
        dt = s.created_at or datetime.utcnow()
        month_key = dt.strftime("%Y-%m")
        trend_buckets[month_key]["total"] += 1
        if s.overall_status == "COMPLIANT":
            trend_buckets[month_key]["compliant"] += 1
        elif s.overall_status == "NON-COMPLIANT":
            trend_buckets[month_key]["non_compliant"] += 1
            brand_non_compliant_counts[s.brand] += 1
        else:
            trend_buckets[month_key]["needs_review"] += 1

        if s.violations:
            category_violation_counts[s.category] += len(s.violations)
            state_violation_counts[s.location_state] += len(s.violations)
            for v in s.violations:
                violation_counter[v.rule_name] += 1

    top_violations = [
        {"name": name, "count": cnt}
        for name, cnt in violation_counter.most_common(8)
    ]

    compliance_trend = []
    for month_key in sorted(trend_buckets.keys()):
        b = trend_buckets[month_key]
        rate = round((b["compliant"] / b["total"]) * 100, 1) if b["total"] else 0.0
        compliance_trend.append(
            {
                "period": month_key,
                "compliance_rate": rate,
                "compliant": b["compliant"],
                "non_compliant": b["non_compliant"],
                "needs_review": b["needs_review"],
                "total": b["total"],
            }
        )

    status_split = [
        {"name": "COMPLIANT", "value": compliant_count},
        {"name": "NON-COMPLIANT", "value": non_compliant_count},
        {"name": "NEEDS REVIEW", "value": needs_review_count},
    ]

    category_violations = [
        {"category": cat.title(), "violations": cnt}
        for cat, cnt in category_violation_counts.most_common()
    ]

    brand_repeat_offenders = [
        {"brand": brand, "non_compliant_scans": cnt}
        for brand, cnt in brand_non_compliant_counts.most_common(10)
        if cnt >= 2
    ]
    if not brand_repeat_offenders:
        brand_repeat_offenders = [
            {"brand": brand, "non_compliant_scans": cnt}
            for brand, cnt in brand_non_compliant_counts.most_common(6)
        ]

    state_violations = [
        {
            "state": state,
            "violations": cnt,
            "scans": state_scan_counts[state],
        }
        for state, cnt in state_violation_counts.most_common(10)
    ]

    recent_inspections = [
        {
            "id": s.id,
            "product_name": s.product_name,
            "brand": s.brand,
            "category": s.category,
            "location_state": s.location_state,
            "overall_status": s.overall_status,
            "compliance_score": s.compliance_score,
            "action_status": s.action_status,
            "violations_count": len(s.violations),
            "inspector_name": s.inspector.full_name if s.inspector else None,
            "created_at": s.created_at,
        }
        for s in scans[:12]
    ]

    return {
        "kpis": {
            "total_scans": total_scans,
            "compliant_count": compliant_count,
            "non_compliant_count": non_compliant_count,
            "needs_review_count": needs_review_count,
            "compliant_pct": compliant_pct,
            "non_compliant_pct": non_compliant_pct,
            "pending_actions": pending_actions_count,
        },
        "top_violations": top_violations,
        "compliance_trend": compliance_trend,
        "status_split": status_split,
        "category_violations": category_violations,
        "brand_repeat_offenders": brand_repeat_offenders,
        "state_violations": state_violations,
        "recent_inspections": recent_inspections,
    }
