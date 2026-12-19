# API Documentation

Base URL: `http://localhost:8000/api`
Interactive OpenAPI docs: `http://localhost:8000/docs`

## Endpoints Summary

- **System**: `GET /api/health`
- **Auth**: `POST /api/auth/verify`, `GET /api/auth/me`, `PUT /api/auth/me`
- **Overview**: `GET /api/overview`
- **Datasets**:
  - `POST /api/datasets/upload` (multipart form: `file`, optional `name`, `description`, `worksheet_name`)
  - `GET /api/datasets`
  - `GET /api/datasets/{dataset_id}`
  - `PATCH /api/datasets/{dataset_id}`
  - `POST /api/datasets/{dataset_id}/worksheet`
  - `GET /api/datasets/{dataset_id}/preview?page=1&page_size=25&version=original`
  - `POST /api/datasets/{dataset_id}/profile`
  - `GET /api/datasets/{dataset_id}/statistics`
  - `POST /api/datasets/{dataset_id}/clean`
  - `GET /api/datasets/{dataset_id}/cleaning-history`
  - `GET /api/datasets/{dataset_id}/download`
  - `DELETE /api/datasets/{dataset_id}`
- **RAG**:
  - `POST /api/rag/ingest/{dataset_id}`
  - `POST /api/rag/retrieve`
  - `GET /api/rag/status/{dataset_id}`
- **AI Analysis**:
  - `POST /api/analysis/chat`
  - `POST /api/analysis/execute`
  - `GET /api/analysis/history`
  - `GET /api/analysis/conversations`
  - `GET /api/analysis/conversations/{conversation_id}`
  - `DELETE /api/analysis/conversations/{conversation_id}`
  - `GET /api/analysis/{analysis_id}`
  - `DELETE /api/analysis/{analysis_id}`
- **Visualizations**: `POST /api/visualizations/generate`, `GET /api/visualizations/{visualization_id}`
- **Dashboards**: `POST /api/dashboards`, `GET /api/dashboards`, `GET /api/dashboards/{id}`, `PUT /api/dashboards/{id}`, `DELETE /api/dashboards/{id}`
- **Reports**: `POST /api/reports/generate`, `GET /api/reports`, `GET /api/reports/{report_id}/download`
