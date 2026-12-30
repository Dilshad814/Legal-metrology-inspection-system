import React, { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  FileImage,
  Info,
  Loader2,
  Star,
  Trash2,
  UploadCloud,
} from "lucide-react";
import apiClient from "../api/client";

const INDIAN_STATES = [
  "Delhi",
  "Maharashtra",
  "Karnataka",
  "Tamil Nadu",
  "Gujarat",
  "Uttar Pradesh",
  "West Bengal",
  "Rajasthan",
  "Telangana",
  "Kerala",
  "Punjab",
  "Haryana",
  "Madhya Pradesh",
  "Bihar",
  "Odisha",
  "Other",
];

const ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

const PIPELINE_STEPS = [
  "Uploading package images & validating format",
  "Running OpenCV preprocessing (grayscale, denoise, deskew, CLAHE)",
  "Extracting English & Hindi text via EasyOCR",
  "Evaluating declarations against rules.json (2011 Rules)",
];

export default function NewScanPage() {
  const navigate = useNavigate();
  const labelInputRef = useRef(null);
  const evidenceInputRef = useRef(null);

  const [images, setImages] = useState([]); // { id, file, previewUrl, panelType }
  const [principalId, setPrincipalId] = useState(null);
  const [dragActive, setDragActive] = useState(false);

  const [form, setForm] = useState({
    product_name: "",
    brand: "",
    category: "food",
    batch_no: "",
    location_state: "Delhi",
    real_pack_width_mm: "",
    notes: "",
  });

  const [error, setError] = useState("");
  const [processing, setProcessing] = useState(false);
  const [stepIdx, setStepIdx] = useState(0);

  const addFiles = (fileList, defaultPanel = "front") => {
    setError("");
    const incoming = Array.from(fileList || []);
    const validated = [];

    for (const file of incoming) {
      const extOk = /\.(jpe?g|png|webp)$/i.test(file.name);
      if (!ALLOWED_TYPES.includes(file.type) && !extOk) {
        setError(`Unsupported file '${file.name}'. Only JPG, PNG, and WEBP are allowed.`);
        return;
      }
      if (file.size > MAX_SIZE_BYTES) {
        setError(`File '${file.name}' exceeds the 10 MB per-file limit.`);
        return;
      }
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      const assignedPanel =
        defaultPanel === "evidence"
          ? "evidence"
          : images.length === 0 && validated.length === 0
          ? "front"
          : images.length + validated.length === 1
          ? "back"
          : "side";
      validated.push({
        id,
        file,
        previewUrl: URL.createObjectURL(file),
        panelType: assignedPanel,
      });
    }

    setImages((prev) => {
      const next = [...prev, ...validated];
      if (!principalId && next.length > 0) {
        const firstNonEvidence = next.find((x) => x.panelType !== "evidence") || next[0];
        setPrincipalId(firstNonEvidence.id);
      }
      return next;
    });
  };

  const removeImage = (id) => {
    setImages((prev) => {
      const target = prev.find((x) => x.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      const next = prev.filter((x) => x.id !== id);
      if (principalId === id) {
        const fallback = next.find((x) => x.panelType !== "evidence") || next[0];
        setPrincipalId(fallback ? fallback.id : null);
      }
      return next;
    });
  };

  const updatePanelType = (id, panelType) => {
    setImages((prev) => prev.map((img) => (img.id === id ? { ...img, panelType } : img)));
    if (panelType === "front") {
      setPrincipalId(id);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    addFiles(e.dataTransfer.files, "front");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    if (images.length === 0) {
      setError("Please upload at least one package label image.");
      return;
    }
    if (!form.product_name.trim() || !form.brand.trim()) {
      setError("Product name and Brand are required.");
      return;
    }

    setProcessing(true);
    setStepIdx(0);

    const timer = setInterval(() => {
      setStepIdx((prev) => (prev < PIPELINE_STEPS.length - 1 ? prev + 1 : prev));
    }, 1800);

    try {
      const fd = new FormData();
      fd.append("product_name", form.product_name.trim());
      fd.append("brand", form.brand.trim());
      fd.append("category", form.category);
      if (form.batch_no.trim()) fd.append("batch_no", form.batch_no.trim());
      fd.append("location_state", form.location_state);
      if (form.real_pack_width_mm) fd.append("real_pack_width_mm", form.real_pack_width_mm);
      if (form.notes.trim()) fd.append("notes", form.notes.trim());

      const pIdx = Math.max(
        0,
        images.findIndex((img) => img.id === principalId)
      );
      fd.append("principal_index", String(pIdx));
      fd.append("panel_types", JSON.stringify(images.map((img) => img.panelType)));

      for (const img of images) {
        fd.append("files", img.file);
      }

      const res = await apiClient.post("/api/scans", fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });

      clearInterval(timer);
      navigate(`/scans/${res.data.id}`);
    } catch (err) {
      clearInterval(timer);
      setError(err.response?.data?.detail || "Scan processing failed. Please try again.");
      setProcessing(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">New Package Label Inspection</h1>
          <p className="text-sm text-slate-500">
            Upload front, back, and side images of a packaged commodity to verify Legal Metrology (PC) Rules, 2011 compliance.
          </p>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 bg-red-50 border border-red-200 text-red-800 rounded-xl p-4 text-sm">
          <AlertCircle className="w-5 h-5 shrink-0 mt-0.5 text-red-600" />
          <span>{error}</span>
        </div>
      )}

      {processing && (
        <div className="bg-blue-950 text-white rounded-2xl p-6 shadow-lg border border-blue-800">
          <div className="flex items-center gap-3 mb-4">
            <Loader2 className="w-6 h-6 animate-spin text-amber-400" />
            <div>
              <h3 className="font-bold text-base">Analyzing Package Declarations...</h3>
              <p className="text-xs text-blue-200">
                Running OpenCV preprocessing, bilingual EasyOCR (English + Hindi), and rules.json validation
              </p>
            </div>
          </div>
          <div className="space-y-2.5">
            {PIPELINE_STEPS.map((label, idx) => {
              const done = idx < stepIdx;
              const current = idx === stepIdx;
              return (
                <div key={label} className="flex items-center gap-3 text-sm">
                  {done ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                  ) : current ? (
                    <Loader2 className="w-4 h-4 animate-spin text-amber-400 shrink-0" />
                  ) : (
                    <span className="w-4 h-4 rounded-full border border-blue-600 shrink-0" />
                  )}
                  <span className={done ? "text-emerald-200" : current ? "text-white font-semibold" : "text-blue-300/60"}>
                    {label}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <form onSubmit={handleSubmit} className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Image Upload & Panel Selection */}
        <div className="lg:col-span-7 space-y-5">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-slate-900">1. Label Panel Images</h2>
              <span className="text-xs text-slate-500">JPG, PNG, WEBP • Max 10 MB each</span>
            </div>

            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              onClick={() => labelInputRef.current?.click()}
              className={`border-2 border-dashed rounded-xl p-7 text-center cursor-pointer transition-colors ${
                dragActive
                  ? "border-blue-600 bg-blue-50"
                  : "border-slate-300 hover:border-blue-500 hover:bg-slate-50"
              }`}
            >
              <UploadCloud className="w-10 h-10 text-blue-600 mx-auto mb-2" />
              <div className="text-sm font-semibold text-slate-800">
                Drag & drop package photos here, or click to browse
              </div>
              <div className="text-xs text-slate-500 mt-1">
                Upload Front (Principal Display Panel), Back, and Side labels together
              </div>
              <input
                ref={labelInputRef}
                type="file"
                multiple
                accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => addFiles(e.target.files, "front")}
              />
            </div>

            <div className="mt-3 flex items-center justify-between bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5">
              <div className="flex items-center gap-2 text-xs text-slate-600">
                <Camera className="w-4 h-4 text-slate-500" />
                <span>Need to attach shelf tag, invoice, or extra evidence photos?</span>
              </div>
              <button
                type="button"
                onClick={() => evidenceInputRef.current?.click()}
                className="text-xs font-semibold text-blue-700 hover:text-blue-900 whitespace-nowrap"
              >
                + Attach Evidence
              </button>
              <input
                ref={evidenceInputRef}
                type="file"
                multiple
                accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => addFiles(e.target.files, "evidence")}
              />
            </div>

            {/* Image Previews */}
            {images.length > 0 && (
              <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
                {images.map((img) => {
                  const isPdp = img.id === principalId;
                  return (
                    <div
                      key={img.id}
                      className={`rounded-xl border p-3 transition-all ${
                        isPdp ? "border-blue-600 ring-2 ring-blue-100 bg-blue-50/30" : "border-slate-200 bg-white"
                      }`}
                    >
                      <div className="relative h-40 bg-slate-100 rounded-lg overflow-hidden mb-2.5">
                        <img
                          src={img.previewUrl}
                          alt={img.file.name}
                          className="w-full h-full object-contain"
                        />
                        {isPdp && (
                          <span className="absolute top-2 left-2 inline-flex items-center gap-1 bg-blue-700 text-white text-[10px] font-bold px-2 py-0.5 rounded shadow">
                            <Star className="w-3 h-3 fill-amber-300 text-amber-300" />
                            PRINCIPAL PANEL
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() => removeImage(img.id)}
                          className="absolute top-2 right-2 p-1.5 rounded-lg bg-white/90 text-red-600 hover:bg-red-50 shadow"
                          title="Remove image"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>

                      <div className="text-xs font-medium text-slate-700 truncate mb-2">
                        {img.file.name} ({(img.file.size / 1024 / 1024).toFixed(2)} MB)
                      </div>

                      <div className="flex items-center justify-between gap-2">
                        <select
                          value={img.panelType}
                          onChange={(e) => updatePanelType(img.id, e.target.value)}
                          className="text-xs border border-slate-300 rounded-md px-2 py-1 bg-white font-medium text-slate-700"
                        >
                          <option value="front">Front Panel</option>
                          <option value="back">Back Panel</option>
                          <option value="side">Side Panel</option>
                          <option value="evidence">Extra Evidence</option>
                        </select>

                        <button
                          type="button"
                          onClick={() => {
                            setPrincipalId(img.id);
                            if (img.panelType === "evidence") {
                              updatePanelType(img.id, "front");
                            }
                          }}
                          className={`text-[11px] font-semibold px-2.5 py-1 rounded-md border ${
                            isPdp
                              ? "bg-blue-700 text-white border-blue-700"
                              : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                          }`}
                        >
                          {isPdp ? "Front / PDP" : "Mark as PDP"}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {images.length === 0 && (
              <div className="mt-4 flex items-center gap-2 text-xs text-slate-400">
                <FileImage className="w-4 h-4" />
                <span>No images selected yet.</span>
              </div>
            )}
          </div>
        </div>

        {/* Right: Product Metadata Form */}
        <div className="lg:col-span-5">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
            <h2 className="text-base font-bold text-slate-900">2. Commodity Metadata</h2>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Product Name <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                required
                value={form.product_name}
                onChange={(e) => setForm({ ...form, product_name: e.target.value })}
                placeholder="e.g., Masala Roasted Peanuts"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-600 outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Brand <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={form.brand}
                  onChange={(e) => setForm({ ...form, brand: e.target.value })}
                  placeholder="e.g., QuickBite"
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-600 outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
                <select
                  value={form.category}
                  onChange={(e) => setForm({ ...form, category: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white focus:ring-2 focus:ring-blue-600 outline-none"
                >
                  <option value="food">Food</option>
                  <option value="cosmetic">Cosmetic</option>
                  <option value="electronics">Electronics</option>
                  <option value="other">Other</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Batch No.</label>
                <input
                  type="text"
                  value={form.batch_no}
                  onChange={(e) => setForm({ ...form, batch_no: e.target.value })}
                  placeholder="e.g., B2026-884"
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-600 outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">State / Location</label>
                <select
                  value={form.location_state}
                  onChange={(e) => setForm({ ...form, location_state: e.target.value })}
                  className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white focus:ring-2 focus:ring-blue-600 outline-none"
                >
                  {INDIAN_STATES.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Real Pack Width in mm <span className="text-slate-400 font-normal">(Optional)</span>
              </label>
              <input
                type="number"
                step="0.5"
                min="10"
                max="2000"
                value={form.real_pack_width_mm}
                onChange={(e) => setForm({ ...form, real_pack_width_mm: e.target.value })}
                placeholder="Leave blank to use default 120 mm ESTIMATE"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-600 outline-none"
              />
              <div className="mt-1 flex items-start gap-1.5 text-[11px] text-slate-500">
                <Info className="w-3.5 h-3.5 shrink-0 mt-0.5 text-blue-600" />
                <span>
                  Used to convert Net Quantity bounding box height from pixels to mm. If omitted, results are flagged as an ESTIMATE.
                </span>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Inspector Notes</label>
              <textarea
                rows={3}
                value={form.notes}
                onChange={(e) => setForm({ ...form, notes: e.target.value })}
                placeholder="Retail shop name, shelf observations, or sampling remarks..."
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-600 outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={processing}
              className="w-full py-3 px-4 bg-blue-700 hover:bg-blue-800 disabled:opacity-60 text-white font-semibold text-sm rounded-xl shadow transition-colors"
            >
              {processing ? "Processing Scan..." : "Run OCR & Compliance Check"}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
