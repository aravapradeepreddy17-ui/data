# System Architecture

## Layer Separation

1. **Frontend Layer (`frontend/`)**: Next.js App Router with persistent collapsible sidebar (`AppShell`), Firebase/Dev Auth (`AuthProvider`), Apache ECharts (`EChartBox`), and TanStack Table (`DataTable`).
2. **API Layer (`backend/app/api/routes/`)**: Modular FastAPI routers with rate limiting (`slowapi`), CORS, Pydantic v2 validation, and ownership checks (`ensure_ownership`).
3. **AI Intelligence Layer (`backend/app/services/gemini_service.py`)**:
   - Step 1: Retrieve dataset-specific context from Qdrant (`rag_service.py`).
   - Step 2: Generate a structured `AnalysisPlan` JSON using Gemini (`response_schema=AnalysisPlan`).
   - Step 3: Validate columns, filters, and operations against the dataset schema.
   - Step 4: Execute deterministic Pandas operations (`execution_service.py`).
   - Step 5: Generate chart specs (`visualization_service.py`).
   - Step 6: Pass verified results to Gemini for grounded natural-language explanation.
4. **Storage Layer**:
   - Metadata & Records: Firestore (`firebase_admin`) with local JSON fallback in `LOCAL_DEV_MODE=true`.
   - Vector Embeddings: Qdrant (`QDRANT_URL` or local embedded Qdrant) with mandatory `user_id` and `dataset_id` filters.
   - Files & Reports: Local secure storage + optional Cloudinary.
