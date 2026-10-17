# Aegis Sight — Visual Processing and Safety Detection

Web application for industrial PPE review: upload images or videos, run YOLO detection, evaluate configurable safety rules, confirm or clear findings, and export CSV/PDF reports.

The UI talks to a real FastAPI backend. Dashboard numbers are queried from SQLite. The app **does not invent detections**. If no PPE-trained model is configured, jobs fail with a clear message (or findings are marked **needs review** when the loaded classes cannot support a rule).

## Status meanings

| Status | Meaning |
|---|---|
| `potential_violation` | A person was detected and required PPE was not associated with that person. Automated, not final. |
| `needs_review` | The model cannot decide: missing PPE class, no person in frame, or reviewer parked the item. |
| `confirmed_violation` | A human confirmed the finding. |
| `cleared` | A human dismissed the finding. |

## Requirements (Windows)

- Python **3.11** or **3.12** (64-bit)
- Node.js **20+**
- A **PPE-trained** Ultralytics YOLO `.pt` file (optional until you run real detection)

A default COCO model (`yolov8n.pt`, `yolo11n.pt`, etc.) usually detects `person` but **not** helmets or vests.

## Backend

```powershell
cd "D:\Visual processing and safety detection\backend"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If PowerShell blocks scripts:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

API docs: http://127.0.0.1:8000/docs

## Frontend

In a second terminal:

```powershell
cd "D:\Visual processing and safety detection\frontend"
npm install
npm run dev
```

Open http://127.0.0.1:5173  
Vite proxies `/api` and `/media` to the backend, so you do not need `VITE_API_URL` in development.

## PPE model setup

1. Obtain a YOLO weight whose `model.names` include the PPE you care about (examples: `helmet`, `hardhat`, `vest`, `person`).
2. Copy it to `backend\models\ppe.pt`, **or** set the full path on the Settings page.
3. Open **Settings**. The page lists the actual class names loaded from the file.
4. Edit each rule’s **class aliases** so they match those names (comparison is case-insensitive; hyphens match underscores).
5. Disable rules the model cannot support. Enabled rules with no matching class produce `needs_review` items instead of fake boxes.

Training your own model: label site photos with person + PPE classes, then `yolo detect train` with Ultralytics and point Settings at the resulting `best.pt`.

## Tests

```powershell
cd "D:\Visual processing and safety detection\backend"
.\.venv\Scripts\Activate.ps1
pytest -q
```

Tests use a fake detector so they do not require GPU or a `.pt` file. They cover rule evaluation, upload rejection, review transitions, dashboard counts, and CSV/PDF generation.

## Project layout

```
backend/app/           FastAPI app, SQLite models, detection pipeline, reports
backend/models/        Put ppe.pt here (not committed)
backend/tests/         pytest
frontend/src/          React dashboard (Analyze, History, Violations, Reports, Settings)
```

Uploads and annotated stills are stored under `backend/data/` (gitignored).
