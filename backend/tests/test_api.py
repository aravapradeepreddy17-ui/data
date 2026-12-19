import io
import os
import tempfile
from pathlib import Path

import openpyxl
import pandas as pd
import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment before importing app
_tmp_dir = tempfile.mkdtemp(prefix="datalens_test_")
os.environ["ENVIRONMENT"] = "test"
os.environ["LOCAL_DEV_MODE"] = "true"
os.environ["STORAGE_DIR"] = str(Path(_tmp_dir) / "storage")
os.environ["FIREBASE_CREDENTIALS_PATH"] = ""
os.environ["FIREBASE_PROJECT_ID"] = ""
os.environ["GEMINI_API_KEY"] = ""

from app.main import app  # noqa: E402
from app.services.report_service import sanitize_dataframe_for_export  # noqa: E402

client = TestClient(app)

USER_A = {"X-Dev-User-Id": "user_alice", "X-Dev-User-Email": "alice@example.com"}
USER_B = {"X-Dev-User-Id": "user_bob", "X-Dev-User-Email": "bob@example.com"}


def _make_sample_csv_bytes() -> bytes:
    df = pd.DataFrame(
        [
            {"OrderDate": "2025-01-15", "Region": "North", "Category": "Software", "Sales": 1200.0, "Units": 4, "EmptyCol": None},
            {"OrderDate": "2025-01-20", "Region": "South", "Category": "Hardware", "Sales": 800.0, "Units": 2, "EmptyCol": None},
            {"OrderDate": "2025-02-10", "Region": "North", "Category": "Software", "Sales": 1500.0, "Units": 5, "EmptyCol": None},
            {"OrderDate": "2025-02-10", "Region": "North", "Category": "Software", "Sales": 1500.0, "Units": 5, "EmptyCol": None},  # duplicate
            {"OrderDate": "2025-03-05", "Region": "East", "Category": "Services", "Sales": None, "Units": 3, "EmptyCol": None},   # missing sales
        ]
    )
    return df.to_csv(index=False).encode("utf-8")


def _make_multisheet_xlsx_bytes() -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame({"Product": ["A", "B"], "Revenue": [100, 250]}).to_excel(writer, sheet_name="Q1", index=False)
        pd.DataFrame({"Department": ["Eng", "Sales", "HR"], "Salary": [140000, 110000, 95000]}).to_excel(writer, sheet_name="HR_Data", index=False)
    return buf.getvalue()


def test_health_and_auth_isolation():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    # Unauthenticated request must fail with 401
    unauth = client.get("/api/datasets")
    assert unauth.status_code == 401

    verify = client.post("/api/auth/verify", headers=USER_A)
    assert verify.status_code == 200
    assert verify.json()["uid"] == "user_alice"


def test_upload_csv_profiling_and_pagination():
    csv_bytes = _make_sample_csv_bytes()
    res = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("sales_data.csv", csv_bytes, "text/csv")},
        data={"name": "Sales Q1"},
    )
    assert res.status_code == 201, res.text
    ds = res.json()
    ds_id = ds["dataset_id"]
    assert ds["row_count"] == 5
    assert ds["column_count"] == 6
    assert ds["rag_status"] == "indexed"

    # Check profile statistics
    prof = client.get(f"/api/datasets/{ds_id}/statistics", headers=USER_A)
    assert prof.status_code == 200
    pdata = prof.json()
    assert pdata["duplicate_row_count"] == 1
    assert "EmptyCol" in pdata["empty_column_names"]
    assert pdata["total_missing_cells"] >= 6

    # Paginated preview
    prev = client.get(f"/api/datasets/{ds_id}/preview?page=1&page_size=2", headers=USER_A)
    assert prev.status_code == 200
    assert len(prev.json()["rows"]) == 2
    assert prev.json()["total_pages"] == 3


def test_upload_corrupted_and_unsupported_file():
    bad_ext = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("script.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    corrupt_xlsx = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("corrupt.xlsx", b"not-a-valid-zip-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert corrupt_xlsx.status_code == 400


def test_multisheet_xlsx_and_worksheet_switch():
    xlsx_bytes = _make_multisheet_xlsx_bytes()
    res = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("workbook.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert res.status_code == 201
    ds = res.json()
    ds_id = ds["dataset_id"]
    assert ds["available_worksheets"] == ["Q1", "HR_Data"]
    assert ds["worksheet_name"] == "Q1"

    sw = client.post(f"/api/datasets/{ds_id}/worksheet", headers=USER_A, json={"worksheet_name": "HR_Data"})
    assert sw.status_code == 200
    assert sw.json()["worksheet_name"] == "HR_Data"
    assert sw.json()["row_count"] == 3


def test_cleaning_preserves_original_and_records_history():
    res = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("clean_me.csv", _make_sample_csv_bytes(), "text/csv")},
    )
    ds_id = res.json()["dataset_id"]

    # Preview cleaning
    prev = client.post(
        f"/api/datasets/{ds_id}/clean",
        headers=USER_A,
        json={
            "preview_only": True,
            "operations": [
                {"operation": "drop_missing_columns", "columns": ["EmptyCol"]},
                {"operation": "remove_duplicates"},
                {"operation": "impute_median", "columns": ["Sales"]},
            ],
        },
    )
    assert prev.status_code == 200
    assert prev.json()["rows_after"] == 4
    assert prev.json()["columns_after"] == 5
    assert prev.json()["version_saved"] is None

    # Apply cleaning
    applied = client.post(
        f"/api/datasets/{ds_id}/clean",
        headers=USER_A,
        json={
            "preview_only": False,
            "save_as_cleaned": True,
            "operations": [
                {"operation": "drop_missing_columns", "columns": ["EmptyCol"]},
                {"operation": "remove_duplicates"},
                {"operation": "impute_median", "columns": ["Sales"]},
            ],
        },
    )
    assert applied.status_code == 200
    assert applied.json()["version_saved"] == "cleaned"

    # Original preview still has 5 rows
    orig = client.get(f"/api/datasets/{ds_id}/preview?version=original", headers=USER_A)
    assert orig.json()["total_rows"] == 5

    # Cleaned preview has 4 rows
    cln = client.get(f"/api/datasets/{ds_id}/preview?version=cleaned", headers=USER_A)
    assert cln.json()["total_rows"] == 4

    # Cleaning history recorded
    hist = client.get(f"/api/datasets/{ds_id}/cleaning-history", headers=USER_A)
    assert hist.status_code == 200
    assert len(hist.json()["history"]) == 1


def test_rag_isolation_across_users_and_datasets():
    ds_a1 = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("alice_sales.csv", _make_sample_csv_bytes(), "text/csv")},
    ).json()["dataset_id"]

    ds_b1 = client.post(
        "/api/datasets/upload",
        headers=USER_B,
        files={"file": ("bob_hr.xlsx", _make_multisheet_xlsx_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"worksheet_name": "HR_Data"},
    ).json()["dataset_id"]

    # Alice retrieves her own dataset context
    rag_a = client.post(
        "/api/rag/retrieve",
        headers=USER_A,
        json={"dataset_id": ds_a1, "query": "What are the Sales and Region columns?", "top_k": 5},
    )
    assert rag_a.status_code == 200
    chunks = rag_a.json()["results"]
    assert len(chunks) > 0
    assert all(c["metadata"]["dataset_id"] == ds_a1 for c in chunks)
    assert all(c["metadata"]["user_id"] == "user_alice" for c in chunks)

    # Bob cannot access Alice's dataset or RAG context
    assert client.get(f"/api/datasets/{ds_a1}", headers=USER_B).status_code == 403
    assert client.post(
        "/api/rag/retrieve",
        headers=USER_B,
        json={"dataset_id": ds_a1, "query": "Sales"},
    ).status_code == 403

    # Alice cannot access Bob's dataset
    assert client.get(f"/api/datasets/{ds_b1}", headers=USER_A).status_code == 403


def test_deterministic_execution_and_visualization():
    ds_id = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("exec_sales.csv", _make_sample_csv_bytes(), "text/csv")},
    ).json()["dataset_id"]

    # Group-by Region sum(Sales)
    res = client.post(
        "/api/analysis/execute",
        headers=USER_A,
        json={
            "dataset_id": ds_id,
            "plan": {
                "intent": "aggregation",
                "dataset_id": ds_id,
                "operation": "group_by",
                "group_by": ["Region"],
                "metrics": [{"column": "Sales", "aggregation": "sum"}],
                "visualization": {"type": "bar", "x": "Region", "y": "Sales_sum"},
                "explanation": "Total sales by region",
            },
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "success"
    north = next(r for r in body["data"] if r["Region"] == "North")
    # 1200 + 1500 + 1500 = 4200
    assert north["Sales_sum"] == 4200.0
    assert body["visualization"] is not None
    assert body["visualization"]["chart_type"] == "bar"

    # Invalid column must fail cleanly with 400
    bad_col = client.post(
        "/api/analysis/execute",
        headers=USER_A,
        json={
            "dataset_id": ds_id,
            "plan": {
                "intent": "aggregation",
                "dataset_id": ds_id,
                "operation": "group_by",
                "group_by": ["NonExistentCol"],
                "metrics": [{"column": "Sales", "aggregation": "sum"}],
            },
        },
    )
    assert bad_col.status_code == 400


def test_dashboards_reports_and_formula_sanitization():
    # Formula injection check
    unsafe_df = pd.DataFrame({"Formula": ["=CMD('calc')", "+1+1", "SafeValue"]})
    safe_df = sanitize_dataframe_for_export(unsafe_df)
    assert safe_df["Formula"].iloc[0].startswith("'")
    assert safe_df["Formula"].iloc[1].startswith("'")
    assert safe_df["Formula"].iloc[2] == "SafeValue"

    ds_id = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("rep_sales.csv", _make_sample_csv_bytes(), "text/csv")},
    ).json()["dataset_id"]

    # Create dashboard
    dash = client.post(
        "/api/dashboards",
        headers=USER_A,
        json={
            "dataset_id": ds_id,
            "title": "Executive Sales Board",
            "cards": [{"card_id": "c1", "title": "Total Rows", "card_type": "kpi", "w": 4, "h": 2, "order": 0, "config": {"value": 5}}],
        },
    )
    assert dash.status_code == 201
    dash_id = dash.json()["dashboard_id"]

    # Bob cannot access Alice's dashboard
    assert client.get(f"/api/dashboards/{dash_id}", headers=USER_B).status_code == 403

    # Generate PDF report & download
    rep = client.post(
        "/api/reports/generate",
        headers=USER_A,
        json={"dataset_id": ds_id, "format": "pdf", "title": "Q1 Sales Report"},
    )
    assert rep.status_code == 201
    rep_id = rep.json()["report_id"]
    dl = client.get(f"/api/reports/{rep_id}/download", headers=USER_A)
    assert dl.status_code == 200
    assert dl.content[:4] == b"%PDF"


def test_auto_dashboard_book_sales_date_resolution_and_followup():
    from datetime import date, timedelta
    from app.services.date_service import resolve_date_preset

    today = date.today()
    this_monday = today - timedelta(days=today.weekday())
    last_monday = this_monday - timedelta(days=7)

    # Verify date preset resolution
    s_w, e_w, _ = resolve_date_preset("this_week", timezone_str="UTC", reference_date=today)
    assert s_w == this_monday
    assert e_w == this_monday + timedelta(days=6)

    # Upload Book Sales & Inventory dataset spanning this week and last week
    book_df = pd.DataFrame(
        [
            {"Date": this_monday.isoformat(), "Book_Name": "Linear Algebra", "Category": "Mathematics", "Quantity": 10, "Sales_Amount": 500.0, "Stock_Received": 20, "Stock_Dispatched": 10},
            {"Date": (this_monday + timedelta(days=1)).isoformat(), "Book_Name": "Clean Code", "Category": "Programming", "Quantity": 5, "Sales_Amount": 250.0, "Stock_Received": 15, "Stock_Dispatched": 5},
            {"Date": last_monday.isoformat(), "Book_Name": "Calculus II", "Category": "Mathematics", "Quantity": 8, "Sales_Amount": 400.0, "Stock_Received": 10, "Stock_Dispatched": 8},
        ]
    )
    ds_res = client.post(
        "/api/datasets/upload",
        headers=USER_A,
        files={"file": ("books_inventory.csv", book_df.to_csv(index=False).encode("utf-8"), "text/csv")},
        data={"name": "Book Store"},
    )
    assert ds_res.status_code == 201
    ds = ds_res.json()
    ds_id = ds["dataset_id"]

    roles = {c["name"]: c["domain_role"] for c in ds["schema_columns"]}
    assert roles["Date"] == "date"
    assert roles["Sales_Amount"] == "monetary"
    assert roles["Quantity"] == "quantity"
    assert roles["Stock_Received"] == "inventory_inflow"
    assert roles["Stock_Dispatched"] == "inventory_outflow"

    # Execute Auto-Dashboard Plan for "this_week"
    plan_payload = {
        "title": "This Week Book Sales & Inventory",
        "description": "Sales, revenue, and stock movement for this week",
        "date_range": {"preset": "this_week", "date_column": "Date"},
        "global_filters": [],
        "kpis": [
            {"label": "Total Revenue", "column": "Sales_Amount", "aggregation": "sum", "format_hint": "currency"},
            {"label": "Units Sold", "column": "Quantity", "aggregation": "sum", "format_hint": "number"},
            {"label": "Stock Inflow", "column": "Stock_Received", "aggregation": "sum", "format_hint": "number"},
            {"label": "Stock Outflow", "column": "Stock_Dispatched", "aggregation": "sum", "format_hint": "number"},
        ],
        "widgets": [
            {
                "title": "Daily Sales Trend",
                "widget_type": "chart",
                "plan": {
                    "intent": "trend",
                    "dataset_id": ds_id,
                    "operation": "date_trend",
                    "date_column": "Date",
                    "date_granularity": "day",
                    "metrics": [{"column": "Sales_Amount", "aggregation": "sum"}],
                    "visualization": {"type": "line", "x": "period", "y": "Sales_Amount_sum"},
                },
            },
            {
                "title": "Product-Wise Sales Summary",
                "widget_type": "table",
                "plan": {
                    "intent": "aggregation",
                    "dataset_id": ds_id,
                    "operation": "group_by",
                    "group_by": ["Book_Name"],
                    "metrics": [
                        {"column": "Sales_Amount", "aggregation": "sum"},
                        {"column": "Quantity", "aggregation": "sum"},
                    ],
                },
            },
        ],
    }

    auto_res = client.post(
        f"/api/visualizations/auto-dashboard/execute?dataset_id={ds_id}",
        headers=USER_A,
        json=plan_payload,
    )
    assert auto_res.status_code == 200, auto_res.text
    body = auto_res.json()
    assert body["matched_rows"] == 2
    assert body["total_rows"] == 3
    kpis = {k["label"]: k["value"] for k in body["kpis"]}
    assert kpis["Total Revenue"] == 750.0
    assert kpis["Units Sold"] == 15.0
    assert kpis["Stock Inflow"] == 35.0
    assert kpis["Stock Outflow"] == 15.0
    assert len(body["charts"]) == 1
    assert len(body["tables"]) == 1

    # Follow-up: filter to Mathematics only
    plan_payload["global_filters"] = [{"column": "Category", "operator": "eq", "value": "Mathematics"}]
    followup_res = client.post(
        f"/api/visualizations/auto-dashboard/execute?dataset_id={ds_id}",
        headers=USER_A,
        json=plan_payload,
    )
    assert followup_res.status_code == 200
    f_body = followup_res.json()
    assert f_body["matched_rows"] == 1
    f_kpis = {k["label"]: k["value"] for k in f_body["kpis"]}
    assert f_kpis["Total Revenue"] == 500.0
    assert f_kpis["Units Sold"] == 10.0

    # Save generated dashboard and reopen it
    save_res = client.post(
        "/api/dashboards",
        headers=USER_A,
        json={
            "dataset_id": ds_id,
            "title": f_body["title"],
            "cards": [
                {"card_id": "k1", "title": "Total Revenue", "card_type": "kpi", "w": 4, "h": 2, "order": 0, "config": {"value": 500.0}},
                {"card_id": "c1", "title": f_body["charts"][0]["title"], "card_type": "chart", "w": 6, "h": 4, "order": 1, "config": {"spec": f_body["charts"][0]["spec"]}},
                {"card_id": "t1", "title": f_body["tables"][0]["title"], "card_type": "table", "w": 6, "h": 4, "order": 2, "config": {"columns": f_body["tables"][0]["columns"], "rows": f_body["tables"][0]["rows"]}},
            ],
        },
    )
    assert save_res.status_code == 201
    saved_id = save_res.json()["dashboard_id"]
    reopened = client.get(f"/api/dashboards/{saved_id}", headers=USER_A)
    assert reopened.status_code == 200
    assert len(reopened.json()["cards"]) == 3
