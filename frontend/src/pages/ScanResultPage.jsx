import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Download,
  Edit3,
  Eye,
  FileSpreadsheet,
  FileText,
  Gavel,
  History,
  Info,
  RefreshCw,
  Ruler,
  ShieldAlert,
} from "lucide-react";
import apiClient, { downloadProtectedFile, getImageUrl } from "../api/client";
import { ActionStatusBadge, OverallStatusBadge, SeverityBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";

export default function ScanResultPage() {
  const { id } = useParams();
  const { user } = useAuth();

  const [scan, setScan] = useState(null);
  const [history, setHistory] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [selectedImageIdx, setSelectedImageIdx] = useState(0);
  const [showBoxes, setShowBoxes] = useState(true);
  const [hoveredField, setHoveredField] = useState(null);

  // Editable fields for inspector/admin revalidation
  const [fieldEdits, setFieldEdits] = useState({});
  const [packWidthEdit, setPackWidthEdit] = useState("");
  const [revalidating, setRevalidating] = useState(false);

  // Officer action form
  const [actionStatus, setActionStatus] = useState("Pending");
  const [actionRemarks, setActionRemarks] = useState("");
  const [savingAction, setSavingAction] = useState(false);

  const [toast, setToast] = useState("");

  const fetchScan = async () => {
    setLoading(true);
    setError("");
    try {
      const [scanRes, histRes] = await Promise.all([
        apiClient.get(`/api/scans/${id}`),
        apiClient.get(`/api/scans/${id}/history`),
      ]);
      const data = scanRes.data;
      setScan(data);
      setHistory(histRes.data);
      setActionStatus(data.action_status || "Pending");
      setActionRemarks(data.action_remarks || "");
      setPackWidthEdit(data.real_pack_width_mm ? String(data.real_pack_width_mm) : "");

      const initialEdits = {};
      for (const f of data.extracted_fields || []) {
        initialEdits[f.field_name] = f.edited_value ?? f.extracted_value ?? "";
      }
      setFieldEdits(initialEdits);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to load scan details.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchScan();
  }, [id]);

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(""), 4000);
  };

  const handleRevalidate = async (e) => {
    e.preventDefault();
    setRevalidating(true);
    setError("");
    try {
      const payload = {
        fields: (scan.extracted_fields || []).map((f) => ({
          field_name: f.field_name,
          value: fieldEdits[f.field_name] ?? "",
          mark_verified: true,
        })),
        real_pack_width_mm: packWidthEdit ? parseFloat(packWidthEdit) : null,
      };
      const res = await apiClient.patch(`/api/scans/${id}/revalidate`, payload);
      setScan(res.data);
      showToast("Fields updated and compliance rules re-evaluated.");
    } catch (err) {
      setError(err.response?.data?.detail || "Revalidation failed.");
    } finally {
      setRevalidating(false);
    }
  };

  const handleOfficerAction = async (e) => {
    e.preventDefault();
    setSavingAction(true);
    setError("");
    try {
      const res = await apiClient.post(`/api/scans/${id}/action`, {
        action_status: actionStatus,
        remarks: actionRemarks,
      });
      setScan(res.data);
      showToast(`Enforcement action updated to '${actionStatus}'.`);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to update action status.");
    } finally {
      setSavingAction(false);
    }
  };

  if (loading) {
    return <div className="py-16 text-center text-sm text-slate-500">Loading scan inspection report...</div>;
  }

  if (error && !scan) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-red-800 text-sm">
        {error}
      </div>
    );
  }

  if (!scan) return null;

  const canEditFields = user?.role === "inspector" || user?.role === "admin";
  const canTakeAction = user?.role === "officer" || user?.role === "admin";

  const activeImage = scan.images?.[selectedImageIdx] || null;
  const violatedFieldsSet = new Set((scan.violations || []).map((v) => v.field_name).filter(Boolean));
  const fontAnalysis = scan.font_size_analysis || {};

  const getBoxStyle = (field) => {
    const isViolation = violatedFieldsSet.has(field.field_name);
    const isManual = field.needs_manual_verify && !field.is_manually_verified;
    if (isViolation) {
      return { border: "border-red-500", bg: "bg-red-500/15", badge: "bg-red-600 text-white", label: "Violation" };
    }
    if (isManual) {
      return { border: "border-amber-400", bg: "bg-amber-400/20", badge: "bg-amber-500 text-slate-950", label: "Manual Verify" };
    }
    return { border: "border-emerald-500", bg: "bg-emerald-500/15", badge: "bg-emerald-600 text-white", label: "OK" };
  };

  const scoreColor =
    scan.compliance_score >= 85
      ? "text-emerald-600"
      : scan.compliance_score >= 60
      ? "text-amber-600"
      : "text-red-600";

  return (
    <div className="space-y-6">
      {/* Top breadcrumb & header */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <Link
            to="/repository"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 hover:underline mb-2"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to Repository
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold text-slate-900">
              #{scan.id} — {scan.product_name}
            </h1>
            <OverallStatusBadge status={scan.overall_status} />
            <ActionStatusBadge status={scan.action_status} />
            {(scan.is_repeat_offender || history?.is_repeat_offender) && (
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-rose-700 text-white">
                <ShieldAlert className="w-3.5 h-3.5" />
                REPEAT OFFENDER BRAND
              </span>
            )}
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Brand: <span className="font-semibold text-slate-800">{scan.brand}</span> • Category:{" "}
            <span className="capitalize">{scan.category}</span> • State:{" "}
            <span className="font-medium text-slate-700">{scan.location_state}</span> • Batch:{" "}
            {scan.batch_no || "N/A"} • Inspector: {scan.inspector_name || `#${scan.inspector_id}`}
          </p>
        </div>

        {/* Report Downloads */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => downloadProtectedFile(`/api/scans/${scan.id}/report/pdf`, `legalmetro_scan_${scan.id}.pdf`)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold shadow-sm"
          >
            <Download className="w-3.5 h-3.5" />
            PDF Report
          </button>
          <button
            onClick={() => downloadProtectedFile(`/api/scans/${scan.id}/report/xlsx`, `legalmetro_scan_${scan.id}.xlsx`)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold shadow-sm"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" />
            Excel Report
          </button>
          <button
            onClick={() => downloadProtectedFile(`/api/scans/${scan.id}/report/docx`, `legalmetro_scan_${scan.id}.docx`)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-blue-700 hover:bg-blue-800 text-white text-xs font-semibold shadow-sm"
          >
            <FileText className="w-3.5 h-3.5" />
            Word Report
          </button>
        </div>
      </div>

      {toast && (
        <div className="bg-emerald-50 border border-emerald-300 text-emerald-900 px-4 py-3 rounded-xl text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          <span>{toast}</span>
        </div>
      )}

      {error && (
        <div className="bg-red-50 border border-red-300 text-red-800 px-4 py-3 rounded-xl text-sm">
          {error}
        </div>
      )}

      {/* Score + Readability + Font Size Summary */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm flex items-center justify-between">
          <div>
            <div className="text-xs font-semibold text-slate-500 uppercase">Compliance Score</div>
            <div className={`text-3xl font-extrabold mt-1 ${scoreColor}`}>
              {scan.compliance_score}
              <span className="text-base font-normal text-slate-400"> / 100</span>
            </div>
            <div className="text-xs text-slate-500 mt-1">
              {scan.violations?.length || 0} violation(s) flagged from rules.json
            </div>
          </div>
          <div className="text-right">
            <OverallStatusBadge status={scan.overall_status} />
            <div className="text-[11px] text-slate-400 mt-2">
              {new Date(scan.created_at).toLocaleString()}
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500 uppercase flex items-center gap-1.5">
              <Ruler className="w-3.5 h-3.5 text-blue-600" />
              Net Qty Font Height
            </span>
            {fontAnalysis.is_width_estimated && (
              <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-900 text-[10px] font-bold">
                ESTIMATE
              </span>
            )}
          </div>
          <div className="mt-1.5 text-lg font-bold text-slate-900">
            {fontAnalysis.estimated_height_mm != null
              ? `${fontAnalysis.estimated_height_mm} mm`
              : "Not Measured"}
            {fontAnalysis.min_required_mm != null && (
              <span className="text-xs font-normal text-slate-500 ml-2">
                (Min: {fontAnalysis.min_required_mm} mm)
              </span>
            )}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Pack width used: {fontAnalysis.pack_width_mm_used || 120} mm • {fontAnalysis.pack_size_label || "Standard"}
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs font-semibold text-slate-500 uppercase">Readability & Contrast</div>
          <div className="mt-1.5 space-y-1">
            {(scan.images || []).map((img) => (
              <div key={img.id} className="flex items-center justify-between text-xs">
                <span className="text-slate-700 font-medium capitalize">
                  {img.panel_type} {img.is_principal_display_panel ? "(PDP)" : ""}
                </span>
                <span
                  className={`font-semibold ${
                    (img.contrast_score || 0) < 35 ? "text-red-600" : "text-emerald-700"
                  }`}
                >
                  Contrast: {img.contrast_score ?? "N/A"}
                </span>
              </div>
            ))}
          </div>
          <div className="text-[11px] text-slate-400 mt-2">
            OCR Words: {scan.ocr_raw_summary?.total_words ?? 0}
          </div>
        </div>
      </div>

      {/* Main 2-column grid: Annotated Label Viewer & Extracted Fields */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Label Image + Overlay Boxes */}
        <div className="lg:col-span-6 bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h2 className="text-base font-bold text-slate-900">Label Evidence & Overlay Boxes</h2>
            <button
              type="button"
              onClick={() => setShowBoxes((v) => !v)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-lg border border-slate-300 hover:bg-slate-50"
            >
              <Eye className="w-3.5 h-3.5" />
              {showBoxes ? "Hide Boxes" : "Show Boxes"}
            </button>
          </div>

          {/* Panel tabs */}
          {scan.images?.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-3">
              {scan.images.map((img, idx) => (
                <button
                  key={img.id}
                  type="button"
                  onClick={() => setSelectedImageIdx(idx)}
                  className={`px-3 py-1 rounded-lg text-xs font-semibold capitalize border ${
                    idx === selectedImageIdx
                      ? "bg-blue-700 text-white border-blue-700"
                      : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  {img.panel_type} {img.is_principal_display_panel ? "★ PDP" : ""}
                </button>
              ))}
            </div>
          )}

          {/* Image container with relative SVG/div bounding boxes */}
          {activeImage ? (
            <div className="relative w-full bg-slate-100 rounded-xl overflow-hidden border border-slate-200">
              <img
                src={getImageUrl(activeImage.id)}
                alt={activeImage.original_filename}
                className="w-full h-auto block"
              />
              {showBoxes &&
                activeImage.width_px > 0 &&
                activeImage.height_px > 0 &&
                (scan.extracted_fields || [])
                  .filter((f) => f.image_id === activeImage.id && f.bbox)
                  .map((f) => {
                    const style = getBoxStyle(f);
                    const leftPct = (f.bbox.x / activeImage.width_px) * 100;
                    const topPct = (f.bbox.y / activeImage.height_px) * 100;
                    const widthPct = (f.bbox.w / activeImage.width_px) * 100;
                    const heightPct = (f.bbox.h / activeImage.height_px) * 100;
                    const isActive = hoveredField === f.field_name;
                    return (
                      <div
                        key={f.id}
                        onMouseEnter={() => setHoveredField(f.field_name)}
                        onMouseLeave={() => setHoveredField(null)}
                        style={{
                          left: `${leftPct}%`,
                          top: `${topPct}%`,
                          width: `${widthPct}%`,
                          height: `${heightPct}%`,
                        }}
                        className={`absolute border-2 ${style.border} ${style.bg} transition-all ${
                          isActive ? "ring-2 ring-blue-600 z-10" : ""
                        }`}
                        title={`${f.display_label}: ${f.edited_value || f.extracted_value || "Missing"} (${Math.round(
                          f.confidence * 100
                        )}%)`}
                      >
                        <span
                          className={`absolute -top-5 left-0 text-[10px] font-bold px-1.5 py-0.5 rounded whitespace-nowrap shadow ${style.badge}`}
                        >
                          {f.field_name} • {Math.round(f.confidence * 100)}%
                        </span>
                      </div>
                    );
                  })}
            </div>
          ) : (
            <div className="py-12 text-center text-sm text-slate-400">No label image attached.</div>
          )}

          {/* Legend */}
          <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm bg-emerald-500 inline-block" /> Green = Verified / OK
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm bg-red-500 inline-block" /> Red = Violation
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm bg-amber-400 inline-block" /> Yellow = Manual Verify
            </span>
          </div>
        </div>

        {/* Extracted Fields Table + Inline Edit & Revalidate */}
        <div className="lg:col-span-6 bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-base font-bold text-slate-900">Extracted Mandatory Declarations</h2>
            {canEditFields && (
              <span className="inline-flex items-center gap-1 text-xs text-blue-700 font-medium">
                <Edit3 className="w-3.5 h-3.5" />
                Editable & Re-validatable
              </span>
            )}
          </div>

          <form onSubmit={handleRevalidate} className="space-y-3">
            <div className="divide-y divide-slate-200 border border-slate-200 rounded-xl overflow-hidden">
              {(scan.extracted_fields || []).map((f) => {
                const isLow = f.needs_manual_verify && !f.is_manually_verified;
                const isViol = violatedFieldsSet.has(f.field_name);
                return (
                  <div
                    key={f.id}
                    onMouseEnter={() => setHoveredField(f.field_name)}
                    onMouseLeave={() => setHoveredField(null)}
                    className={`p-3 transition-colors ${
                      hoveredField === f.field_name
                        ? "bg-blue-50/70"
                        : isLow
                        ? "bg-amber-50/50"
                        : "bg-white"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                      <span className="text-xs font-bold text-slate-800">{f.display_label}</span>
                      <div className="flex items-center gap-1.5">
                        {f.panel_type && (
                          <span className="text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                            {f.panel_type}
                          </span>
                        )}
                        <span
                          className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                            f.confidence < 0.7 ? "bg-amber-100 text-amber-900" : "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {Math.round(f.confidence * 100)}% conf
                        </span>
                        {f.is_manually_verified ? (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">
                            Manually Verified
                          </span>
                        ) : isLow ? (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-amber-200 text-amber-950">
                            Manual Verify
                          </span>
                        ) : isViol ? (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-red-100 text-red-800">
                            Flagged
                          </span>
                        ) : (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">
                            OK
                          </span>
                        )}
                      </div>
                    </div>

                    {canEditFields ? (
                      <input
                        type="text"
                        value={fieldEdits[f.field_name] ?? ""}
                        onChange={(e) =>
                          setFieldEdits({ ...fieldEdits, [f.field_name]: e.target.value })
                        }
                        placeholder="Not detected — enter declaration text manually"
                        className="w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-600 outline-none bg-white"
                      />
                    ) : (
                      <div className="text-xs text-slate-700 font-medium">
                        {f.edited_value || f.extracted_value || (
                          <span className="text-red-600 italic">Not detected on label</span>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {canEditFields && (
              <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 pt-2">
                <div className="sm:w-48">
                  <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                    Real Pack Width (mm)
                  </label>
                  <input
                    type="number"
                    step="0.5"
                    min="10"
                    value={packWidthEdit}
                    onChange={(e) => setPackWidthEdit(e.target.value)}
                    placeholder="e.g., 140"
                    className="w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg"
                  />
                </div>
                <button
                  type="submit"
                  disabled={revalidating}
                  className="inline-flex items-center justify-center gap-2 px-4 py-2 bg-blue-700 hover:bg-blue-800 disabled:opacity-60 text-white text-xs font-semibold rounded-lg shadow"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${revalidating ? "animate-spin" : ""}`} />
                  {revalidating ? "Revalidating..." : "Save Edits & Re-run Validation"}
                </button>
              </div>
            )}
          </form>
        </div>
      </div>

      {/* Violations List */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h2 className="text-base font-bold text-slate-900 mb-3">
          Flagged Rule Violations ({scan.violations?.length || 0})
        </h2>
        {scan.violations?.length > 0 ? (
          <div className="space-y-3">
            {scan.violations.map((v) => (
              <div
                key={v.id}
                className="border border-slate-200 rounded-xl p-4 bg-slate-50/70 flex flex-col md:flex-row md:items-start justify-between gap-3"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge severity={v.severity} />
                    <span className="font-mono text-xs font-semibold text-slate-600">{v.rule_id}</span>
                    <span className="text-xs font-semibold px-2 py-0.5 rounded bg-blue-100 text-blue-900">
                      {v.legal_reference}
                    </span>
                    <h3 className="text-sm font-bold text-slate-900">{v.rule_name}</h3>
                  </div>
                  <p className="text-xs text-slate-700 leading-relaxed">{v.explanation}</p>
                  {v.remediation && (
                    <p className="text-xs text-slate-500 flex items-start gap-1 pt-0.5">
                      <Info className="w-3.5 h-3.5 shrink-0 mt-0.5 text-blue-600" />
                      <span>
                        <strong>Remediation:</strong> {v.remediation}
                      </span>
                    </p>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="flex items-center gap-2 text-sm text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-xl p-4">
            <CheckCircle2 className="w-5 h-5 text-emerald-600" />
            <span>All mandatory Legal Metrology (Packaged Commodities) Rules, 2011 checks passed!</span>
          </div>
        )}
      </div>

      {/* Officer Action Workflow + History & Audit Trail */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Enforcement Action Card */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Gavel className="w-4 h-4 text-amber-600" />
              Enforcement Action Workflow
            </h2>
            <ActionStatusBadge status={scan.action_status} />
          </div>

          {canTakeAction ? (
            <>
              <form onSubmit={handleOfficerAction} className="space-y-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Action Status
                  </label>
                  <select
                    value={actionStatus}
                    onChange={(e) => setActionStatus(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
                  >
                    <option value="Pending">Pending</option>
                    <option value="Warning Issued">Warning Issued</option>
                    <option value="Notice Issued">Notice Issued</option>
                    <option value="Fine Imposed">Fine Imposed</option>
                    <option value="Resolved">Resolved</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Officer Remarks
                  </label>
                  <textarea
                    rows={3}
                    value={actionRemarks}
                    onChange={(e) => setActionRemarks(e.target.value)}
                    placeholder="Record compounding fee, warning notice ref, or resolution details..."
                    className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
                  />
                </div>

                <button
                  type="submit"
                  disabled={savingAction}
                  className="w-full py-2 px-4 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg"
                >
                  {savingAction ? "Saving Action..." : "Update Enforcement Status"}
                </button>
              </form>

              <div className="pt-3 border-t border-slate-200">
                <div className="text-xs font-bold text-slate-700 mb-2">
                  Generate Draft Show-Cause Notice
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      downloadProtectedFile(
                        `/api/scans/${scan.id}/notice/pdf`,
                        `draft_notice_scan_${scan.id}.pdf`
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-red-300 bg-red-50 hover:bg-red-100 text-red-800 text-xs font-semibold"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Draft Notice (PDF)
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      downloadProtectedFile(
                        `/api/scans/${scan.id}/notice/docx`,
                        `draft_notice_scan_${scan.id}.docx`
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-blue-300 bg-blue-50 hover:bg-blue-100 text-blue-800 text-xs font-semibold"
                  >
                    <FileText className="w-3.5 h-3.5" />
                    Draft Notice (Word)
                  </button>
                </div>
              </div>
            </>
          ) : (
            <div className="text-xs text-slate-600 space-y-2 bg-slate-50 p-3 rounded-xl border border-slate-200">
              <div>
                <strong>Current Action Status:</strong> {scan.action_status}
              </div>
              <div>
                <strong>Officer Remarks:</strong> {scan.action_remarks || "No remarks recorded yet."}
              </div>
              <div className="text-[11px] text-slate-400">
                Only Enforcement Officers and Admins can update action statuses or issue notices.
              </div>
            </div>
          )}
        </div>

        {/* Compliance History & Audit Trail */}
        <div className="lg:col-span-7 space-y-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <History className="w-4 h-4 text-blue-600" />
                Product / Brand Compliance History
              </h2>
              {history?.is_repeat_offender && (
                <span className="inline-flex items-center gap-1 text-xs font-bold text-red-700 bg-red-50 px-2.5 py-0.5 rounded-full border border-red-200">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  {history.brand_non_compliant_count} Non-Compliant Scans
                </span>
              )}
            </div>

            {history?.history?.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                    <tr>
                      <th className="py-2 px-2">Scan</th>
                      <th className="py-2 px-2">Product</th>
                      <th className="py-2 px-2">State</th>
                      <th className="py-2 px-2">Status</th>
                      <th className="py-2 px-2">Score</th>
                      <th className="py-2 px-2">Date</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {history.history.slice(0, 6).map((h) => (
                      <tr key={h.id} className={h.is_current ? "bg-blue-50/50 font-semibold" : ""}>
                        <td className="py-2 px-2">
                          <Link to={`/scans/${h.id}`} className="text-blue-700 hover:underline">
                            #{h.id} {h.is_current ? "(Current)" : ""}
                          </Link>
                        </td>
                        <td className="py-2 px-2">{h.product_name}</td>
                        <td className="py-2 px-2">{h.location_state}</td>
                        <td className="py-2 px-2">
                          <OverallStatusBadge status={h.overall_status} />
                        </td>
                        <td className="py-2 px-2">{h.compliance_score}/100</td>
                        <td className="py-2 px-2 text-slate-500">
                          {new Date(h.created_at).toLocaleDateString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-500">No prior scans found for this brand/product.</p>
            )}
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2 mb-3">
              <Clock className="w-4 h-4 text-slate-600" />
              Audit Trail
            </h2>
            <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
              {(scan.audit_logs || []).map((log) => (
                <div key={log.id} className="text-xs border-l-2 border-blue-600 pl-3 py-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-slate-800">{log.action}</span>
                    <span className="text-[11px] text-slate-400">
                      {new Date(log.created_at).toLocaleString()}
                    </span>
                  </div>
                  <div className="text-slate-600 mt-0.5">
                    By <strong>{log.user_name || `User #${log.user_id}`}</strong> ({log.user_role || "staff"})
                    {log.previous_status || log.new_status ? (
                      <span>
                        {" "}
                        • {log.previous_status || "Initial"} → <strong>{log.new_status}</strong>
                      </span>
                    ) : null}
                  </div>
                  {log.remarks && <div className="text-slate-500 italic mt-0.5">{log.remarks}</div>}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
