import React, { useState } from "react";
import { AlertTriangle, RefreshCw, CheckSquare, Square } from "lucide-react";
import { api } from "../api";

const SEV_STYLE = {
  HIGH: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  MEDIUM: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  LOW: "bg-sky-500/15 text-sky-300 border-sky-500/40",
};

export default function InconsistenciesTab({ caseData, inconsistencies, onRefresh }) {
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");

  const handleAnalyze = async () => {
    setError("");
    setRunning(true);
    try {
      await api.analyzeInconsistencies(caseData.id);
      await onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const handleToggleVerify = async (inc) => {
    setError("");
    try {
      await api.verifyInconsistency(caseData.id, inc.id, !inc.is_verified_by_io);
      await onRefresh();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-400" />
            Witness Statement Inconsistency Detection ({inconsistencies.length} Flagged)
          </h3>
          <p className="text-xs text-slate-400 mt-0.5">
            Side-by-side comparison across all uploaded witness statements highlighting timeline, vehicle, weapon, and suspect count contradictions.
          </p>
        </div>
        <button
          onClick={handleAnalyze}
          disabled={running}
          className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 disabled:opacity-50 text-white text-xs font-semibold"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${running ? "animate-spin" : ""}`} />
          {running ? "Comparing Statements..." : "Re-Run Side-by-Side Comparison"}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs">
          {error}
        </div>
      )}

      {inconsistencies.length === 0 ? (
        <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-10 text-center text-xs text-slate-400">
          No witness contradictions detected yet. Upload at least 2 witness statements and run comparison.
        </div>
      ) : (
        <div className="space-y-3.5">
          {inconsistencies.map((inc) => (
            <div
              key={inc.id}
              className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <span className={`px-2 py-0.5 rounded border text-[10px] font-bold ${SEV_STYLE[inc.severity] || SEV_STYLE.MEDIUM}`}>
                    {inc.severity} SEVERITY
                  </span>
                  <h4 className="text-sm font-bold text-slate-100">{inc.topic}</h4>
                </div>

                <button
                  onClick={() => handleToggleVerify(inc)}
                  className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-xs font-medium transition ${
                    inc.is_verified_by_io
                      ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                      : "bg-[#121d33] border-[#273c63] text-slate-300 hover:text-white"
                  }`}
                >
                  {inc.is_verified_by_io ? (
                    <CheckSquare className="w-4 h-4 text-emerald-400" />
                  ) : (
                    <Square className="w-4 h-4 text-slate-400" />
                  )}
                  <span>{inc.is_verified_by_io ? "IO Verified" : "Mark IO Verified"}</span>
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-lg bg-[#080e1a] border border-[#1c2c4a]">
                  <div className="font-semibold text-sky-300 mb-1">{inc.witness_a_name}</div>
                  <p className="text-slate-200 italic">"{inc.witness_a_quote}"</p>
                  <div className="text-[10px] font-mono text-slate-500 mt-1.5">
                    Ref: {inc.witness_a_source}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#080e1a] border border-[#1c2c4a]">
                  <div className="font-semibold text-amber-300 mb-1">{inc.witness_b_name}</div>
                  <p className="text-slate-200 italic">"{inc.witness_b_quote}"</p>
                  <div className="text-[10px] font-mono text-slate-500 mt-1.5">
                    Ref: {inc.witness_b_source}
                  </div>
                </div>
              </div>

              <p className="text-xs text-slate-300 bg-[#111b2e] px-3 py-2 rounded-lg border border-[#1e2d4a]">
                <b className="text-slate-100">Conflict Analysis:</b> {inc.explanation}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
