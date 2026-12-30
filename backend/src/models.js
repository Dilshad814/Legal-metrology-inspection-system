import mongoose from 'mongoose';

const { Schema, model } = mongoose;
const dateNow = Date.now;

const userSchema = new Schema({
  username: { type: String, required: true, unique: true, trim: true, index: true },
  email: { type: String, required: true, unique: true, lowercase: true, trim: true },
  full_name: { type: String, required: true },
  hashed_password: { type: String, required: true, select: false },
  role: { type: String, enum: ['inspector', 'officer', 'admin'], default: 'inspector', index: true },
  department: { type: String, default: 'Dept. of Consumer Affairs' },
  is_active: { type: Boolean, default: true },
}, { timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' }, toJSON: { virtuals: true } });

const imageSchema = new Schema({
  file_path: { type: String, required: true },
  preprocessed_path: String,
  original_filename: { type: String, required: true },
  panel_type: { type: String, default: 'other' },
  is_principal_display_panel: { type: Boolean, default: false },
  width_px: Number,
  height_px: Number,
  contrast_score: Number,
  ocr_lines: Schema.Types.Mixed,
  created_at: { type: Date, default: dateNow },
});

const fieldSchema = new Schema({
  image_id: String,
  field_name: { type: String, required: true, index: true },
  display_label: { type: String, required: true },
  extracted_value: String,
  edited_value: String,
  confidence: { type: Number, default: 0 },
  bbox: Schema.Types.Mixed,
  panel_type: String,
  needs_manual_verify: { type: Boolean, default: false },
  is_manually_verified: { type: Boolean, default: false },
  extra_meta: Schema.Types.Mixed,
});

const violationSchema = new Schema({
  image_id: String,
  rule_id: { type: String, required: true, index: true },
  rule_name: { type: String, required: true },
  severity: { type: String, enum: ['critical', 'major', 'minor'], required: true, index: true },
  legal_reference: { type: String, required: true },
  field_name: String,
  explanation: { type: String, required: true },
  remediation: String,
  bbox: Schema.Types.Mixed,
});

const auditSchema = new Schema({
  user_id: String,
  user_name: String,
  user_role: String,
  action: { type: String, required: true },
  previous_status: String,
  new_status: String,
  remarks: String,
  created_at: { type: Date, default: dateNow },
});

const scanSchema = new Schema({
  inspector_id: { type: String, required: true, index: true },
  inspector_name: String,
  product_name: { type: String, required: true, index: true },
  brand: { type: String, required: true, index: true },
  category: { type: String, default: 'other', index: true },
  batch_no: String,
  location_state: { type: String, required: true, index: true },
  real_pack_width_mm: Number,
  is_width_estimated: { type: Boolean, default: true },
  notes: String,
  overall_status: { type: String, default: 'NEEDS REVIEW', index: true },
  compliance_score: { type: Number, default: 0 },
  action_status: { type: String, default: 'Pending', index: true },
  action_remarks: String,
  ocr_raw_summary: Schema.Types.Mixed,
  font_size_analysis: Schema.Types.Mixed,
  is_demo_seed: { type: Boolean, default: false },
  images: [imageSchema],
  extracted_fields: [fieldSchema],
  violations: [violationSchema],
  audit_logs: [auditSchema],
}, { timestamps: { createdAt: 'created_at', updatedAt: 'updated_at' }, toJSON: { virtuals: true } });

scanSchema.index({ created_at: -1 });
scanSchema.index({ brand: 1, overall_status: 1 });

export const User = model('User', userSchema);
export const Scan = model('Scan', scanSchema);
