from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class LoginRequest(BaseModel):
    username: str
    password: str


class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=150)
    role: str = Field(..., pattern="^(inspector|officer|admin)$")
    department: Optional[str] = "Dept. of Consumer Affairs"


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, max_length=128)


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    role: Optional[str] = Field(None, pattern="^(inspector|officer|admin)$")
    department: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=6, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str
    role: str
    department: Optional[str]
    is_active: bool
    created_at: datetime


class ScanImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    file_path: str
    preprocessed_path: Optional[str]
    original_filename: str
    panel_type: str
    is_principal_display_panel: bool
    width_px: Optional[int]
    height_px: Optional[int]
    contrast_score: Optional[float]
    ocr_lines: Optional[Any]


class ExtractedFieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    image_id: Optional[int]
    field_name: str
    display_label: str
    extracted_value: Optional[str]
    edited_value: Optional[str]
    confidence: float
    bbox: Optional[Dict[str, Any]]
    panel_type: Optional[str]
    needs_manual_verify: bool
    is_manually_verified: bool
    extra_meta: Optional[Dict[str, Any]]


class ViolationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    image_id: Optional[int]
    rule_id: str
    rule_name: str
    severity: str
    legal_reference: str
    field_name: Optional[str]
    explanation: str
    remediation: Optional[str]
    bbox: Optional[Dict[str, Any]]


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    scan_id: int
    user_id: int
    user_name: Optional[str] = None
    user_role: Optional[str] = None
    action: str
    previous_status: Optional[str]
    new_status: Optional[str]
    remarks: Optional[str]
    created_at: datetime


class ScanSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inspector_id: int
    inspector_name: Optional[str] = None
    product_name: str
    brand: str
    category: str
    batch_no: Optional[str]
    location_state: str
    real_pack_width_mm: Optional[float]
    is_width_estimated: bool
    overall_status: str
    compliance_score: int
    action_status: str
    violations_count: int = 0
    critical_count: int = 0
    needs_manual_verify_count: int = 0
    is_repeat_offender: bool = False
    created_at: datetime
    updated_at: datetime


class ScanDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inspector_id: int
    inspector_name: Optional[str] = None
    product_name: str
    brand: str
    category: str
    batch_no: Optional[str]
    location_state: str
    real_pack_width_mm: Optional[float]
    is_width_estimated: bool
    notes: Optional[str]
    overall_status: str
    compliance_score: int
    action_status: str
    action_remarks: Optional[str]
    ocr_raw_summary: Optional[Dict[str, Any]]
    font_size_analysis: Optional[Dict[str, Any]]
    is_demo_seed: bool
    is_repeat_offender: bool = False
    created_at: datetime
    updated_at: datetime

    images: List[ScanImageOut] = []
    extracted_fields: List[ExtractedFieldOut] = []
    violations: List[ViolationOut] = []
    audit_logs: List[AuditLogOut] = []


class FieldEditItem(BaseModel):
    field_name: str
    value: Optional[str] = None
    mark_verified: bool = True


class RevalidateRequest(BaseModel):
    fields: List[FieldEditItem]
    real_pack_width_mm: Optional[float] = None
    notes: Optional[str] = None


class OfficerActionRequest(BaseModel):
    action_status: str = Field(
        ...,
        pattern="^(Pending|Warning Issued|Notice Issued|Fine Imposed|Resolved)$",
    )
    remarks: Optional[str] = None
