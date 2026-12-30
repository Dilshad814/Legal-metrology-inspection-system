import React, { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  BarChart3,
  BookOpen,
  FileSearch,
  LogOut,
  Menu,
  ScanLine,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const navItems = [
    {
      to: "/dashboard",
      label: "Enforcement Dashboard",
      icon: BarChart3,
      roles: ["officer", "admin"],
    },
    {
      to: "/scan/new",
      label: "New Label Scan",
      icon: ScanLine,
      roles: ["inspector", "admin"],
    },
    {
      to: "/repository",
      label: "Scan Repository",
      icon: FileSearch,
      roles: ["inspector", "officer", "admin"],
    },
    {
      to: "/rules",
      label: "Rules Config (2011)",
      icon: BookOpen,
      roles: ["inspector", "officer", "admin"],
    },
    {
      to: "/admin",
      label: "User Management",
      icon: Users,
      roles: ["admin"],
    },
  ].filter((item) => item.roles.includes(user?.role));

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const roleBadgeColor = {
    inspector: "bg-sky-100 text-sky-800 border-sky-200",
    officer: "bg-amber-100 text-amber-900 border-amber-200",
    admin: "bg-purple-100 text-purple-800 border-purple-200",
  }[user?.role] || "bg-slate-100 text-slate-800";

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-slate-900 text-slate-100 flex flex-col transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-amber-500 flex items-center justify-center text-slate-950 font-bold shadow">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <div className="font-bold text-sm tracking-tight text-white">LegalMetro Checker</div>
              <div className="text-[11px] text-slate-400">Dept. of Consumer Affairs</div>
            </div>
          </div>
          <button
            className="lg:hidden text-slate-400 hover:text-white"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-blue-700 text-white shadow-sm"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`
                }
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800 bg-slate-950/40">
          <div className="text-xs font-semibold text-white truncate">{user?.full_name}</div>
          <div className="text-[11px] text-slate-400 truncate mt-0.5">{user?.department}</div>
          <div className="mt-2 flex items-center justify-between">
            <span className={`text-[11px] uppercase font-bold px-2 py-0.5 rounded border ${roleBadgeColor}`}>
              {user?.role}
            </span>
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 text-xs text-slate-300 hover:text-red-400 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              Logout
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-slate-200 px-4 lg:px-8 py-3 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-1.5 rounded-md text-slate-600 hover:bg-slate-100"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <span className="inline-block w-2 h-2 rounded-full bg-emerald-500" />
              <span className="font-medium text-slate-700">
                Legal Metrology (Packaged Commodities) Rules, 2011
              </span>
              <span className="hidden sm:inline text-slate-400">• Official Inspection Aid</span>
            </div>
          </div>
          <div className="text-xs text-slate-500 hidden md:block">
            Logged in as <span className="font-semibold text-slate-800">{user?.username}</span>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
