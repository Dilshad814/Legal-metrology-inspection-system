import React from "react";

export function OverallStatusBadge({ status }) {
  const map = {
    COMPLIANT: "bg-emerald-100 text-emerald-800 border-emerald-300",
    "NON-COMPLIANT": "bg-red-100 text-red-800 border-red-300",
    "NEEDS REVIEW": "bg-amber-100 text-amber-800 border-amber-300",
  };
  const cls = map[status] || "bg-slate-100 text-slate-700 border-slate-300";
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cls}`}>
      {status}
    </span>
  );
}

export function SeverityBadge({ severity }) {
  const s = (severity || "").toLowerCase();
  const map = {
    critical: "bg-red-600 text-white",
    major: "bg-orange-500 text-white",
    minor: "bg-amber-100 text-amber-900 border border-amber-300",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-bold uppercase tracking-wide ${map[s] || "bg-slate-200 text-slate-800"}`}>
      {s}
    </span>
  );
}

export function ActionStatusBadge({ status }) {
  const map = {
    Pending: "bg-slate-100 text-slate-700 border-slate-300",
    "Warning Issued": "bg-amber-100 text-amber-800 border-amber-300",
    "Notice Issued": "bg-orange-100 text-orange-800 border-orange-300",
    "Fine Imposed": "bg-red-100 text-red-800 border-red-300",
    Resolved: "bg-emerald-100 text-emerald-800 border-emerald-300",
  };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-medium border ${map[status] || "bg-slate-100 text-slate-700"}`}>
      {status}
    </span>
  );
}
