# CrimeLens AI – Intelligent Police Investigation System

A production-ready, multi-tenant, zero-trust law enforcement investigation platform combining **strict police-station isolation**, **3-layer guarded RAG**, **OpenCV CCTV frame analysis**, **PyMuPDF forensic document parsing**, **NetworkX + React Flow entity graphs**, **timeline blind-spot detection**, **witness contradiction analysis**, and **ReportLab PDF dossier export**.

---

## Architecture & Security Highlights

1. **Closed-Whitelist Police Station Access (No Public Signup)**
   - Public registration is completely disabled.
   - **Two-Layer Authentication**: Officers authenticate with an **Authorized Station Code**, **Station Access Key**, **Officer Badge ID**, and **Personal Password** (all secrets hashed with `bcrypt`).
   - Issues short-lived JWTs carrying `officer_id`, `badge_id`, `role`, `station_id`, and `station_code`.
   - Locks accounts for **15 minutes after 5 failed attempts** and records every event in `audit_logs`.
   - **RBAC**:
     - `SUPER_ADMIN`: Authorizes/revokes stations, rotates station keys, inspects global audit logs (cannot view/alter raw case evidence).
     - `STATION_SHO`: Manages officers within their own `station_id`, assigns cases, approves & locks final investigation dossiers.
     - `INVESTIGATING_OFFICER`: Views, uploads, and analyzes only cases belonging to their `station_id` and assigned to them.
   - **Strict Tenant Isolation**: Every SQL query, ChromaDB metadata filter (`station_id` + `case_id`), and upload directory (`uploads/{station_id}/{case_id}/`) derives `station_id` strictly from the verified JWT.

2. **Guarded RAG Investigation Chatbot (3-Layer Firewall)**
   - **Layer 1 (Input Firewall)**: Blocks prompt injections, jailbreaks, credential/system-prompt extraction, cross-station probing, and off-topic/legal-verdict queries.
   - **Layer 2 (Tenant-Scoped Retrieval)**: Queries ChromaDB strictly filtered by `station_id` and `case_id` with a minimum cosine similarity threshold. Returns an immediate insufficient-evidence message if nothing qualifies.
   - **Layer 3 (Strict Prompt & Citation Verification)**: Calls Gemini (`temperature=0.0`) with `<VERIFIED_CASE_EVIDENCE>` XML context and enforces post-generation regex verification ensuring every factual statement carries `[Source: <filename>, Page/Timestamp: <X>]`.

3. **Live Gemini API vs. Demo Mode**
   - Uses the official `google-genai` Python SDK reading `GEMINI_API_KEY` and `GEMINI_MODEL` (default `gemini-3.8-flash`, easily swappable to `gemini-4-neon` or `gemini-4-carbon`) from `.env`.
   - If `GEMINI_API_KEY` is blank/missing, the app runs deterministically in **Demo Mode** and displays `"Demo Mode (Add GEMINI_API_KEY to .env)"` in the security header; when configured, it displays `"Live Gemini API Active"`.

---

## Setup & Running Locally

### 1. Environment Configuration
Copy `.env.example` to `.env` in the project root (`crimelens-ai/.env`):
```bash
cp .env.example .env
```
To enable **Live Gemini API**, edit `.env` and add your key (and optionally change `GEMINI_MODEL`):
```env
GEMINI_API_KEY=your_google_gemini_api_key_here
GEMINI_MODEL=gemini-3.8-flash
JWT_SECRET_KEY=replace-with-a-strong-random-secret
DATABASE_URL=sqlite:///./crimelens.db
```

### 2. Backend Setup & Seed Data
```powershell
cd backend
python -m venv --system-site-packages .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# Seed Department HQ, 2 isolated police stations, cases, FIRs, witness conflicts & CCTV frames
python seed.py

# Start FastAPI server on port 8000
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

### 4. Run Automated Security & Feature Tests
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

---

## Pre-Seeded Authorized Station Demo Credentials

| Role | Station Code | Station Access Key | Officer Badge ID | Password | Scope |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `SUPER_ADMIN` | `HQ-DEPT` | `HQ-KEY-2026-ALPHA` | `BADGE-HQ-001` | `HqAdmin@2026` | Station Whitelist & Global Audit Logs |
| `STATION_SHO` | `PS-VJA-CENTRAL` | `VJA-KEY-7741-BRAVO` | `SHO-VJA-101` | `ShoVja@2026` | Vijayawada Central Officers, Cases & Approvals |
| `INVESTIGATING_OFFICER` | `PS-VJA-CENTRAL` | `VJA-KEY-7741-BRAVO` | `IO-VJA-204` | `IoVja@2026` | Assigned Case `VJA-FIR-2026-0118` |
| `STATION_SHO` | `PS-HYD-CYBER` | `HYD-KEY-9920-DELTA` | `SHO-HYD-301` | `ShoHyd@2026` | Hyderabad Cyber Officers, Cases & Approvals |
| `INVESTIGATING_OFFICER` | `PS-HYD-CYBER` | `HYD-KEY-9920-DELTA` | `IO-HYD-408` | `IoHyd@2026` | Assigned Case `HYD-CYB-2026-0509` |
