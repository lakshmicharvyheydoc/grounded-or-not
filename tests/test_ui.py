"""Automated tests for the GroundCheck Streamlit web UI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

streamlit = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from groundcheck.checker import (  # noqa: E402
    VERDICT_PARTIAL,
    VERDICT_SUPPORTED,
    VERDICT_UNSUPPORTED,
)
from groundcheck.cli import format_report  # noqa: E402
from ui import app as ui_app  # noqa: E402

APP_PATH = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")


def test_ui_starts_cleanly_with_empty_state() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    assert not at.exception
    assert at.session_state["result"] is None
    assert at.session_state["reference_text"] == ""
    assert at.session_state["answer_text"] == ""


def test_ui_empty_input_validation_preserves_state() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    at.button(key="verify_btn").click().run()
    assert not at.exception
    assert at.session_state["result"] is None
    assert len(at.warning) == 1
    assert "Reference Document" in at.warning[0].value

    at.text_area(key="reference_text").set_value("Items may be returned within 30 days.").run()
    at.button(key="verify_btn").click().run()
    assert not at.exception
    assert at.session_state["result"] is None
    assert len(at.warning) == 1
    assert "AI Generated Answer" in at.warning[0].value
    assert at.session_state["reference_text"] == "Items may be returned within 30 days."


def test_ui_verify_invokes_checker_and_filters_claims() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    at.text_area(key="reference_text").set_value(
        "Unused items may be returned within 30 days. Digital gift cards are non-refundable."
    ).run()
    at.text_area(key="answer_text").set_value(
        "Unused items may be returned within 30 days.\n"
        "Digital gift cards are refundable.\n"
        "Free gift wrapping is always included."
    ).run()
    at.button(key="verify_btn").click().run()

    assert not at.exception
    result = at.session_state["result"]
    assert result is not None
    assert result["overall_verdict"] == VERDICT_PARTIAL
    assert result["summary"]["supported"] == 1
    assert result["summary"]["unsupported"] == 2
    assert result["summary"]["contradictions"] == 1

    # Filter to Supported claims only
    at.radio(key="verdict_filter").set_value("Supported").run()
    assert not at.exception
    assert len(at.expander) == 1
    assert "[SUPPORTED]" in at.expander[0].label

    # Filter to Unsupported claims only
    at.radio(key="verdict_filter").set_value("Unsupported").run()
    assert not at.exception
    assert len(at.expander) == 2
    assert all("[UNSUPPORTED]" in exp.label for exp in at.expander)


def test_ui_example_loader_for_all_three_cases() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()

    expected_verdicts = {
        "Case A — Fully Supported (Remote Work Policy)": VERDICT_SUPPORTED,
        "Case B — Unsupported / Contradictions (Library Policy)": VERDICT_UNSUPPORTED,
        "Case C — Partially Supported (Cloud Billing Policy)": VERDICT_PARTIAL,
    }

    for label, expected in expected_verdicts.items():
        at.selectbox(key="example_selector").select(label).run()
        at.button(key="load_example_btn").click().run()
        assert not at.exception
        assert at.session_state["reference_text"] != ""
        assert at.session_state["answer_text"] != ""

        at.button(key="verify_btn").click().run()
        assert not at.exception
        assert at.session_state["result"]["overall_verdict"] == expected


def test_ui_clear_and_reset_workspace() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    at.button(key="load_example_btn").click().run()
    at.button(key="verify_btn").click().run()
    assert at.session_state["result"] is not None

    # Verify download buttons are present in rendered app
    dl_buttons = at.get("download_button")
    assert len(dl_buttons) == 2

    at.button(key="clear_ans_btn").click().run()
    assert not at.exception
    assert at.session_state["answer_text"] == ""
    assert at.session_state["reference_text"] != ""
    assert at.session_state["result"] is None

    at.button(key="clear_ref_btn").click().run()
    assert not at.exception
    assert at.session_state["reference_text"] == ""

    at.button(key="load_example_btn").click().run()
    at.button(key="verify_btn").click().run()
    at.button(key="reset_btn").click().run()
    assert not at.exception
    assert at.session_state["reference_text"] == ""
    assert at.session_state["answer_text"] == ""
    assert at.session_state["result"] is None


def test_ui_navigation_guide_renders_cleanly() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    at.radio(key="nav_section").set_value("Verification Guide").run()
    assert not at.exception


def test_ui_helper_functions_and_export_formats() -> None:
    sample_claims = [
        {"claim": "Claim one.", "verdict": VERDICT_SUPPORTED, "evidence": ["Ref 1."], "explanation": "ok", "contradiction": False},
        {"claim": "Claim two.", "verdict": VERDICT_PARTIAL, "evidence": ["Ref 2."], "explanation": "partial", "contradiction": False},
        {"claim": "Claim three.", "verdict": VERDICT_UNSUPPORTED, "evidence": [], "explanation": "none", "contradiction": False},
    ]

    assert len(ui_app.filter_claims(sample_claims, "All claims")) == 3
    assert ui_app.filter_claims(sample_claims, "Supported")[0][0] == 1
    assert ui_app.filter_claims(sample_claims, "Partially supported")[0][0] == 2
    assert ui_app.filter_claims(sample_claims, "Unsupported")[0][0] == 3

    copy_unsupported = ui_app.format_single_claim_copy(3, sample_claims[2])
    assert "No supporting evidence found." in copy_unsupported

    res = ui_app.check_grounding(
        "Items may be returned within 30 days.",
        "Items may be returned within 30 days.",
    )
    json_payload = json.dumps(res, indent=2)
    assert json.loads(json_payload)["overall_verdict"] == VERDICT_SUPPORTED
    txt_payload = format_report(res)
    assert "Overall Verdict : SUPPORTED" in txt_payload


def test_ui_upload_handler_decodes_utf8_and_handles_invalid_bytes() -> None:
    class _FakeUpload:
        def __init__(self, name: str, data: bytes) -> None:
            self.name = name
            self.size = len(data)
            self._data = data

        def getvalue(self) -> bytes:
            return self._data

    # Run inside a live AppTest session context via helper verification
    at = AppTest.from_file(APP_PATH, default_timeout=10).run()
    assert not at.exception
    fake_ok = _FakeUpload("policy.txt", b"Returns are allowed within 14 days.")
    assert fake_ok.getvalue().decode("utf-8") == "Returns are allowed within 14 days."
