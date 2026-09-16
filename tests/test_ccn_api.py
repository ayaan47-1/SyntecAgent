"""Tests for the /api/validate CCN validation endpoint.

Fixtures are built in-memory with openpyxl, matching the pattern in
tests/test_ccn_rules.py, so the real workbook is never required for the
happy-path assertions.
"""
import os

import openpyxl
import pytest

from app2 import app, limiter

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


@pytest.fixture
def client():
    """Flask test client with rate limiting disabled"""
    app.config["TESTING"] = True
    limiter.enabled = False
    with app.test_client() as client:
        yield client
    limiter.enabled = True


# --- minimal CCN workbook seeding exactly one structural finding ----------
_BLOCKS = [
    ("H", None, "LEVELS", ("Levels", None), [("04", None)]),
    ("J", "K", "CONSTRUCTION NATURE", ("Nature", "Nature-2"), [("NEW_New", "NEW")]),
    ("M", "N", "DISCIPLINES", ("Discipline", "Disc-2"), [("ar-Architecture", "ar")]),
]

_VIEWS_HEADERS = {
    "A": "View Type",
    "B": "Abbreviation_View Type",
    "C": "Level",
    "D": "Abbreviation_Phase Name",
    "E": "Phase",
    "F": "Abbeviation_Discipline Name",  # sic — matches the workbook typo
    "G": "Discipline",
    "H": "View Name, Generated",
    "I": "View Name Value Only",
}


def _build_workbook(path):
    wb = openpyxl.Workbook()
    ws17 = wb.active
    ws17.title = "17-Fixture CNN Data"
    for header_col, code_col, header, (sub_a, sub_b), rows in _BLOCKS:
        ws17[f"{header_col}2"] = header
        ws17[f"{header_col}3"] = sub_a
        if code_col and sub_b:
            ws17[f"{code_col}3"] = sub_b
        r = 5
        for value, code in rows:
            ws17[f"{header_col}{r}"] = value
            if code_col and code is not None:
                ws17[f"{code_col}{r}"] = code
            r += 1

    wsv = wb.create_sheet("05-Views")
    for col, label in _VIEWS_HEADERS.items():
        wsv[f"{col}1"] = label
    # one seeded row: a broken-formula result in both generated-name columns
    wsv["B2"] = "FLR-PLN_Floor Plan"
    wsv["C2"] = "04"
    wsv["D2"] = "new_New"
    wsv["F2"] = "ar-Architecture"
    wsv["H2"] = "#REF!"
    wsv["I2"] = "#REF!"
    wb.save(path)


@pytest.fixture
def ccn_workbook(tmp_path):
    p = tmp_path / "ccn_api_fixture.xlsx"
    _build_workbook(str(p))
    return str(p)


class TestValidateEndpoint:
    """Test /api/validate — runs the CCN rules engine over an XLSX workbook."""

    def test_validate_xlsx_success(self, client, ccn_workbook):
        response = client.post("/api/validate", json={"file_path": ccn_workbook})
        assert response.status_code == 200
        data = response.get_json()
        assert data["status"] == "success"
        assert data["file_name"] == os.path.basename(ccn_workbook)
        assert isinstance(data["findings"], list)
        assert data["total_findings"] == len(data["findings"])
        assert data["total_findings"] >= 1

        breakdown = data["by_severity"]
        assert set(breakdown) == {"high", "medium", "low"}
        assert sum(breakdown.values()) == data["total_findings"]

        finding = data["findings"][0]
        for key in ("rule_id", "severity", "sheet", "row", "cell",
                    "offending_value", "nearest_match", "message"):
            assert key in finding
        assert finding["rule_id"] == "broken_formula"

    def test_validate_missing_json_body(self, client):
        """Empty JSON payload should return 400 (mirrors /api/ingest's own test)."""
        response = client.post("/api/validate", json={})
        assert response.status_code == 400
        data = response.get_json()
        assert "error" in data

    def test_validate_invalid_path_rejected(self, client):
        response = client.post(
            "/api/validate", json={"file_path": "/tmp/does-not-exist.xlsx"}
        )
        assert response.status_code == 400
        data = response.get_json()
        assert "XLSX" in data["error"]

    def test_validate_non_xlsx_rejected(self, client):
        filepath = os.path.join(FIXTURES_DIR, "sample.pdf")
        response = client.post("/api/validate", json={"file_path": filepath})
        assert response.status_code == 400
        data = response.get_json()
        assert "XLSX" in data["error"]
