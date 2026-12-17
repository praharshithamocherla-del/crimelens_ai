import React, { useState } from "react";
import { Clock, AlertOctagon, RefreshCw } from "lucide-react";
import { api } from "../api";

const SOURCE_BADGE = {
  FIR: "bg-blue-500/15 text-blue-300 border-blue-500/40",
  FORENSIC: "bg-purple-500/15 text-purple-300 border-purple-500/40",
  WITNESS: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  CCTV: "bg-sky-500/15 text-sky-300 border-sky-500/40",
  BLIND_SPOT: "bg-amber-500/20 text-amber-300 border-amber-500/50",
};

export default function TimelineTab({ caseData, timeline, onRefresh }) {
  const [rebuilding, setRebuilding] = useState(false);

  const handleRebuild = async () => {
    setRebuilding(true);
    try {
      await api.reconstructTimeline(caseData.id);
      await onRefresh();
    } finally {
      setRebuilding(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <Clock className="w-4 h-4 text-blue-400" />
            Chronological Event Timeline & Blind Spot Reconstruction
          </h3>
          <p className="text-xs text-slate-400 mt-0.5">
            Automatically merges FIR, forensic, witness, and CCTV timestamps and surfaces unaccounted time gaps (≥ 25 mins).
          </p>
        </div>
        <button
          onClick={handleRebuild}
          disabled={rebuilding}
          className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${rebuilding ? "animate-spin" : ""}`} />
          Reconstruct Timeline
        </button>
      </div>

      <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-5">
        {timeline.length === 0 ? (
          <p className="text-xs text-slate-400 text-center py-8">No timestamped events found yet.</p>
        ) : (
          <div className="relative pl-6 border-l-2 border-[#233554] space-y-4">
            {timeline.map((ev) => (
              <div key={ev.id} className="relative">
                <span
                  className={`absolute -left-[31px] top-2 w-3.5 h-3.5 rounded-full border-2 ${
                    ev.is_blind_spot
                      ? "bg-amber-500 border-amber-200 animate-pulse"
                      : "bg-blue-500 border-[#0d1424]"
                  }`}
                />
                <div
                  className={`p-3.5 rounded-xl border ${
                    ev.is_blind_spot
                      ? "bg-amber-500/10 border-amber-500/45"
                      : "bg-[#090f1d] border-[#1c2c4a]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-100">
                        {ev.display_time}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded border text-[10px] font-bold ${
                          SOURCE_BADGE[ev.source_type] || SOURCE_BADGE.FIR
                        }`}
                      >
                        {ev.is_blind_spot ? "UNACCOUNTED BLIND SPOT" : ev.source_type}
                      </span>
                    </div>
                    <span className="text-[11px] font-mono text-slate-400">{ev.source_ref}</span>
                  </div>
                  <div className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
                    {ev.is_blind_spot && <AlertOctagon className="w-4 h-4 text-amber-400 shrink-0" />}
                    <span>{ev.title}</span>
                  </div>
                  <p className="text-xs text-slate-300 mt-1">{ev.description}</p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
