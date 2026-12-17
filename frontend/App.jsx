import React, { useEffect, useState } from "react";
import { api, getToken, setToken } from "./api";
import SecurityHeader from "./components/SecurityHeader";
import LoginPortal from "./components/LoginPortal";
import SuperAdminConsole from "./components/SuperAdminConsole";
import CaseCommandCenter from "./components/CaseCommandCenter";

export default function App() {
  const [systemStatus, setSystemStatus] = useState(null);
  const [officer, setOfficer] = useState(null);
  const [checkingSession, setCheckingSession] = useState(true);

  useEffect(() => {
    const init = async () => {
      try {
        const status = await api.getSystemStatus();
        setSystemStatus(status);
      } catch {
        setSystemStatus({
          ai_mode: "DEMO",
          ai_banner: "Demo Mode (Add GEMINI_API_KEY to .env)",
          gemini_model: "gemini-3.8-flash",
        });
      }

      const token = getToken();
      if (token) {
        try {
          const me = await api.getMe();
          setOfficer(me);
        } catch {
          setToken("");
          setOfficer(null);
        }
      }
      setCheckingSession(false);
    };
    init();
  }, []);

  const handleLoginSuccess = (res) => {
    setToken(res.access_token);
    setOfficer(res.officer);
  };

  const handleLogout = () => {
    setToken("");
    setOfficer(null);
  };

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100">
      <SecurityHeader
        officer={officer}
        systemStatus={systemStatus}
        onLogout={handleLogout}
      />

      {checkingSession ? (
        <div className="p-12 text-center text-xs text-slate-400">
          Verifying Zero-Trust Police Session...
        </div>
      ) : !officer ? (
        <LoginPortal
          systemStatus={systemStatus}
          onLoginSuccess={handleLoginSuccess}
        />
      ) : officer.role === "SUPER_ADMIN" ? (
        <SuperAdminConsole />
      ) : (
        <CaseCommandCenter officer={officer} />
      )}
    </div>
  );
}
