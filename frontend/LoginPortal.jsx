import React, { useState } from "react";
import { ShieldAlert, Lock, KeyRound, Building2, BadgeCheck, ChevronDown, ChevronUp, AlertTriangle } from "lucide-react";
import { api } from "../api";

const DEMO_PROFILES = [
  {
    label: "Department HQ (SUPER_ADMIN)",
    station_code: "HQ-DEPT",
    station_access_key: "HQ-KEY-2026-ALPHA",
    badge_id: "BADGE-HQ-001",
    password: "HqAdmin@2026",
  },
  {
    label: "Vijayawada Central — SHO",
    station_code: "PS-VJA-CENTRAL",
    station_access_key: "VJA-KEY-7741-BRAVO",
    badge_id: "SHO-VJA-101",
    password: "ShoVja@2026",
  },
  {
    label: "Vijayawada Central — IO",
    station_code: "PS-VJA-CENTRAL",
    station_access_key: "VJA-KEY-7741-BRAVO",
    badge_id: "IO-VJA-204",
    password: "IoVja@2026",
  },
  {
    label: "Hyderabad Cyber — SHO",
    station_code: "PS-HYD-CYBER",
    station_access_key: "HYD-KEY-9920-DELTA",
    badge_id: "SHO-HYD-301",
    password: "ShoHyd@2026",
  },
  {
    label: "Hyderabad Cyber — IO",
    station_code: "PS-HYD-CYBER",
    station_access_key: "HYD-KEY-9920-DELTA",
    badge_id: "IO-HYD-408",
    password: "IoHyd@2026",
  },
];

export default function LoginPortal({ systemStatus, onLoginSuccess }) {
  const [stationCode, setStationCode] = useState("");
  const [stationKey, setStationKey] = useState("");
  const [badgeId, setBadgeId] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [showDemo, setShowDemo] = useState(true);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.login({
        station_code: stationCode,
        station_access_key: stationKey,
        badge_id: badgeId,
        password,
      });
      onLoginSuccess(res);
    } catch (err) {
      setError(err.message || "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  const applyDemo = (p) => {
    setStationCode(p.station_code);
    setStationKey(p.station_access_key);
    setBadgeId(p.badge_id);
    setPassword(p.password);
    setError("");
  };

  return (
    <div className="min-h-[calc(100vh-58px)] flex items-center justify-center p-4 bg-[radial-gradient(ellipse_at_top,_rgba(30,58,138,0.22),_#070b14_70%)]">
      <div className="w-full max-w-xl bg-[#0d1424] border border-[#1e2d4a] rounded-xl shadow-2xl overflow-hidden">
        {/* Top Restricted Banner */}
        <div className="bg-rose-950/40 border-b border-rose-500/30 px-5 py-3 flex items-center gap-2.5">
          <ShieldAlert className="w-5 h-5 text-rose-400 shrink-0" />
          <div>
            <p className="text-xs font-bold tracking-wider uppercase text-rose-300">
              Restricted Law Enforcement Portal — Closed Whitelist Only
            </p>
            <p className="text-[11px] text-rose-200/75">
              Public signup is disabled. Two-layer Station Key + Officer Badge authentication required.
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                Authorized Station Code
              </label>
              <div className="relative">
                <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  required
                  value={stationCode}
                  onChange={(e) => setStationCode(e.target.value)}
                  placeholder="e.g. PS-VJA-CENTRAL"
                  className="w-full pl-9 pr-3 py-2 bg-[#080d18] border border-[#24375a] rounded-lg text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                Station Access Key
              </label>
              <div className="relative">
                <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="password"
                  required
                  value={stationKey}
                  onChange={(e) => setStationKey(e.target.value)}
                  placeholder="Station Secret Key"
                  className="w-full pl-9 pr-3 py-2 bg-[#080d18] border border-[#24375a] rounded-lg text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                Officer Badge ID
              </label>
              <div className="relative">
                <BadgeCheck className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  required
                  value={badgeId}
                  onChange={(e) => setBadgeId(e.target.value)}
                  placeholder="e.g. IO-VJA-204"
                  className="w-full pl-9 pr-3 py-2 bg-[#080d18] border border-[#24375a] rounded-lg text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
                Personal Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Officer Password"
                  className="w-full pl-9 pr-3 py-2 bg-[#080d18] border border-[#24375a] rounded-lg text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500"
                />
              </div>
            </div>
          </div>

          {error && (
            <div className="flex items-start gap-2 p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs">
              <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white font-semibold text-sm tracking-wide transition shadow-lg shadow-blue-900/30"
          >
            {loading ? "Verifying Station & Officer Credentials..." : "Authenticate & Enter Command Center"}
          </button>

          <p className="text-[11px] text-center text-slate-400">
            All login attempts are cryptographically logged. 5 failed attempts trigger a 15-minute account lockout.
          </p>
        </form>

        {/* Demo Credentials Drawer */}
        <div className="border-t border-[#1e2d4a] bg-[#090f1d] px-6 py-3">
          <button
            type="button"
            onClick={() => setShowDemo(!showDemo)}
            className="w-full flex items-center justify-between text-xs font-semibold text-slate-300 hover:text-white"
          >
            <span>Seeded Demo Credentials (Click to Auto-Fill)</span>
            {showDemo ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </button>
          {showDemo && (
            <div className="mt-2.5 grid grid-cols-1 sm:grid-cols-2 gap-2">
              {DEMO_PROFILES.map((p) => (
                <button
                  key={p.badge_id}
                  type="button"
                  onClick={() => applyDemo(p)}
                  className="text-left p-2 rounded-md bg-[#111b2e] hover:bg-[#16233b] border border-[#223557] transition"
                >
                  <div className="text-[11px] font-semibold text-blue-300">{p.label}</div>
                  <div className="text-[10px] font-mono text-slate-400 mt-0.5">
                    {p.station_code} • {p.badge_id}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
