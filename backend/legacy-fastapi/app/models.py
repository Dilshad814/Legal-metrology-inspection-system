from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    """Single users table with role column ('inspector', 'officer', 'admin')."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, nullable=False, index=True)
    email = Column(String(150), unique=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="inspector", index=True)
    department = Column(String(150), default="Dept. of Consumer Affairs")
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    scans = relationship("Scan", back_populates="inspector", foreign_keys="Scan.inspector_id")
    audit_logs = relationship("AuditLog", back_populates="user")


class Scan(Base):
    """Represents a single packaged commodity inspection scan."""

    __tablename__ = "scans"

    id = Column(Integer, primary_key=True, index=True)
    inspector_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    product_name = Column(String(200), nullable=False, index=True)
    brand = Column(String(150), nullable=False, index=True)
    category = Column(String(50), nullable=False, index=True)  # food, cosmetic, electronics, other
    batch_no = Column(String(100), nullable=True)
    location_state = Column(String(100), nullable=False, index=True)
    real_pack_width_mm = Column(Float, nullable=True)
    is_width_estimated = Column(Boolean, default=True, nullable=False)
    notes = Column(Text, nullable=True)

    overall_status = Column(String(30), nullable=False, default="NEEDS REVIEW", index=True)  # COMPLIANT, NON-COMPLIANT, NEEDS REVIEW
    compliance_score = Column(Integer, nullable=False, default=0)
    action_status = Column(String(50), nullable=False, default="Pending", index=True)  # Pending, Warning Issued, Notice Issued, Fine Imposed, Resolved
    action_remarks = Column(Text, nullable=True)

    ocr_raw_summary = Column(JSON, nullable=True)
    font_size_analysis = Column(JSON, nullable=True)
    is_demo_seed = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    inspector = relationship("User", back_populates="scans", foreign_keys=[inspector_id])
    images = relationship("ScanImage", back_populates="scan", cascade="all, delete-orphan")
    extracted_fields = relationship("ExtractedField", back_populates="scan", cascade="all, delete-orphan")
    violations = relationship("Violation", back_populates="scan", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="scan", cascade="all, delete-orphan", order_by="AuditLog.created_at.desc()")


class ScanImage(Base):
    """Stores uploaded label and evidence images for a scan."""

    __tablename__ = "scan_images"

    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(Integer, ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True)
    file_path = Column(String(500), nullable=False)
    preprocessed_path = Column(String(500), nullable=True)
    original_filename = Column(String(255), nullable=False)
    panel_type = Column(String(30), nullable=False, default="other")  # front, back, side, evidence, other
    is_principal_display_panel = Column(Boolean, default=False, nullable=False)
    width_px = Column(Integer, nullable=True)
    height_px = Column(Integer, nullable=True)
    contrast_score = Column(Float, nullable=True)
    ocr_lines = Column(JSON, nullable=True)  # grouped lines & blocks with words, bbox, confidence
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    scan = relationship("Scan", back_populates="images")


class ExtractedField(Base):
    """Stores each extracted mandatory declaration with value, confidence, bbox, and manual-verify state."""

    __tablename__ = "extracted_fields"

    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(Integer, ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True)
    image_id = Column(Integer, ForeignKey("scan_images.id", ondelete="SET NULL"), nullable=True)

    field_name = Column(String(60), nullable=False, index=True)  # manufacturer, net_quantity, mrp, mfg_date, consumer_care, country_of_origin
    display_label = Column(String(120), nullable=False)
    extracted_value = Column(Text, nullable=True)
    edited_value = Column(Text, nullable=True)
    confidence = Column(Float, nullable=False, default=0.0)
    bbox = Column(JSON, nullable=True)  # {"x": int, "y": int, "w": int, "h": int, "polygon": [[x,y],...]}
    panel_type = Column(String(30), nullable=True)
    needs_manual_verify = Column(Boolean, default=False, nullable=False)
    is_manually_verified = Column(Boolean, default=False, nullable=False)
    extra_meta = Column(JSON, nullable=True)  # e.g., parsed numeric qty, unit, multiple MRPs, font height mm

    scan = relationship("Scan", back_populates="extracted_fields")


class Violation(Base):
    """Stores rule engine violations linked to a scan."""

    __tablename__ = "violations"

    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(Integer, ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True)
    image_id = Column(Integer, ForeignKey("scan_images.id", ondelete="SET NULL"), nullable=True)

    rule_id = Column(String(50), nullable=False, index=True)
    rule_name = Column(String(200), nullable=False)
    severity = Column(String(20), nullable=False, index=True)  # critical, major, minor
    legal_reference = Column(String(100), nullable=False)
    field_name = Column(String(60), nullable=True)
    explanation = Column(Text, nullable=False)
    remediation = Column(Text, nullable=True)
    bbox = Column(JSON, nullable=True)

    scan = relationship("Scan", back_populates="violations")


class AuditLog(Base):
    """Stores every inspection / enforcement status change with user and timestamp."""

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(Integer, ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String(80), nullable=False)
    previous_status = Column(String(50), nullable=True)
    new_status = Column(String(50), nullable=True)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    scan = relationship("Scan", back_populates="audit_logs")
    user = relationship("User", back_populates="audit_logs")
