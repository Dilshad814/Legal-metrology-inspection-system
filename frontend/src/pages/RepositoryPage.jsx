import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  Filter,
  RotateCcw,
  ShieldAlert,
} from "lucide-react";
import apiClient, { downloadProtectedFile } from "../api/client";
import { ActionStatusBadge, OverallStatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";

export default function RepositoryPage() {
  const { user } = useAuth();
  const [scans, setScans] = useState([]);
  const [loading, setLoading] = useState(true);

  const [filters, setFilters] = useState({
    product_name: "",
    brand: "",
    category: "",
    status: "",
    action_status: "",
    violation_type: "",
    inspector_id: "",
    date_from: "",
    date_to: "",
  });

  const fetchScans = async (activeFilters = filters) => {
    setLoading(true);
    try {
      const params = {};
      Object.entries(activeFilters).forEach(([k, v]) => {
        if (v !== "" && v !== null && v !== undefined) {
          params[k] = v;
        }
      });
      const res = await apiClient.get("/api/scans", { params });
      setScans(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchScans();
  }, []);

  const handleSearch = (e) => {
    e.preventDefault();
    fetchScans(filters);
  };

  const handleReset = () => {
    const empty = {
      product_name: "",
      brand: "",
      category: "",
      status: "",
      action_status: "",
      violation_type: "",
      inspector_id: "",
      date_from: "",
      date_to: "",
    };
    setFilters(empty);
    fetchScans(empty);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Inspection Repository & Search</h1>
          <p className="text-sm text-slate-500">
            {user?.role === "inspector"
              ? "Showing packaged commodity inspections uploaded by you."
              : "Search all inspections across states, brands, violation types, and enforcement statuses."}
          </p>
        </div>
        {(user?.role === "inspector" || user?.role === "admin") && (
          <Link
            to="/scan/new"
            className="inline-flex items-center justify-center px-4 py-2 rounded-lg bg-blue-700 hover:bg-blue-800 text-white text-xs font-semibold shadow-sm"
          >
            + New Label Scan
          </Link>
        )}
      </div>

      {/* Filters */}
      <form
        onSubmit={handleSearch}
        className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm space-y-3"
      >
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-500">
          <Filter className="w-3.5 h-3.5" />
          Filter Inspections
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <input
            type="text"
            placeholder="Product name..."
            value={filters.product_name}
            onChange={(e) => setFilters({ ...filters, product_name: e.target.value })}
            className="px-3 py-2 text-xs border border-slate-300 rounded-lg"
          />
          <input
            type="text"
            placeholder="Brand..."
            value={filters.brand}
            onChange={(e) => setFilters({ ...filters, brand: e.target.value })}
            className="px-3 py-2 text-xs border border-slate-300 rounded-lg"
          />
          <select
            value={filters.category}
            onChange={(e) => setFilters({ ...filters, category: e.target.value })}
            className="px-3 py-2 text-xs border border-slate-300 rounded-lg bg-white"
          >
            <option value="">All Categories</option>
            <option value="food">Food</option>
            <option value="cosmetic">Cosmetic</option>
            <option value="electronics">Electronics</option>
            <option value="other">Other</option>
          </select>
          <select
            value={filters.status}
            onChange={(e) => setFilters({ ...filters, status: e.target.value })}
            className="px-3 py-2 text-xs border border-slate-300 rounded-lg bg-white"
          >
            <option value="">All Compliance Statuses</option>
            <option value="COMPLIANT">COMPLIANT</option>
            <option value="NON-COMPLIANT">NON-COMPLIANT</option>
            <option value="NEEDS REVIEW">NEEDS REVIEW</option>
          </select>

          <select
            value={filters.action_status}
            onChange={(e) => setFilters({ ...filters, action_status: e.target.value })}
            className="px-3 py-2 text-xs border border-slate-300 rounded-lg bg-white"
          >
            <option value="">All Action Statuses</option>
            <option value="Pending">Pending</option>
            <option value="Warning Issued">Warning Issued</option>
            <option value="Notice Issued">Notice Issued</option>
            <option value="Fine Imposed">Fine Imposed</option>
            <option value="Resolved">Resolved</option>
          </select>

          <input
            type="text"
            placeholder="Violation type / rule (e.g. MRP, PIN, LM_CONS_001)..."
            value={filters.violation_type}
            onChange={(e) => setFilters({ ...filters, violation_type: e.target.value })}
            className="px-3 py-2 text-xs border border-slate-300 rounded-lg"
          />

          <div className="flex items-center gap-2">
            <input
              type="date"
              value={filters.date_from}
              onChange={(e) => setFilters({ ...filters, date_from: e.target.value })}
              className="w-full px-2.5 py-2 text-xs border border-slate-300 rounded-lg"
              title="From date"
            />
            <span className="text-xs text-slate-400">to</span>
            <input
              type="date"
              value={filters.date_to}
              onChange={(e) => setFilters({ ...filters, date_to: e.target.value })}
              className="w-full px-2.5 py-2 text-xs border border-slate-300 rounded-lg"
              title="To date"
            />
          </div>

          <div className="flex items-center gap-2">
            <button
              type="submit"
              className="flex-1 py-2 px-3 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg"
            >
              Apply Filters
            </button>
            <button
              type="button"
              onClick={handleReset}
              className="py-2 px-3 border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold rounded-lg inline-flex items-center gap-1"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Reset
            </button>
          </div>
        </div>
      </form>

      {/* Results Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 flex items-center justify-between bg-slate-50/70">
          <span className="text-xs font-semibold text-slate-600">
            Showing {scans.length} inspection record(s)
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="py-3 px-4 font-semibold">ID</th>
                <th className="py-3 px-4 font-semibold">Product & Brand</th>
                <th className="py-3 px-4 font-semibold">Category</th>
                <th className="py-3 px-4 font-semibold">State</th>
                <th className="py-3 px-4 font-semibold">Verdict</th>
                <th className="py-3 px-4 font-semibold">Score</th>
                <th className="py-3 px-4 font-semibold">Violations</th>
                <th className="py-3 px-4 font-semibold">Action Status</th>
                <th className="py-3 px-4 font-semibold">Inspector / Date</th>
                <th className="py-3 px-4 font-semibold text-right">Reports & Open</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={10} className="py-12 text-center text-slate-400">
                    Loading inspections...
                  </td>
                </tr>
              ) : scans.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-12 text-center text-slate-400">
                    No matching inspections found.
                  </td>
                </tr>
              ) : (
                scans.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3 px-4 font-mono font-semibold text-slate-700">#{s.id}</td>
                    <td className="py-3 px-4">
                      <div className="font-bold text-slate-900">{s.product_name}</div>
                      <div className="flex items-center gap-1.5 text-slate-500 mt-0.5">
                        <span>{s.brand}</span>
                        {s.is_repeat_offender && (
                          <span
                            className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-rose-100 text-rose-800 text-[10px] font-bold"
                            title="Brand has 2 or more non-compliant inspections"
                          >
                            <ShieldAlert className="w-3 h-3" />
                            Repeat Offender
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-4 capitalize text-slate-600">{s.category}</td>
                    <td className="py-3 px-4 text-slate-700">{s.location_state}</td>
                    <td className="py-3 px-4">
                      <OverallStatusBadge status={s.overall_status} />
                    </td>
                    <td className="py-3 px-4 font-bold text-slate-800">{s.compliance_score}/100</td>
                    <td className="py-3 px-4">
                      <span
                        className={`font-semibold ${
                          s.violations_count > 0 ? "text-red-600" : "text-emerald-600"
                        }`}
                      >
                        {s.violations_count}
                      </span>
                      {s.critical_count > 0 && (
                        <span className="ml-1 text-[10px] text-red-700">({s.critical_count} crit)</span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <ActionStatusBadge status={s.action_status} />
                    </td>
                    <td className="py-3 px-4 text-slate-500">
                      <div className="truncate max-w-[140px]">{s.inspector_name || `#${s.inspector_id}`}</div>
                      <div className="text-[11px]">{new Date(s.created_at).toLocaleDateString()}</div>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() =>
                            downloadProtectedFile(`/api/scans/${s.id}/report/pdf`, `legalmetro_scan_${s.id}.pdf`)
                          }
                          className="p-1.5 rounded border border-slate-200 hover:bg-red-50 text-red-700"
                          title="Download PDF"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            downloadProtectedFile(`/api/scans/${s.id}/report/xlsx`, `legalmetro_scan_${s.id}.xlsx`)
                          }
                          className="p-1.5 rounded border border-slate-200 hover:bg-emerald-50 text-emerald-700"
                          title="Download Excel"
                        >
                          <FileSpreadsheet className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            downloadProtectedFile(`/api/scans/${s.id}/report/docx`, `legalmetro_scan_${s.id}.docx`)
                          }
                          className="p-1.5 rounded border border-slate-200 hover:bg-blue-50 text-blue-700"
                          title="Download Word"
                        >
                          <FileText className="w-3.5 h-3.5" />
                        </button>
                        <Link
                          to={`/scans/${s.id}`}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-blue-700 hover:bg-blue-800 text-white font-semibold ml-1"
                        >
                          Open <ExternalLink className="w-3 h-3" />
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
