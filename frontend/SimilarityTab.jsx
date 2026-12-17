import React from "react";
import { GitCompare, Shield, Lock } from "lucide-react";

export default function SimilarityTab({ similarCases }) {
  return (
    <div className="space-y-4">
      <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4">
        <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
          <GitCompare className="w-4 h-4 text-purple-400" />
          Historical & Unsolved Case Similarity Analysis
        </h3>
        <p className="text-xs text-slate-400 mt-0.5">
          Compares Modus Operandi (MO), crime type, weapon signature, and location markers against historical unsolved cases. Cross-station matches automatically redact restricted PII and station identities.
        </p>
      </div>

      {similarCases.length === 0 ? (
        <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-10 text-center text-xs text-slate-400">
          No historical unsolved cases met the MO similarity threshold.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {similarCases.map((m, idx) => (
            <div
              key={idx}
              className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-sky-300">
                      {m.reference_code}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold border ${
                        m.is_same_station
                          ? "bg-blue-500/15 text-blue-300 border-blue-500/35"
                          : "bg-purple-500/15 text-purple-300 border-purple-500/35"
                      }`}
                    >
                      {m.is_same_station ? <Shield className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
                      {m.is_same_station ? "Same Station Archive" : "Anonymized Cross-Station MO"}
                    </span>
                  </div>
                  <div className="text-xs font-semibold text-slate-200 mt-1">
                    {m.crime_type} • {m.incident_period}
                  </div>
                </div>

                <div className="text-right">
                  <div className="text-lg font-extrabold text-emerald-400">
                    {m.similarity_percent}%
                  </div>
                  <div className="text-[10px] text-slate-400 uppercase">MO Match</div>
                </div>
              </div>

              <p className="text-xs text-slate-300 bg-[#080e1a] p-2.5 rounded-lg border border-[#1c2c4a]">
                {m.modus_operandi_pattern}
              </p>

              <div className="flex flex-wrap gap-1.5">
                {m.shared_attributes.map((attr, i) => (
                  <span
                    key={i}
                    className="px-2 py-0.5 rounded bg-[#142038] border border-[#24375a] text-[10px] text-slate-200"
                  >
                    {attr}
                  </span>
                ))}
              </div>

              <div className="text-[11px] text-slate-400 flex items-center justify-between border-t border-[#1e2d4a] pt-2">
                <span>Region: {m.region_hint}</span>
                <span className="italic text-[10px] text-slate-500">{m.privacy_notice}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
