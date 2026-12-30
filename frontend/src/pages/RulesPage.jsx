import React, { useEffect, useState } from "react";
import { AlertCircle, BookOpen } from "lucide-react";
import apiClient from "../api/client";
import { SeverityBadge } from "../components/StatusBadge";

export default function RulesPage() {
  const [rulesData, setRulesData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiClient
      .get("/api/rules")
      .then((res) => setRulesData(res.data))
      .catch((err) => console.error(err))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="py-16 text-center text-sm text-slate-500">Loading rules.json...</div>;
  }

  if (!rulesData) {
    return <div className="py-16 text-center text-sm text-red-600">Unable to load rules.json.</div>;
  }

  const cfg = rulesData.config || {};
  const fontCfg = cfg.font_size_thresholds || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <BookOpen className="w-6 h-6 text-blue-700" />
          Configurable Rules Reference (rules.json)
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          All compliance checks, font thresholds, confidence cutoffs, and scoring deductions are driven solely by <code className="font-mono bg-slate-100 px-1.5 py-0.5 rounded">backend/rules.json</code> (v{rulesData.version}).
        </p>
      </div>

      {/* Config Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs font-bold uppercase text-slate-500">OCR & Readability Thresholds</div>
          <div className="mt-2 space-y-1 text-xs text-slate-700">
            <div>Low OCR Confidence Cutoff: <strong>{cfg.low_confidence_threshold}</strong></div>
            <div>Low Contrast Cutoff: <strong>{cfg.low_contrast_threshold}</strong></div>
            <div>Default Pack Width Assumption: <strong>{cfg.default_pack_width_mm} mm</strong></div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs font-bold uppercase text-slate-500">Compliance Score Deductions</div>
          <div className="mt-2 space-y-1 text-xs text-slate-700">
            <div>Base Score: <strong>{cfg.scoring?.base_score}</strong></div>
            <div>Critical: <strong>-{cfg.scoring?.deductions?.critical}</strong> pts</div>
            <div>Major: <strong>-{cfg.scoring?.deductions?.major}</strong> pts | Minor: <strong>-{cfg.scoring?.deductions?.minor}</strong> pts</div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs font-bold uppercase text-slate-500">Standard SI Units & Misleading Terms</div>
          <div className="mt-2 text-xs text-slate-700">
            <div>Standard Units: <strong>{(cfg.standard_si_units || []).join(", ")}</strong></div>
            <div className="mt-1 text-[11px] text-slate-500">
              Flagged phrases: {(cfg.misleading_phrases || []).slice(0, 6).join(", ")}...
            </div>
          </div>
        </div>
      </div>

      {/* Font Size Thresholds with Official Verification Notice */}
      <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4">
        <div className="flex items-start gap-2.5 text-xs text-amber-900">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
          <div>
            <strong>Configurable Font Height Thresholds Note:</strong> {fontCfg._comment}
          </div>
        </div>
        <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {(fontCfg.by_pack_size || []).map((tier) => (
            <div key={tier.label} className="bg-white rounded-xl border border-amber-200 p-3 text-xs">
              <div className="font-semibold text-slate-800">{tier.label}</div>
              <div className="text-blue-700 font-bold mt-1">Min Height: {tier.min_height_mm} mm</div>
            </div>
          ))}
        </div>
      </div>

      {/* Rules Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="py-3 px-4">Rule ID</th>
                <th className="py-3 px-4">Rule Name</th>
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Severity</th>
                <th className="py-3 px-4">Legal Reference</th>
                <th className="py-3 px-4">Description</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(rulesData.rules || []).map((r) => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className="py-3 px-4 font-mono font-semibold text-slate-700">{r.id}</td>
                  <td className="py-3 px-4 font-bold text-slate-900">{r.name}</td>
                  <td className="py-3 px-4 capitalize text-slate-600">{r.category}</td>
                  <td className="py-3 px-4">
                    <SeverityBadge severity={r.severity} />
                  </td>
                  <td className="py-3 px-4 font-semibold text-blue-800">{r.legal_reference}</td>
                  <td className="py-3 px-4 text-slate-600 max-w-md">{r.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
