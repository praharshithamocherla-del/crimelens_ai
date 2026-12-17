import React, { useMemo, useState } from "react";
import { ReactFlow, Background, Controls, MiniMap } from "@xyflow/react";
import { Network, FileText, Quote } from "lucide-react";

const NODE_COLORS = {
  CASE: { bg: "#1e3a8a", border: "#60a5fa", text: "#eff6ff" },
  EVIDENCE: { bg: "#0f2942", border: "#38bdf8", text: "#e0f2fe" },
  PERSON: { bg: "#1e293b", border: "#818cf8", text: "#e0e7ff" },
  VEHICLE: { bg: "#422006", border: "#f59e0b", text: "#fef3c7" },
  LOCATION: { bg: "#064e3b", border: "#34d399", text: "#d1fae5" },
  WEAPON: { bg: "#4c0519", border: "#fb7185", text: "#ffe4e6" },
  PHONE: { bg: "#3b0764", border: "#c084fc", text: "#f3e8ff" },
};

export default function EvidenceGraphTab({ graphData }) {
  const [selectedNode, setSelectedNode] = useState(null);

  const styledNodes = useMemo(() => {
    return (graphData?.nodes || []).map((n) => {
      const etype = n.data?.kind === "CASE" ? "CASE" : n.data?.kind === "EVIDENCE" ? "EVIDENCE" : n.data?.entity_type;
      const theme = NODE_COLORS[etype] || NODE_COLORS.PERSON;
      return {
        ...n,
        style: {
          background: theme.bg,
          color: theme.text,
          border: `1.5px solid ${theme.border}`,
          borderRadius: "10px",
          padding: "8px 10px",
          fontSize: "11px",
          fontWeight: 600,
          minWidth: 140,
          boxShadow: "0 6px 18px rgba(0,0,0,0.45)",
        },
      };
    });
  }, [graphData]);

  const styledEdges = useMemo(() => {
    return (graphData?.edges || []).map((e) => ({
      ...e,
      style: {
        stroke: e.animated ? "#f59e0b" : "#3b82f6",
        strokeWidth: e.animated ? 1.8 : 1.3,
      },
      labelStyle: { fill: "#94a3b8", fontSize: 9 },
      labelBgStyle: { fill: "#0a101d", fillOpacity: 0.85 },
    }));
  }, [graphData]);

  return (
    <div className="space-y-4">
      <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <Network className="w-4 h-4 text-sky-400" />
            Interactive Evidence Relationship Graph
          </h3>
          <p className="text-xs text-slate-400 mt-0.5">
            Click any suspect, witness, vehicle, weapon, location, or evidence node to inspect linked documents and citations.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 text-[11px] font-mono">
          <span className="px-2 py-1 rounded bg-[#111b2e] border border-[#24375a] text-slate-300">
            Nodes: {graphData?.stats?.total_nodes || 0}
          </span>
          <span className="px-2 py-1 rounded bg-[#111b2e] border border-[#24375a] text-slate-300">
            Edges: {graphData?.stats?.total_edges || 0}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 h-[540px] bg-[#070b14] border border-[#1e2d4a] rounded-xl overflow-hidden">
          <ReactFlow
            nodes={styledNodes}
            edges={styledEdges}
            fitView
            onNodeClick={(_, node) => setSelectedNode(node)}
          >
            <Background color="#1e2d4a" gap={20} />
            <Controls className="!bg-[#111b2e] !border-[#24375a] !text-slate-200" />
            <MiniMap
              nodeColor="#3b82f6"
              maskColor="rgba(7, 11, 20, 0.78)"
              style={{ background: "#0d1424", border: "1px solid #1e2d4a" }}
            />
          </ReactFlow>
        </div>

        {/* Node Citation Inspector */}
        <div className="bg-[#0d1424] border border-[#1e2d4a] rounded-xl p-4 flex flex-col">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300 mb-3 border-b border-[#1e2d4a] pb-2">
            Node Citation & Document Inspector
          </h4>

          {!selectedNode ? (
            <div className="flex-1 flex items-center justify-center text-center text-xs text-slate-500 px-4">
              Select any node on the interactive graph to view its linked evidence documents, citations, and context snippets.
            </div>
          ) : (
            <div className="space-y-3 text-xs overflow-y-auto max-h-[460px]">
              <div>
                <span className="px-2 py-0.5 rounded bg-blue-500/15 border border-blue-500/40 text-blue-300 text-[10px] font-bold">
                  {selectedNode.data.entity_type || selectedNode.data.kind}
                </span>
                <h5 className="text-sm font-bold text-white mt-1.5">{selectedNode.data.label}</h5>
                <p className="text-[11px] text-slate-400">
                  Connections: {selectedNode.data.degree} • Centrality: {selectedNode.data.centrality}
                </p>
              </div>

              <div>
                <div className="text-[11px] font-semibold text-slate-300 flex items-center gap-1.5 mb-1.5">
                  <FileText className="w-3.5 h-3.5 text-sky-400" />
                  Linked Evidence Documents
                </div>
                <div className="space-y-1">
                  {(selectedNode.data.documents || []).map((doc, idx) => (
                    <div
                      key={idx}
                      className="px-2.5 py-1.5 rounded bg-[#090f1d] border border-[#1d2e4c] font-mono text-[11px] text-sky-300"
                    >
                      {doc}
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div className="text-[11px] font-semibold text-slate-300 flex items-center gap-1.5 mb-1.5">
                  <Quote className="w-3.5 h-3.5 text-emerald-400" />
                  Verified Citations
                </div>
                <div className="space-y-1.5">
                  {(selectedNode.data.citations || []).map((cit, idx) => (
                    <div
                      key={idx}
                      className="px-2.5 py-1.5 rounded bg-[#090f1d] border border-[#1d2e4c] text-[11px] text-emerald-300"
                    >
                      {cit}
                    </div>
                  ))}
                </div>
              </div>

              {(selectedNode.data.snippets || []).length > 0 && (
                <div>
                  <div className="text-[11px] font-semibold text-slate-300 mb-1">
                    Source Excerpts
                  </div>
                  <div className="space-y-1.5">
                    {selectedNode.data.snippets.map((snip, idx) => (
                      <p
                        key={idx}
                        className="p-2 rounded bg-[#080d18] border border-[#1b2944] text-[11px] text-slate-300 italic"
                      >
                        "{snip}"
                      </p>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
