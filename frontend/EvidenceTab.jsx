import React, { useState } from "react";
import { UploadCloud, FileText, Tag, User, Car, MapPin, ShieldAlert, Phone, Clock } from "lucide-react";
import { api } from "../api";

const ENTITY_META = {
  PERSON: { icon: User, color: "text-sky-300 bg-sky-500/15 border-sky-500/30" },
  VEHICLE: { icon: Car, color: "text-amber-300 bg-amber-500/15 border-amber-500/30" },
  LOCATION: { icon: MapPin, color: "text-emerald-300 bg-emerald-500/15 border-emerald-500/30" },
  WEAPON: { icon: ShieldAlert, color: "text-rose-300 bg-rose-500/15 border-rose-500/30" },
  PHONE: { icon: Phone, color: "text-purple-300 bg-purple-500/15 border-purple-500/30" },
  DATETIME: { icon: Clock, color: "text-slate-300 bg-slate-500/15 border-slate-500/30" },
};

export default function EvidenceTab({ caseData, evidence, entities, onRefresh }) {
  const [fileType, setFileType] = useState("FIR_PDF");
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [entityFilter, setEntityFilter] = useState("ALL");

  const isLocked = caseData.status === "LOCKED_APPROVED";

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) return;
    setError("");
    setUploading(true);
    try {
      await api.uploadEvidence(caseData.id, fileType, selectedFile);
      setSelectedFile(null);
      e.target.reset();
      await onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const filteredEntities =
    entityFilter === "ALL"
      ? entities
      : entities.filter((ent) => ent.entity_type === entityFilter);

  return (
    <div className="space-y-5">
      {/* Upload Bar */}
      <form
        onSubmit={handleUpload}
        className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4 flex flex-wrap items-end gap-3"
      >
        <div className="flex-1 min-w-[200px]">
          <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">
            Evidence Classification
          </label>
          <select
            disabled={isLocked}
            value={fileType}
            onChange={(e) => setFileType(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-[#080d18] border border-[#24375a] text-xs text-slate-100"
          >
            <option value="FIR_PDF">FIR Document (PDF / TXT)</option>
            <option value="FORENSIC_PDF">Forensic / Lab Report (PDF / TXT)</option>
            <option value="WITNESS_STATEMENT">Witness Statement (TXT / PDF)</option>
            <option value="CRIME_SCENE_IMAGE">Crime Scene Image (JPG / PNG)</option>
            <option value="CCTV_VIDEO">CCTV Footage Clip (MP4 / AVI)</option>
          </select>
        </div>

        <div className="flex-[2] min-w-[240px]">
          <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1">
            Select Case File (Stored isolated in uploads/{caseData.station_id}/{caseData.id}/)
          </label>
          <input
            type="file"
            disabled={isLocked}
            onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
            className="w-full text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:bg-blue-600/20 file:text-blue-300 hover:file:bg-blue-600/30"
          />
        </div>

        <button
          type="submit"
          disabled={isLocked || !selectedFile || uploading}
          className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white text-xs font-semibold"
        >
          <UploadCloud className="w-4 h-4" />
          {uploading ? "Ingesting & Extracting..." : isLocked ? "Case Locked" : "Upload & Analyze"}
        </button>
      </form>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Uploaded Evidence Files */}
        <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4">
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2 mb-3">
            <FileText className="w-4 h-4 text-blue-400" />
            Verified Evidence Repository ({evidence.length})
          </h3>
          <div className="space-y-2.5 max-h-[460px] overflow-y-auto pr-1">
            {evidence.map((ev) => (
              <div
                key={ev.id}
                className="p-3 rounded-lg bg-[#090f1d] border border-[#1d2e4c] space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-xs text-slate-100 truncate">
                    {ev.filename}
                  </span>
                  <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-500/15 text-blue-300 border border-blue-500/30 shrink-0">
                    {ev.file_type}
                  </span>
                </div>
                <p className="text-[11px] text-slate-400 line-clamp-3 whitespace-pre-line">
                  {ev.raw_text_preview || "Media file processed via OpenCV/Vision pipeline."}
                </p>
                <div className="text-[10px] text-slate-500 font-mono">
                  Pages/Sections: {ev.page_count} • Uploaded {new Date(ev.uploaded_at).toLocaleString()}
                </div>
              </div>
            ))}
            {evidence.length === 0 && (
              <p className="text-xs text-slate-500 py-6 text-center">
                No evidence files uploaded for this case yet.
              </p>
            )}
          </div>
        </div>

        {/* Extracted Structured Entities */}
        <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
              <Tag className="w-4 h-4 text-emerald-400" />
              Extracted Forensic Entities ({filteredEntities.length})
            </h3>
            <select
              value={entityFilter}
              onChange={(e) => setEntityFilter(e.target.value)}
              className="px-2 py-1 rounded bg-[#080d18] border border-[#24375a] text-[11px] text-slate-200"
            >
              <option value="ALL">All Types</option>
              <option value="PERSON">Persons</option>
              <option value="VEHICLE">Vehicles</option>
              <option value="LOCATION">Locations</option>
              <option value="WEAPON">Weapons</option>
              <option value="PHONE">Phone Numbers</option>
              <option value="DATETIME">Dates / Times</option>
            </select>
          </div>

          <div className="space-y-2 max-h-[460px] overflow-y-auto pr-1">
            {filteredEntities.map((ent) => {
              const meta = ENTITY_META[ent.entity_type] || ENTITY_META.DATETIME;
              const Icon = meta.icon;
              return (
                <div
                  key={ent.id}
                  className="p-2.5 rounded-lg bg-[#090f1d] border border-[#1d2e4c] flex items-start gap-2.5"
                >
                  <span className={`px-2 py-1 rounded border text-[10px] font-bold flex items-center gap-1 shrink-0 ${meta.color}`}>
                    <Icon className="w-3 h-3" />
                    {ent.entity_type}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-semibold text-slate-100">{ent.value}</div>
                    {ent.context_snippet && (
                      <div className="text-[11px] text-slate-400 mt-0.5 line-clamp-2">
                        {ent.context_snippet}
                      </div>
                    )}
                    <div className="text-[10px] font-mono text-sky-400 mt-0.5">
                      Source: {ent.source_ref}
                    </div>
                  </div>
                </div>
              );
            })}
            {filteredEntities.length === 0 && (
              <p className="text-xs text-slate-500 py-6 text-center">
                No extracted entities match this filter.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
