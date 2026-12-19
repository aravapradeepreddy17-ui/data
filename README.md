# DataLens AI — AI-Powered Excel Data Analysis & Visualization System

A production-oriented full-stack analytics platform that lets users upload Excel (`.xlsx`, `.xls`) and `.csv` datasets, automatically profile and clean them, index dataset-aware context for **RAG**, generate structured analysis plans with **Google Gemini**, execute deterministic calculations with **Python & Pandas**, and explore interactive **Apache ECharts** visualizations, custom **Dashboards**, and **PDF/CSV/Excel Reports**.

## Architecture

- **Frontend (`frontend/`)**: Next.js (App Router), React 19, TypeScript, Tailwind CSS, TanStack Table, Apache ECharts, Lucide Icons, Firebase Auth SDK.
- **Backend (`backend/`)**: FastAPI, Pydantic v2, Pandas, NumPy, OpenPyXL, xlrd, PyArrow, ReportLab, SlowAPI, Firebase Admin SDK, Google GenAI SDK.
- **AI & RAG**: Dataset-specific schema, column statistics, quality summaries, correlation matrices, and sample row embeddings stored in a local NumPy/JSON vector index scoped by `user_id` and `dataset_id`.
- **Deterministic Execution**: Gemini generates a validated JSON `AnalysisPlan`; the backend validates every column and operation against an explicit registry and executes calculations in Pandas (no `eval()`, `exec()`, or arbitrary LLM code execution).

## Quick Start (Local Development)

### 1. Environment Configuration
Copy `.env.example` to `.env` (for backend) and `frontend/.env.local` (for Next.js):
```bash
cp .env.example .env
cp .env.example frontend/.env.local
```

Required keys for full cloud/AI features:
- `GEMINI_API_KEY`: Google Gemini API key (required for `/api/analysis/chat` NL planning & explanations)
- `FIREBASE_CREDENTIALS_PATH` / `FIREBASE_PROJECT_ID` & `NEXT_PUBLIC_FIREBASE_*`: Firebase Auth + Firestore (when omitted and `LOCAL_DEV_MODE=true`, the app uses isolated local dev auth & JSON storage)
- `CLOUDINARY_*`: Optional object storage (falls back to `backend/storage/`)

### 2. Run Backend
```bash
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 3. Run Frontend
```bash
cd frontend
npm run dev
```
Open `http://localhost:3000`.

### 4. Run Tests
```bash
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_api.py -v
```

### 5. Docker Deployment
```bash
cd infrastructure
docker compose up --build
```
