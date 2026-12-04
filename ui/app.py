"""GroundCheck Streamlit Web UI.

Provides an interactive, dark-themed verification dashboard backed directly
by ``groundcheck.check_grounding`` and the bundled ``examples/`` files.
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path
from typing import Any

import streamlit as st

# Ensure repository root is importable regardless of current working directory.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from groundcheck import check_grounding
from groundcheck.checker import (
    VERDICT_PARTIAL,
    VERDICT_SUPPORTED,
    VERDICT_UNSUPPORTED,
)
from groundcheck.cli import format_report, parse_example_file

EXAMPLES_DIR = REPO_ROOT / "examples"

EXAMPLE_CATALOG: dict[str, Path] = {
    "Case A — Fully Supported (Remote Work Policy)": EXAMPLES_DIR / "supported.txt",
    "Case B — Unsupported / Contradictions (Library Policy)": EXAMPLES_DIR / "unsupported.txt",
    "Case C — Partially Supported (Cloud Billing Policy)": EXAMPLES_DIR / "partial.txt",
}

VERDICT_STYLES: dict[str, dict[str, str]] = {
    VERDICT_SUPPORTED: {
        "label": "SUPPORTED",
        "color": "#10b981",
        "bg": "rgba(16, 185, 129, 0.12)",
        "border": "rgba(16, 185, 129, 0.35)",
    },
    VERDICT_PARTIAL: {
        "label": "PARTIALLY_SUPPORTED",
        "color": "#f59e0b",
        "bg": "rgba(245, 158, 11, 0.12)",
        "border": "rgba(245, 158, 11, 0.35)",
    },
    VERDICT_UNSUPPORTED: {
        "label": "UNSUPPORTED",
        "color": "#ef4444",
        "bg": "rgba(239, 68, 68, 0.12)",
        "border": "rgba(239, 68, 68, 0.35)",
    },
}

FILTER_OPTIONS = (
    "All claims",
    "Supported",
    "Partially supported",
    "Unsupported",
)


def init_state() -> None:
    """Initialize Streamlit session state keys safely."""
    defaults: dict[str, Any] = {
        "reference_text": "",
        "answer_text": "",
        "result": None,
        "error_message": "",
        "verdict_filter": "All claims",
        "ref_upload_sig": None,
        "ans_upload_sig": None,
        "uploader_nonce": 0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def apply_custom_css() -> None:
    """Apply restrained, high-contrast developer-tool styling."""
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #0b1120;
            color: #e2e8f0;
        }
        .block-container {
            max-width: 1200px;
            padding-top: 1.75rem;
            padding-bottom: 3rem;
        }
        .gc-header {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            padding: 1.1rem 1.35rem;
            background: #111827;
            border: 1px solid #1e293b;
            border-radius: 10px;
            margin-bottom: 1.25rem;
        }
        .gc-title {
            font-size: 1.5rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: #f8fafc;
            margin: 0;
        }
        .gc-subtitle {
            font-size: 0.92rem;
            color: #94a3b8;
            margin: 0.2rem 0 0 0;
        }
        .gc-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            font-size: 0.78rem;
            font-weight: 600;
            color: #93c5fd;
            background: rgba(59, 130, 246, 0.12);
            border: 1px solid rgba(59, 130, 246, 0.30);
            border-radius: 999px;
            padding: 0.3rem 0.75rem;
            white-space: nowrap;
        }
        .gc-dot {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: #3b82f6;
            display: inline-block;
        }
        .gc-metric-card {
            background: #111827;
            border: 1px solid #1e293b;
            border-radius: 10px;
            padding: 0.9rem 1rem;
            height: 100%;
        }
        .gc-metric-label {
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #94a3b8;
            margin-bottom: 0.35rem;
        }
        .gc-metric-value {
            font-size: 1.45rem;
            font-weight: 700;
            color: #f8fafc;
            line-height: 1.2;
        }
        .gc-badge {
            display: inline-block;
            font-size: 0.75rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            padding: 0.22rem 0.6rem;
            border-radius: 6px;
            border: 1px solid transparent;
        }
        .gc-compare-box {
            background: #0f172a;
            border: 1px solid #1e293b;
            border-radius: 8px;
            padding: 0.85rem 1rem;
            height: 100%;
        }
        .gc-compare-label {
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            margin-bottom: 0.4rem;
        }
        .gc-empty-state {
            background: #111827;
            border: 1px dashed #334155;
            border-radius: 10px;
            padding: 2rem 1.5rem;
            text-align: center;
            color: #94a3b8;
            margin-top: 1rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_badge(verdict: str, contradiction: bool = False) -> str:
    """Return an HTML verdict badge styled by verdict severity."""
    style = VERDICT_STYLES.get(verdict, VERDICT_STYLES[VERDICT_UNSUPPORTED])
    text = f"{style['label']} · CONTRADICTION" if contradiction else style["label"]
    return (
        f"<span class='gc-badge' style='color:{style['color']};"
        f"background:{style['bg']};border-color:{style['border']};'>"
        f"{html.escape(text)}</span>"
    )


def filter_claims(claims: list[dict[str, Any]], selected_filter: str) -> list[tuple[int, dict[str, Any]]]:
    """Filter claim records while preserving original 1-based claim indices."""
    mapping = {
        "Supported": VERDICT_SUPPORTED,
        "Partially supported": VERDICT_PARTIAL,
        "Unsupported": VERDICT_UNSUPPORTED,
    }
    target = mapping.get(selected_filter)
    indexed = list(enumerate(claims, start=1))
    if target is None:
        return indexed
    return [(idx, item) for idx, item in indexed if item.get("verdict") == target]


def format_single_claim_copy(idx: int, item: dict[str, Any]) -> str:
    """Format a single claim's verification result for easy copying."""
    evidence_text = (
        "\n".join(f"  - {ev}" for ev in item["evidence"])
        if item.get("evidence")
        else "  No supporting evidence found."
    )
    lines = [
        f"Claim {idx} [{item['verdict']}]"
        + (" (CONTRADICTION)" if item.get("contradiction") else ""),
        f"Claim      : {item['claim']}",
        "Evidence   :",
        evidence_text,
        f"Explanation: {item['explanation']}",
    ]
    return "\n".join(lines)


def _handle_upload(uploaded_file: Any, target_key: str, sig_key: str) -> None:
    """Read an uploaded .txt file into session state once per distinct upload."""
    if uploaded_file is None:
        return
    sig = (uploaded_file.name, uploaded_file.size)
    if st.session_state.get(sig_key) == sig:
        return
    try:
        content = uploaded_file.getvalue().decode("utf-8")
    except UnicodeDecodeError:
        st.session_state["error_message"] = (
            f"Could not decode '{uploaded_file.name}' as UTF-8 text."
        )
        return
    st.session_state[target_key] = content
    st.session_state[sig_key] = sig
    st.session_state["error_message"] = ""


def load_bundled_example(example_label: str) -> None:
    """Load one of the bundled example files using parse_example_file."""
    path = EXAMPLE_CATALOG[example_label]
    ref_text, ans_text = parse_example_file(path.read_text(encoding="utf-8"))
    st.session_state["reference_text"] = ref_text
    st.session_state["answer_text"] = ans_text
    st.session_state["result"] = None
    st.session_state["error_message"] = ""


def clear_reference() -> None:
    """Clear the reference text area and active results via button callback."""
    st.session_state["reference_text"] = ""
    st.session_state["ref_upload_sig"] = None
    st.session_state["result"] = None
    st.session_state["error_message"] = ""
    st.session_state["uploader_nonce"] += 1


def clear_answer() -> None:
    """Clear the answer text area and active results via button callback."""
    st.session_state["answer_text"] = ""
    st.session_state["ans_upload_sig"] = None
    st.session_state["result"] = None
    st.session_state["error_message"] = ""
    st.session_state["uploader_nonce"] += 1


def reset_workspace() -> None:
    """Reset inputs, uploaded files, filters, and verification results."""
    st.session_state["reference_text"] = ""
    st.session_state["answer_text"] = ""
    st.session_state["result"] = None
    st.session_state["error_message"] = ""
    st.session_state["verdict_filter"] = "All claims"
    st.session_state["ref_upload_sig"] = None
    st.session_state["ans_upload_sig"] = None
    st.session_state["uploader_nonce"] += 1


def run_verification(reference: str, answer: str) -> dict[str, Any] | None:
    """Validate inputs and invoke check_grounding, storing results or errors safely."""
    if not reference or not reference.strip():
        st.session_state["error_message"] = (
            "Please provide a Reference Document before verifying."
        )
        return None
    if not answer or not answer.strip():
        st.session_state["error_message"] = (
            "Please provide an AI Generated Answer before verifying."
        )
        return None

    try:
        result = check_grounding(reference, answer)
    except Exception as exc:  # pragma: no cover - defensive UI boundary
        st.session_state["error_message"] = f"Verification failed: {exc}"
        return None

    st.session_state["error_message"] = ""
    st.session_state["result"] = result
    st.session_state["verdict_filter"] = "All claims"
    return result


def render_header() -> str:
    """Render the top header and simple navigation selector."""
    st.markdown(
        """
        <div class="gc-header">
            <div>
                <div class="gc-title">GroundCheck</div>
                <p class="gc-subtitle">Evidence-based AI answer verification.</p>
            </div>
            <div class="gc-pill">
                <span class="gc-dot"></span>
                Deterministic verification engine
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    nav = st.radio(
        "Navigation",
        options=("Workspace", "Verification Guide"),
        horizontal=True,
        label_visibility="collapsed",
        key="nav_section",
    )
    return nav


def render_guide() -> None:
    """Render concise documentation on verdicts and deterministic checks."""
    st.markdown("### How GroundCheck Evaluates Answers")
    st.markdown(
        """
        GroundCheck splits the AI answer into individual claims, locates matching
        sentences in the reference document, and evaluates lexical coverage,
        numeric values, currencies, percentages, dates, negation parity,
        antonyms, and scope qualifiers.

        - **SUPPORTED**: Every material element of the claim is backed by the reference.
        - **PARTIALLY_SUPPORTED**: Core concepts match, but the claim adds ungrounded details,
          omits restrictive qualifiers (such as `only`), narrows `all` to `some`, or weakens `must` to `may`.
        - **UNSUPPORTED**: No sufficient reference evidence exists, or a direct contradiction
          (negation, antonym, numeric, currency, date, or scope conflict) is detected.

        *Note: GroundCheck is a deterministic rule-based heuristic checker, not a semantic entailment model.*
        """
    )


def render_results(result: dict[str, Any]) -> None:
    """Render summary metrics, export buttons, filters, and claim-level cards."""
    summary = result["summary"]
    overall = result["overall_verdict"]
    overall_style = VERDICT_STYLES.get(overall, VERDICT_STYLES[VERDICT_UNSUPPORTED])

    st.markdown("### Verification Results")

    m_cols = st.columns(5)
    cards = [
        ("Total Claims", str(summary["total_claims"]), "#f8fafc"),
        ("Supported", str(summary["supported"]), VERDICT_STYLES[VERDICT_SUPPORTED]["color"]),
        (
            "Partially Supported",
            str(summary["partially_supported"]),
            VERDICT_STYLES[VERDICT_PARTIAL]["color"],
        ),
        (
            "Unsupported",
            str(summary["unsupported"]),
            VERDICT_STYLES[VERDICT_UNSUPPORTED]["color"],
        ),
    ]
    for col, (label, val, color) in zip(m_cols[:4], cards):
        with col:
            st.markdown(
                f"""
                <div class="gc-metric-card">
                    <div class="gc-metric-label">{html.escape(label)}</div>
                    <div class="gc-metric-value" style="color:{color};">{html.escape(val)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with m_cols[4]:
        st.markdown(
            f"""
            <div class="gc-metric-card" style="border-color:{overall_style['border']};background:{overall_style['bg']};">
                <div class="gc-metric-label">Overall Verdict</div>
                <div class="gc-metric-value" style="font-size:1.05rem;color:{overall_style['color']};">
                    {html.escape(overall)}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    dl_col1, dl_col2, _ = st.columns([1.2, 1.2, 3.6])
    with dl_col1:
        st.download_button(
            label="Download Report (JSON)",
            data=json.dumps(result, indent=2),
            file_name="groundcheck_report.json",
            mime="application/json",
            use_container_width=True,
            key="download_json",
        )
    with dl_col2:
        st.download_button(
            label="Download Report (TXT)",
            data=format_report(result),
            file_name="groundcheck_report.txt",
            mime="text/plain",
            use_container_width=True,
            key="download_txt",
        )

    st.divider()

    filter_col, count_col = st.columns([3.5, 1.5])
    with filter_col:
        selected_filter = st.radio(
            "Filter claims by verdict",
            options=FILTER_OPTIONS,
            horizontal=True,
            key="verdict_filter",
        )

    filtered = filter_claims(result["claims"], selected_filter)
    with count_col:
        st.markdown(
            f"<div style='text-align:right;color:#94a3b8;padding-top:1.6rem;font-size:0.88rem;'>"
            f"Showing {len(filtered)} of {len(result['claims'])} claim(s)</div>",
            unsafe_allow_html=True,
        )

    if not filtered:
        st.info(f"No claims match the '{selected_filter}' filter.")
        return

    for idx, item in filtered:
        verdict = item["verdict"]
        contradiction = bool(item.get("contradiction"))
        snippet = item["claim"] if len(item["claim"]) <= 90 else item["claim"][:87] + "..."
        expander_title = f"Claim {idx} · [{verdict}] — {snippet}"

        with st.expander(expander_title, expanded=(verdict != VERDICT_SUPPORTED)):
            st.markdown(render_badge(verdict, contradiction), unsafe_allow_html=True)
            st.write("")

            left_cmp, right_cmp = st.columns(2)
            with left_cmp:
                st.markdown(
                    f"""
                    <div class="gc-compare-box">
                        <div class="gc-compare-label" style="color:#93c5fd;">AI-Generated Claim</div>
                        <div>{html.escape(item['claim'])}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with right_cmp:
                if item.get("evidence"):
                    ev_html = "<br><br>".join(html.escape(ev) for ev in item["evidence"])
                else:
                    ev_html = "<span style='color:#94a3b8;font-style:italic;'>No supporting evidence found.</span>"
                st.markdown(
                    f"""
                    <div class="gc-compare-box">
                        <div class="gc-compare-label" style="color:#6ee7b7;">Matched Reference Evidence</div>
                        <div>{ev_html}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            st.markdown(f"**Explanation:** {item['explanation']}")
            if contradiction:
                st.error(f"Contradiction detected: {item['explanation']}")

            with st.popover("Copyable claim summary") if hasattr(st, "popover") else st.container():
                st.code(format_single_claim_copy(idx, item), language="text")


def render_workspace() -> None:
    """Render the example loader, dual-pane input workspace, and results dashboard."""
    # Example loader & Reset bar
    ex_col, load_col, reset_col = st.columns([3.2, 1.1, 1.1])
    with ex_col:
        selected_example = st.selectbox(
            "Load Bundled Example",
            options=list(EXAMPLE_CATALOG.keys()),
            key="example_selector",
            label_visibility="collapsed",
        )
    with load_col:
        if st.button("Load Example", use_container_width=True, key="load_example_btn"):
            try:
                load_bundled_example(selected_example)
            except (OSError, ValueError) as exc:
                st.session_state["error_message"] = f"Failed to load example: {exc}"
    with reset_col:
        st.button(
            "Reset Workspace",
            use_container_width=True,
            key="reset_btn",
            on_click=reset_workspace,
        )

    nonce = st.session_state["uploader_nonce"]
    col_ref, col_ans = st.columns(2, gap="large")

    with col_ref:
        st.markdown("#### Reference Document")
        ref_upload = st.file_uploader(
            "Upload reference .txt file",
            type=["txt"],
            key=f"ref_uploader_{nonce}",
            label_visibility="collapsed",
        )
        _handle_upload(ref_upload, "reference_text", "ref_upload_sig")
        st.text_area(
            "Reference policy or source text",
            key="reference_text",
            height=240,
            placeholder="Paste authoritative policy or reference document text here...",
        )
        st.button("Clear Reference", key="clear_ref_btn", on_click=clear_reference)

    with col_ans:
        st.markdown("#### AI Generated Answer")
        ans_upload = st.file_uploader(
            "Upload answer .txt file",
            type=["txt"],
            key=f"ans_uploader_{nonce}",
            label_visibility="collapsed",
        )
        _handle_upload(ans_upload, "answer_text", "ans_upload_sig")
        st.text_area(
            "AI-generated answer text",
            key="answer_text",
            height=240,
            placeholder="Paste the AI-generated answer to verify here...",
        )
        st.button("Clear Answer", key="clear_ans_btn", on_click=clear_answer)

    st.write("")
    _, btn_col, _ = st.columns([2, 1.5, 2])
    with btn_col:
        verify_clicked = st.button(
            "Verify Answer",
            type="primary",
            use_container_width=True,
            key="verify_btn",
        )

    if verify_clicked:
        with st.spinner("Verifying claims against reference..."):
            run_verification(
                st.session_state["reference_text"],
                st.session_state["answer_text"],
            )

    if st.session_state["error_message"]:
        st.warning(st.session_state["error_message"])

    if st.session_state["result"] is not None:
        st.divider()
        render_results(st.session_state["result"])
    else:
        st.markdown(
            """
            <div class="gc-empty-state">
                <strong>No verification run yet.</strong><br/>
                Paste or upload a reference document and an AI-generated answer, or load a bundled example above, then click <strong>Verify Answer</strong>.
            </div>
            """,
            unsafe_allow_html=True,
        )


def main() -> None:
    """Configure page and render the GroundCheck Streamlit application."""
    st.set_page_config(
        page_title="GroundCheck — Evidence-Based AI Answer Verification",
        page_icon="✓",
        layout="wide",
    )
    init_state()
    apply_custom_css()
    nav = render_header()
    if nav == "Verification Guide":
        render_guide()
    else:
        render_workspace()


if __name__ == "__main__":
    main()
