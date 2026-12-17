const API_BASE = "/api";

export function getToken() {
  return localStorage.getItem("crimelens_token") || "";
}

export function setToken(token) {
  if (token) {
    localStorage.setItem("crimelens_token", token);
  } else {
    localStorage.removeItem("crimelens_token");
  }
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) return null;

  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/pdf")) {
    if (!res.ok) throw new Error("Failed to export PDF report.");
    return res.blob();
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  getSystemStatus: () => request("/auth/system-status"),
  login: (payload) =>
    request("/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  getMe: () => request("/auth/me"),

  // Super Admin
  listStations: () => request("/admin/stations"),
  createStation: (payload) =>
    request("/admin/stations", { method: "POST", body: JSON.stringify(payload) }),
  toggleStation: (stationId) =>
    request(`/admin/stations/${stationId}/toggle`, { method: "POST" }),
  resetStationKey: (stationId) =>
    request(`/admin/stations/${stationId}/reset-key`, { method: "POST" }),
  getAuditLogs: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
    ).toString();
    return request(`/admin/audit-logs${qs ? `?${qs}` : ""}`);
  },

  // Station SHO
  listOfficers: () => request("/station/officers"),
  createOfficer: (payload) =>
    request("/station/officers", { method: "POST", body: JSON.stringify(payload) }),
  toggleOfficer: (officerId) =>
    request(`/station/officers/${officerId}/toggle`, { method: "POST" }),

  // Cases
  listCases: () => request("/cases"),
  createCase: (payload) =>
    request("/cases", { method: "POST", body: JSON.stringify(payload) }),
  assignCase: (caseId, assignedOfficerId) =>
    request(`/cases/${caseId}/assign`, {
      method: "POST",
      body: JSON.stringify({ assigned_officer_id: assignedOfficerId }),
    }),
  approveCase: (caseId) =>
    request(`/cases/${caseId}/approve`, { method: "POST" }),

  // Evidence, Entities, CCTV
  listEvidence: (caseId) => request(`/cases/${caseId}/evidence`),
  uploadEvidence: (caseId, fileType, file) => {
    const fd = new FormData();
    fd.append("file_type", fileType);
    fd.append("file", file);
    return request(`/cases/${caseId}/evidence/upload`, { method: "POST", body: fd });
  },
  listEntities: (caseId) => request(`/cases/${caseId}/entities`),
  listCCTVLogs: (caseId) => request(`/cases/${caseId}/cctv-logs`),

  // Inconsistencies
  listInconsistencies: (caseId) => request(`/cases/${caseId}/inconsistencies`),
  analyzeInconsistencies: (caseId) =>
    request(`/cases/${caseId}/inconsistencies/analyze`, { method: "POST" }),
  verifyInconsistency: (caseId, incId, verified) =>
    request(`/cases/${caseId}/inconsistencies/${incId}/verify`, {
      method: "PATCH",
      body: JSON.stringify({ is_verified_by_io: verified }),
    }),

  // Timeline, Graph, Similarity, Chat, PDF
  getTimeline: (caseId) => request(`/cases/${caseId}/timeline`),
  reconstructTimeline: (caseId) =>
    request(`/cases/${caseId}/timeline/reconstruct`, { method: "POST" }),
  getGraph: (caseId) => request(`/cases/${caseId}/graph`),
  getSimilarity: (caseId) => request(`/cases/${caseId}/similarity`),
  chatQuery: (caseId, query) =>
    request(`/cases/${caseId}/chat`, {
      method: "POST",
      body: JSON.stringify({ query }),
    }),
  exportPdf: (caseId) => request(`/cases/${caseId}/report/pdf`),
};
