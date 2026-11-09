# Aegis Sight — Workplace Safety Intelligence & Visual PPE Detection

Aegis Sight is an industrial workplace safety intelligence platform combining real-time computer vision PPE compliance detection with a document intelligence and grounded semantic knowledge retrieval engine.

---

## Capabilities Overview

### Milestone 1: Computer Vision & Detection Pipeline
* **YOLO Object Detection**: Supports industrial PPE weights (`ppe.pt`, `ppe_v2.pt`) detecting helmets, high-visibility vests, masks, eye protection, and worker bodies.
* **Proximity & Containment Association**: Deterministically links detected safety gear to detected workers with configurable spatial IoU and containment heuristics.
* **Non-Hallucination Philosophy**: The system never invents safety boxes or violations. If loaded model classes cannot support an enabled rule, findings are flagged as `needs_review`.
* **Human-in-the-Loop Review**: Safety officers review automated gap findings to confirm or dismiss them with contextual audit notes.
* **Compliance Reporting**: Dynamic CSV export and branded PDF inspection summaries with embedded analytical charts.

### Milestone 2: User Authentication & Document Intelligence
* **Secure Access & RBAC**: JWT Bearer authentication, bcrypt salted password hashing (12 rounds), password reset workflow with single-use tokens, and user profile management.
* **Pre-seeded Demo Officer**: Out-of-the-box development sign-in (`safety.officer@aegis.com` / `SafetyPass123`).
* **Document Library & Ingestion**:
  * Upload safety manuals, SOPs, and inspection logs in **PDF, DOCX, TXT, CSV** formats (up to 25MB).
  * SHA-256 cryptographic deduplication prevents redundant processing.
  * Page-by-page text extraction and virtual paging for table/tabular data.
  * Automated scanned-PDF heuristic detection (`needs_ocr` badge).
  * Paginated document preview and full text viewer.
* **Automated Safety Classification Engine**:
  * Extracts safety requirements into 9 structured categories: *PPE Requirements, Safety Rules, Workplace Hazards, Inspection Findings, Safety Violations, Corrective Actions, Emergency Procedures, Equipment Safety, Compliance Standards*.
  * Strict ground-truth attribution preserving exact document title, page number, and original quotation.
* **Semantic Retrieval & Knowledge Base**:
  * Sublinear TF-IDF + bi-gram vectorization with cosine similarity ranking.
  * Natural language question answering with zero-hallucination citations.
  * Searchable safety rules catalog with category filter tabs.
  * Real-time document intelligence analytics on the Operations Dashboard.

---

## Status Meanings

| Status | Meaning |
|---|---|
| `potential_violation` | A person was detected and required PPE was not associated with that person. Automated finding. |
| `needs_review` | Model or reviewer uncertainty: missing class in weights, no person in frame, or parked finding. |
| `confirmed_violation` | A human safety officer confirmed the violation. |
| `cleared` | A human reviewer dismissed or cleared the finding. |

---

## Requirements (Windows)

- Python **3.11** or **3.12** (64-bit)
- Node.js **20+**
- PPE-trained Ultralytics YOLO `.pt` files (provided in `backend/models/`)

---

## Quick Launch

You can double-click `Start_Aegis_Sight.bat` to launch both backend and frontend services, or start them manually:

### 1. Backend Service

```powershell
cd "D:\Visual processing and safety detection\backend"
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

* API Documentation: http://127.0.0.1:8000/docs
* Default Safety Officer: `safety.officer@aegis.com` / `SafetyPass123`

### 2. Frontend Application

In a second terminal:

```powershell
cd "D:\Visual processing and safety detection\frontend"
npm install
npm run dev
```

* Web UI: http://127.0.0.1:5173

---

## Running Automated Tests

Run the full pytest suite covering both Milestone 1 and Milestone 2:

```powershell
cd "D:\Visual processing and safety detection\backend"
.\.venv\Scripts\Activate.ps1
pytest -v
```

All 19 tests run with fake/in-memory adapters and isolate test databases without modifying production records.

To verify frontend TypeScript compilation:

```powershell
cd "D:\Visual processing and safety detection\frontend"
npm run build
```

---

## Project Structure

```
backend/
├── app/
│   ├── config.py           # Application settings, media paths, JWT & SMTP config
│   ├── database.py         # SQLAlchemy engine & session factory
│   ├── deps.py             # FastAPI dependencies (Detector, JWT authentication)
│   ├── main.py             # App initialization, CORS, router mounting, demo seeding
│   ├── models.py           # SQLite ORM models (Jobs, Violations, Users, Documents, Chunks, Extractions)
│   ├── schemas.py          # Pydantic validation schemas
│   ├── security.py        # Password hashing (bcrypt) & JWT handling
│   ├── routers/
│   │   ├── auth.py         # Registration, login, profile, password reset
│   │   ├── dashboard.py    # Live dashboard stats & document intelligence analytics
│   │   ├── documents.py    # Document uploads, previews, extractions, semantic search
│   │   ├── jobs.py         # Detection jobs & media processing
│   │   ├── reports.py      # CSV & PDF export generators
│   │   ├── settings.py     # YOLO model path, thresholds & rule configuration
│   │   └── violations.py   # Human review transitions
│   └── services/
│       ├── annotate.py     # Bounding box rendering on stills
│       ├── detector.py     # Ultralytics YOLO inference wrapper
│       ├── documents.py    # PDF, DOCX, TXT, CSV parsing & deduplication
│       ├── email.py        # SMTP password reset dispatcher (with dev link fallback)
│       ├── extractor.py    # 9-category safety intelligence extraction
│       ├── knowledge.py    # Vector indexing, TF-IDF search, grounded synthesis
│       ├── pipeline.py     # Frame extraction & asynchronous job executor
│       ├── reports.py      # Matplotlib charts & ReportLab PDF compilation
│       ├── rules.py        # Proximity, containment, and rule engine logic
│       └── storage.py      # File storage helpers & DB initializers
├── data/                   # Uploads, results, documents (gitignored)
├── models/
│   ├── ppe.pt              # Trained industrial PPE YOLO model
│   └── ppe_v2.pt           # Multi-class PPE YOLO v2 model
└── tests/
    ├── conftest.py         # Isolated fixtures & mock sessions
    ├── fakes.py            # FakeDetector test stub
    ├── test_api.py         # Milestone 1 API integration tests (9 tests)
    ├── test_rules.py       # Rule engine logic tests (5 tests)
    ├── test_auth.py        # Milestone 2 auth & token security tests (4 tests)
    └── test_documents.py   # Milestone 2 document ingestion & search tests (1 test)

frontend/
├── src/
│   ├── context/
│   │   └── AuthContext.tsx # Global authentication context & token persistence
│   ├── layout/
│   │   └── AppShell.tsx    # Responsive sidebar layout & session controls
│   ├── pages/
│   │   ├── Analyze.tsx     # Media upload & live YOLO detection runner
│   │   ├── Dashboard.tsx   # Visual charts, metrics, & document intelligence KPIs
│   │   ├── Documents.tsx   # Document library, preview modal, extraction drawer
│   │   ├── ForgotPassword.tsx # Password recovery form
│   │   ├── History.tsx     # Media jobs audit table
│   │   ├── JobDetail.tsx   # Annotated frame inspector & finding reviews
│   │   ├── KnowledgeBase.tsx # Natural-language semantic search & rules catalog
│   │   ├── Login.tsx       # Sign-in form with demo autofill
│   │   ├── Register.tsx    # New account registration
│   │   ├── Reports.tsx     # CSV & PDF export triggers
│   │   ├── ResetPassword.tsx # Token-based password reset form
│   │   ├── Settings.tsx    # Detection thresholds & user profile security
│   │   └── Violations.tsx  # Safety findings review queue
│   ├── api.ts              # Typed fetch client
│   └── types.ts            # TypeScript data interfaces
```
