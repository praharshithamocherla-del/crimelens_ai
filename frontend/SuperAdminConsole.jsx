import React, { useEffect, useState } from "react";
import { Building2, KeyRound, ShieldCheck, ShieldOff, RefreshCw, ScrollText, Plus, Copy, Check } from "lucide-react";
import { api } from "../api";

export default function SuperAdminConsole() {
  const [stations, setStations] = useState([]);
  const [logs, setLogs] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [stationFilter, setStationFilter] = useState("");
  const [generatedKeyBanner, setGeneratedKeyBanner] = useState(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    station_code: "",
    station_name: "",
    district: "",
    sho_badge_id: "",
    sho_full_name: "",
    sho_password: "",
  });

  const loadData = async () => {
    try {
      const [st, al] = await Promise.all([
        api.listStations(),
        api.getAuditLogs({ status_filter: statusFilter, station_code: stationFilter }),
      ]);
      setStations(st);
      setLogs(al);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
  }, [statusFilter, stationFilter]);

  const handleCreateStation = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const res = await api.createStation({
        station_code: form.station_code,
        station_name: form.station_name,
        district: form.district,
        sho_badge_id: form.sho_badge_id || null,
        sho_full_name: form.sho_full_name || null,
        sho_password: form.sho_password || null,
      });
      setGeneratedKeyBanner({
        station_code: res.station.station_code,
        key: res.generated_station_access_key,
        sho: res.sho_created_badge_id,
      });
      setForm({
        station_code: "",
        station_name: "",
        district: "",
        sho_badge_id: "",
        sho_full_name: "",
        sho_password: "",
      });
      loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleToggleStation = async (id) => {
    setError("");
    try {
      await api.toggleStation(id);
      loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleResetKey = async (id) => {
    setError("");
    try {
      const res = await api.resetStationKey(id);
      setGeneratedKeyBanner({
        station_code: res.station_code,
        key: res.new_station_access_key,
      });
      loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const copyKey = (txt) => {
    navigator.clipboard.writeText(txt);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="max-w-[1600px] mx-auto p-4 sm:p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4">
        <div>
          <h1 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-blue-400" />
            Department HQ — Station Whitelist & Global Audit Console
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Super Admin controls station authorization and inspects immutable audit trails. Raw case evidence remains strictly isolated and inaccessible to HQ.
          </p>
        </div>
        <button
          onClick={loadData}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#15223b] hover:bg-[#1c2d4d] border border-[#29406b] text-xs font-medium text-slate-200"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh Console
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs">
          {error}
        </div>
      )}

      {generatedKeyBanner && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/40 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs">
            <span className="font-bold text-emerald-300 uppercase tracking-wider">
              Station Access Key Issued ({generatedKeyBanner.station_code}):
            </span>
            <span className="ml-2 font-mono text-sm text-white bg-black/40 px-2.5 py-1 rounded border border-emerald-500/30">
              {generatedKeyBanner.key}
            </span>
            {generatedKeyBanner.sho && (
              <span className="ml-2 text-emerald-200">
                • Initial SHO Badge: <b>{generatedKeyBanner.sho}</b>
              </span>
            )}
          </div>
          <button
            onClick={() => copyKey(generatedKeyBanner.key)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold"
          >
            {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
            {copied ? "Copied" : "Copy Key"}
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Authorize New Station Form */}
        <form
          onSubmit={handleCreateStation}
          className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-5 space-y-3"
        >
          <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <Plus className="w-4 h-4 text-blue-400" />
            Authorize New Police Station
          </h2>
          <input
            required
            placeholder="Station Code (e.g. PS-GNT-WEST)"
            value={form.station_code}
            onChange={(e) => setForm({ ...form, station_code: e.target.value })}
            className="w-full px-3 py-2 rounded-lg bg-[#080d18] border border-[#24375a] text-xs text-slate-100"
          />
          <input
            required
            placeholder="Station Name"
            value={form.station_name}
            onChange={(e) => setForm({ ...form, station_name: e.target.value })}
            className="w-full px-3 py-2 rounded-lg bg-[#080d18] border border-[#24375a] text-xs text-slate-100"
          />
          <input
            required
            placeholder="District / Commissionerate"
            value={form.district}
            onChange={(e) => setForm({ ...form, district: e.target.value })}
            className="w-full px-3 py-2 rounded-lg bg-[#080d18] border border-[#24375a] text-xs text-slate-100"
          />
          <div className="pt-2 border-t border-[#1e2d4a]">
            <p className="text-[11px] font-semibold text-slate-400 mb-2">
              Optional Initial Station House Officer (SHO)
            </p>
            <div className="space-y-2">
              <input
                placeholder="SHO Badge ID (e.g. SHO-GNT-101)"
                value={form.sho_badge_id}
                onChange={(e) => setForm({ ...form, sho_badge_id: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-[#080d18] border border-[#24375a] text-xs text-slate-100"
              />
              <input
                placeholder="SHO Full Name"
                value={form.sho_full_name}
                onChange={(e) => setForm({ ...form, sho_full_name: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-[#080d18] border border-[#24375a] text-xs text-slate-100"
              />
              <input
                type="password"
                placeholder="SHO Initial Password (min 6 chars)"
                value={form.sho_password}
                onChange={(e) => setForm({ ...form, sho_password: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-[#080d18] border border-[#24375a] text-xs text-slate-100"
              />
            </div>
          </div>
          <button
            type="submit"
            className="w-full py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
          >
            Authorize & Generate Station Key
          </button>
        </form>

        {/* Whitelisted Stations Table */}
        <div className="lg:col-span-2 bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-5">
          <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2 mb-3">
            <Building2 className="w-4 h-4 text-sky-400" />
            Authorized Police Stations Whitelist ({stations.length})
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-[11px] uppercase text-slate-400 border-b border-[#1e2d4a]">
                <tr>
                  <th className="py-2 pr-3">Code</th>
                  <th className="py-2 pr-3">Station & District</th>
                  <th className="py-2 pr-3">Officers / Cases</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Controls</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#17233b]">
                {stations.map((st) => (
                  <tr key={st.id} className="hover:bg-[#111b2e]/70">
                    <td className="py-2.5 pr-3 font-mono font-semibold text-sky-300">
                      {st.station_code}
                    </td>
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-slate-100">{st.station_name}</div>
                      <div className="text-[11px] text-slate-400">{st.district}</div>
                    </td>
                    <td className="py-2.5 pr-3 text-slate-300">
                      {st.officer_count} officers • {st.case_count} cases
                    </td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                          st.is_active
                            ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
                            : "bg-rose-500/15 text-rose-300 border-rose-500/40"
                        }`}
                      >
                        {st.is_active ? "AUTHORIZED" : "REVOKED"}
                      </span>
                    </td>
                    <td className="py-2.5 text-right space-x-1.5 whitespace-nowrap">
                      <button
                        onClick={() => handleResetKey(st.id)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#16233b] hover:bg-[#1e3152] border border-[#2a426e] text-slate-200 text-[11px]"
                      >
                        <KeyRound className="w-3 h-3" />
                        Rotate Key
                      </button>
                      {st.station_code !== "HQ-DEPT" && (
                        <button
                          onClick={() => handleToggleStation(st.id)}
                          className={`inline-flex items-center gap-1 px-2 py-1 rounded border text-[11px] font-medium ${
                            st.is_active
                              ? "bg-rose-500/15 hover:bg-rose-500/25 border-rose-500/40 text-rose-300"
                              : "bg-emerald-500/15 hover:bg-emerald-500/25 border-emerald-500/40 text-emerald-300"
                          }`}
                        >
                          {st.is_active ? <ShieldOff className="w-3 h-3" /> : <ShieldCheck className="w-3 h-3" />}
                          {st.is_active ? "Revoke" : "Activate"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Global Audit Log Viewer */}
      <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <h2 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <ScrollText className="w-4 h-4 text-amber-400" />
            Global Security & Investigation Audit Logs
          </h2>
          <div className="flex items-center gap-2">
            <input
              placeholder="Filter Station Code..."
              value={stationFilter}
              onChange={(e) => setStationFilter(e.target.value)}
              className="px-2.5 py-1 rounded bg-[#080d18] border border-[#24375a] text-xs text-slate-200"
            />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-2.5 py-1 rounded bg-[#080d18] border border-[#24375a] text-xs text-slate-200"
            >
              <option value="">All Statuses</option>
              <option value="SUCCESS">SUCCESS</option>
              <option value="DENIED">DENIED</option>
              <option value="LOCKED">LOCKED</option>
            </select>
          </div>
        </div>
        <div className="overflow-x-auto max-h-[380px] overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-[#0d1424] text-[11px] uppercase text-slate-400 border-b border-[#1e2d4a]">
              <tr>
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Station</th>
                <th className="py-2 pr-3">Badge</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#17233b]">
              {logs.map((log) => (
                <tr key={log.id} className="hover:bg-[#111b2e]/60">
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-400 whitespace-nowrap">
                    {new Date(log.timestamp).toLocaleString()}
                  </td>
                  <td className="py-2 pr-3 font-mono text-sky-300">{log.station_code || "-"}</td>
                  <td className="py-2 pr-3 font-mono text-slate-200">{log.badge_id || "-"}</td>
                  <td className="py-2 pr-3 font-semibold text-slate-200">{log.action}</td>
                  <td className="py-2 pr-3">
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                        log.status === "SUCCESS"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : log.status === "LOCKED"
                          ? "bg-amber-500/20 text-amber-300"
                          : "bg-rose-500/20 text-rose-300"
                      }`}
                    >
                      {log.status}
                    </span>
                  </td>
                  <td className="py-2 text-slate-300">{log.details}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
