import React from "react";
import { Camera, AlertCircle, UserCheck, Car } from "lucide-react";
import { getToken } from "../api";

export default function CCTVTab({ cctvLogs }) {
  const token = getToken();

  return (
    <div className="space-y-4">
      <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <Camera className="w-4 h-4 text-sky-400" />
            CCTV Footage & Crime Scene Vision Logs ({cctvLogs.length} Frames)
          </h3>
          <p className="text-xs text-slate-400 mt-0.5">
            Key frames extracted via OpenCV and analyzed via Gemini Vision (or local CV heuristic in Demo Mode). All frames are indexed into tenant-isolated ChromaDB.
          </p>
        </div>
      </div>

      {cctvLogs.length === 0 ? (
        <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-10 text-center text-xs text-slate-400">
          No CCTV clips or crime scene images uploaded yet. Use the Evidence & Entities tab to upload an image or video.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {cctvLogs.map((log) => (
            <div
              key={log.id}
              className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl overflow-hidden flex flex-col"
            >
              <div className="relative bg-black h-48 flex items-center justify-center border-b border-[#1e2d4a]">
                <img
                  src={`${log.frame_url}?token=${encodeURIComponent(token)}`}
                  alt={`Frame ${log.frame_number}`}
                  className="w-full h-full object-cover"
                />
                <span className="absolute top-2 left-2 px-2 py-0.5 rounded bg-black/75 border border-emerald-500/40 text-emerald-300 font-mono text-[11px] font-semibold">
                  Frame #{log.frame_number} • {log.timestamp_label}
                </span>
                <span className="absolute top-2 right-2 px-2 py-0.5 rounded bg-black/75 border border-blue-500/40 text-blue-300 font-mono text-[10px]">
                  Conf: {(log.confidence * 100).toFixed(0)}%
                </span>
              </div>

              <div className="p-4 space-y-2.5 text-xs flex-1">
                <p className="text-slate-200 leading-relaxed">{log.summary}</p>

                <div className="flex flex-wrap gap-1.5">
                  {log.persons_detected.map((p, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-sky-500/15 border border-sky-500/30 text-sky-300 text-[10px]"
                    >
                      <UserCheck className="w-3 h-3" /> {p}
                    </span>
                  ))}
                  {log.vehicles_detected.map((v, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[10px]"
                    >
                      <Car className="w-3 h-3" /> {v}
                    </span>
                  ))}
                </div>

                {log.clothing_notes && (
                  <div className="text-[11px] text-slate-400">
                    <b className="text-slate-300">Clothing:</b> {log.clothing_notes}
                  </div>
                )}
                {log.anomalies && (
                  <div className="flex items-start gap-1.5 text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/25 rounded p-2">
                    <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                    <span>{log.anomalies}</span>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
