import React from "react";
import { ShieldCheck, Radio, LogOut, BadgeCheck, Building2 } from "lucide-react";

export default function SecurityHeader({ officer, systemStatus, onLogout }) {
  const isLive = systemStatus?.ai_mode === "LIVE";

  return (
    <header className="sticky top-0 z-40 border-b border-[#1e2d4a] bg-[#0a1120]/95 backdrop-blur px-4 py-2.5">
      <div className="max-w-[1600px] mx-auto flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-blue-600/20 border border-blue-500/40 flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-blue-400" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold tracking-wide text-slate-100 text-sm sm:text-base">
                CRIMELENS AI
              </span>
              <span className="text-[10px] uppercase tracking-widest px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30 font-semibold">
                Zero-Trust Command
              </span>
            </div>
            <p className="text-[11px] text-slate-400">
              Intelligent Police Investigation System
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          {/* AI Mode Banner */}
          <div
            className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border font-medium ${
              isLive
                ? "bg-emerald-500/10 border-emerald-500/40 text-emerald-300"
                : "bg-amber-500/10 border-amber-500/40 text-amber-300"
            }`}
            title={`Configured Model: ${systemStatus?.gemini_model || "gemini-3.8-flash"}`}
          >
            <Radio className={`w-3.5 h-3.5 ${isLive ? "animate-pulse text-emerald-400" : "text-amber-400"}`} />
            <span>{systemStatus?.ai_banner || "Demo Mode (Add GEMINI_API_KEY to .env)"}</span>
          </div>

          {officer && (
            <>
              <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-[#111b2e] border border-[#24375a] text-slate-200">
                <Building2 className="w-3.5 h-3.5 text-sky-400" />
                <span className="font-semibold text-sky-300">{officer.station_code}</span>
                <span className="text-slate-400 hidden md:inline">• {officer.station_name}</span>
              </div>

              <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-[#111b2e] border border-[#24375a] text-slate-200">
                <BadgeCheck className="w-3.5 h-3.5 text-emerald-400" />
                <span className="font-mono font-semibold">{officer.badge_id}</span>
                <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] font-semibold text-blue-300 border border-slate-700">
                  {officer.role}
                </span>
              </div>

              <button
                onClick={onLogout}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/40 text-rose-300 font-medium transition"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Logout</span>
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
