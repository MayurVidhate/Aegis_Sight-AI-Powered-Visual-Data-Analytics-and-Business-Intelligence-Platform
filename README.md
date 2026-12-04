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

### 3. Authentication and Administration
- User registration and login.
- JWT-based authentication.
- Password hashing using bcrypt.
- Password reset functionality.
- User profile and application settings.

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
git clone https://github.com/MayurVidhate/visual-processing-safety-detection.git
cd visual-processing-safety-detection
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

The LLM service can also read `GEMINI_API_KEY`.

For production deployments, configure a strong secret key, review authentication-related development settings, and supply credentials through environment variables rather than committing secrets to Git.

Frontend API configuration can optionally use:

```text
VITE_API_URL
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

## License

This project is distributed under the MIT License. See the [LICENSE](LICENSE) file for details.

Third-party libraries, pretrained models, and datasets may have their own separate licenses and terms.

## Author

**Mayur Vidhate**

GitHub: [MayurVidhate](https://github.com/MayurVidhate)