# Aegis Sight
### AI-Powered Visual Data Analytics and Business Intelligence Platform

Aegis Sight is an AI-powered workplace safety intelligence platform that combines computer vision, Personal Protective Equipment (PPE) detection, violation monitoring, document intelligence, and AI-assisted knowledge retrieval.

The platform helps workplace safety administrators analyze visual data, monitor PPE compliance, manage safety records, and retrieve information from workplace safety documents through a unified dashboard.

## Key Features

### 1. Visual Processing and PPE Detection
- Image and video-based PPE detection using YOLOv8.
- Detection of workplace safety equipment and potential PPE violations.
- Annotated detection results for visual inspection.
- Safety violation review and status management.
- Detection history and safety reporting.

### 2. Safety Management Dashboard
- Centralized workplace safety dashboard.
- Safety statistics and visual analytics.
- Violation monitoring and review workflows.
- Inspection and detection history.
- PDF and CSV report generation.

### 3. Multi-Organization Governance, RBAC & Auditing
- Multi-company tenant isolation across PPE jobs, violations, incidents, documents, vector embeddings, reports, and activity logs.
- Role-Based Access Control (RBAC): **Platform Super Admin**, **Organization Admin**, **Safety Officer**, **Supervisor**, and **Viewer**.
- Organization registration, multi-organization membership switching, and hashed expiring email invitations.
- Centralized permission enforcement in FastAPI dependencies plus role-aware frontend navigation and controls.
- JWT Bearer authentication (plus HttpOnly `SameSite=Lax` cookie for protected media routes), bcrypt password hashing, and password reset workflows.
- Dedicated Organization Admin Overview, User Management, Organization Settings, Activity/Audit Logs, and Platform Super Admin Console.
- Per-organization ChromaDB vector collections (`org_{id}_safety_chunks`) and isolated storage folders (`uploads/org_{id}`, `results/org_{id}`, `documents/org_{id}`, `logos/org_{id}`).

### 4. Document Intelligence
- Upload and manage workplace safety documents.
- Support for PDF, DOCX, TXT, and CSV documents.
- Document text extraction and processing.
- Document classification and knowledge management.
- Duplicate document detection using SHA-256 hashing.

### 5. AI-Powered Knowledge Retrieval
- Semantic document search.
- Vector storage using ChromaDB.
- Embedding generation using Sentence Transformers.
- Hybrid information retrieval.
- AI-assisted question answering using LangGraph and Google Gemini.
- Answer-quality evaluation and benchmarking.

## Technology Stack

| Component | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| Styling | Tailwind CSS |
| Charts | Recharts |
| Backend | Python, FastAPI |
| Database | SQLite, SQLAlchemy |
| Authentication | JWT, bcrypt |
| Computer Vision | YOLOv8, OpenCV |
| Machine Learning | NumPy, Sentence Transformers, Scikit-learn |
| AI Workflow | LangGraph, Google GenAI |
| Vector Database | ChromaDB |
| Reporting | ReportLab |
| Testing | Pytest, HTTPX |

## System Requirements

- Python 3.11 or 3.12
- Node.js 20 or later
- npm
- Git
- Windows, Linux, or macOS

A compatible PPE-trained YOLO model is required for PPE detection.

## Project Structure

```text
Aegis-Sight/
├── backend/
│   ├── app/
│   │   ├── routers/
│   │   ├── services/
│   │   │   └── agent/
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   └── security.py
│   ├── models/
│   ├── scripts/
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── context/
│   │   ├── layout/
│   │   └── pages/
│   ├── package.json
│   └── vite.config.ts
├── .gitignore
├── LICENSE
├── README.md
└── Start_Aegis_Sight.bat
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/MayurVidhate/Aegis_Sight-AI-Powered-Visual-Data-Analytics-and-Business-Intelligence-Platform.git
cd Aegis_Sight-AI-Powered-Visual-Data-Analytics-and-Business-Intelligence-Platform
```

### 2. Backend setup

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the backend:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend API:

```text
http://127.0.0.1:8000
```

### 3. Frontend setup

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

The frontend development server normally runs at:

```text
http://localhost:5173
```

The Vite development server proxies `/api` and `/media` requests to the local backend.

### 4. Quick launch

On Windows, the project also includes:

```text
Start_Aegis_Sight.bat
```

Use this launcher to start the application.

## Configuration

Backend settings use the `SAFETY_` environment-variable prefix.

| Variable | Default |
|---|---|
| `SAFETY_APP_NAME` | Visual Processing and Safety Detection |
| `SAFETY_DATABASE_URL` | Local SQLite database |
| `SAFETY_SECRET_KEY` | Development-only default |
| `SAFETY_JWT_ALGORITHM` | HS256 |
| `SAFETY_JWT_EXPIRE_MINUTES` | 10080 |
| `SAFETY_MAX_UPLOAD_MB` | 80 |
| `SAFETY_MAX_DOCUMENT_MB` | 25 |
| `SAFETY_DEFAULT_MODEL_PATH` | `backend/models/ppe.pt` |
| `SAFETY_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` |
| `SAFETY_LLM_API_KEY` | Empty by default |
| `SAFETY_LLM_MODEL` | `gemini-1.5-flash` |
| `SAFETY_CORS_ORIGINS` | Local frontend origins |
| `SAFETY_AUTH_DEV_RESET` | `True` (returns reset/invite URLs in dev only; set `false` in production) |
| `SAFETY_INVITATION_EXPIRE_HOURS` | `72` |
| `SAFETY_RATE_LIMIT_ENABLED` | `True` |
| `SAFETY_MAX_LOGO_MB` | `2` |
| `SAFETY_SESSION_COOKIE_NAME` | `aegis_session` |

The LLM service can also read `GEMINI_API_KEY`.

For production deployments, configure a strong secret key, review authentication-related development settings, and supply credentials through environment variables rather than committing secrets to Git.

Frontend API configuration can optionally use:

```text
VITE_API_URL
```

## Multi-Organization Setup & Usage

### 1. Registering the First Organization
Open the frontend and click **Register Organization** (or call `POST /api/organizations/register`).
Provide company name, organization email, administrator name, administrator email, and password.
Registration transactionally creates the organization, creates the first **Organization Admin** user, seeds per-organization detection settings and PPE rules, and starts an authenticated session.

### 2. Inviting Additional Users
As an **Organization Admin**, open **Organization Admin → Users & Invites** (or call `POST /api/organizations/invitations`) to invite employees by email with a specific role (`org_admin`, `safety_officer`, `supervisor`, or `viewer`).
Invitation tokens are cryptographically generated, stored as SHA-256 hashes, and expire automatically (default 72 hours). When SMTP is not configured, the development invite URL is shown once in the UI so you can copy and open `/accept-invite?token=...`.
Existing accounts accepting an invitation must either be signed in with the matching account or enter their current account password to verify ownership.

### 2b. Role & Permission Overview
| Role | Capabilities |
|---|---|
| **Platform Super Admin** | Manage all organizations, activate/suspend tenants, view platform-wide statistics and audit logs (CLI-provisioned only) |
| **Organization Admin** | Full access within their organization: profile, logo, members, invitations, settings, PPE rules, safety records, and audit logs |
| **Safety Officer** | Run PPE analysis, upload/delete documents, review violations and incidents, use VisionDesk AI, search Knowledge Base, export reports |
| **Supervisor** | Read dashboards, jobs, documents, reports, and review/approve violations and safety incidents |
| **Viewer** | Read-only access to dashboards, jobs, violations, documents, Knowledge Base, reports, and VisionDesk history |

### 3. Creating a Platform Super Admin (CLI only)
Platform Super Admin privileges are never granted via public registration. Create or promote one securely using the CLI script:

```bash
cd backend
python scripts/create_platform_admin.py --email superadmin@company.com --name "Platform Admin"
```

### 4. Database Migrations
The backend automatically executes safe, idempotent, backup-first schema and data migrations on startup via `app/services/db_migration.py`.
You can also run migrations explicitly:

```bash
cd backend
python -m app.services.db_migration
```

## Running Tests

Backend tests are maintained in:

```text
backend/tests/
```

Run them from the backend directory:

```bash
pytest
```

## Benchmarking

The backend includes scripts for evaluating AI answer quality and hybrid retrieval:

```bash
python scripts/run_answer_quality_benchmark.py
python scripts/run_hybrid_benchmark.py
```

## Local Data and Model Files

The application uses local directories for uploaded documents, detection results, vector storage, and model caches.

Model weights, datasets, generated results, local databases, and other runtime data are not included in the source repository.

Provide the required PPE model locally at the configured model path before running detection.

For security in multi-organization mode, `PUT /api/settings` restricts `model_path` to approved, existing model files (`.pt`, `.onnx`, `.engine`) directly inside `backend/models/` or the calling organization's own subfolder (`backend/models/org_{id}/`). Directory traversal, arbitrary server filesystem paths, and cross-organization model paths are rejected.

## License

This project is distributed under the MIT License. See the [LICENSE](LICENSE) file for details.

Third-party libraries, pretrained models, and datasets may have their own separate licenses and terms.

## Author

**Mayur Vidhate**

GitHub: [MayurVidhate](https://github.com/MayurVidhate)