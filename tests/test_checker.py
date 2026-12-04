"""Tests for the GroundCheck deterministic grounding checker and CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from groundcheck import check_grounding
from groundcheck.checker import (
    VERDICT_PARTIAL,
    VERDICT_SUPPORTED,
    VERDICT_UNSUPPORTED,
    split_claims,
)
from groundcheck.cli import main as cli_main
from groundcheck.cli import parse_example_file

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_supported_claims_and_overall_verdict() -> None:
    reference = (
        "Unused items in original packaging may be returned within 30 days of delivery. "
        "Standard refunds are processed within 5 to 7 business days."
    )
    answer = (
        "Unused items in original packaging can be returned within 30 days of delivery. "
        "Standard refunds are processed within 5 to 7 business days."
    )
    result = check_grounding(reference, answer)

    assert result["overall_verdict"] == VERDICT_SUPPORTED
    assert result["summary"]["total_claims"] == 2
    assert result["summary"]["supported"] == 2
    assert result["summary"]["contradictions"] == 0
    for claim in result["claims"]:
        assert claim["verdict"] == VERDICT_SUPPORTED
        assert claim["evidence"]
        assert claim["explanation"]


def test_unsupported_fabricated_claim_and_keyword_guard() -> None:
    reference = (
        "Customers can cancel subscriptions at any time. "
        "Support responds by email Monday through Friday."
    )
    answer = (
        "Customers can cancel subscriptions at any time. "
        "Customers receive a full refund after cancellation."
    )
    result = check_grounding(reference, answer)

    assert result["overall_verdict"] == VERDICT_PARTIAL
    assert result["claims"][0]["verdict"] == VERDICT_SUPPORTED
    assert result["claims"][1]["verdict"] == VERDICT_UNSUPPORTED
    assert result["claims"][1]["contradiction"] is False


def test_unsupported_keyword_overlap_only_is_rejected() -> None:
    reference = "Customers can contact support by email Monday through Friday."
    answer = "Customers receive a lifetime warranty and 24/7 VIP phone concierge by email."
    result = check_grounding(reference, answer)

    assert result["overall_verdict"] == VERDICT_UNSUPPORTED
    assert result["claims"][0]["verdict"] == VERDICT_UNSUPPORTED


def test_partially_supported_extra_ungrounded_detail() -> None:
    reference = "Annual plans are eligible for a full refund only if canceled within 14 days of purchase."
    answer = (
        "Annual plans are eligible for a full refund only if canceled within 14 days of purchase "
        "with instant bonus cashback rewards."
    )
    result = check_grounding(reference, answer)

    assert result["overall_verdict"] == VERDICT_PARTIAL
    assert result["claims"][0]["verdict"] == VERDICT_PARTIAL
    assert result["claims"][0]["evidence"]


def test_partially_supported_omitted_qualifier_and_must_vs_may() -> None:
    ref_only = "Only annual members get priority support."
    ans_unrestricted = "Members get priority support."
    res_only = check_grounding(ref_only, ans_unrestricted)
    assert res_only["claims"][0]["verdict"] == VERDICT_PARTIAL

    ref_must = "Customers must submit requests within 7 days."
    ans_may = "Customers may submit requests within 7 days."
    res_modal = check_grounding(ref_must, ans_may)
    assert res_modal["claims"][0]["verdict"] == VERDICT_PARTIAL


def test_partially_supported_all_vs_some_narrowing() -> None:
    reference = "All items must include original tags."
    answer = "Some items must include original tags."
    result = check_grounding(reference, answer)

    assert result["claims"][0]["verdict"] == VERDICT_PARTIAL


def test_scope_exclusivity_only_vs_all_is_contradiction() -> None:
    reference = "Only premium customers receive free delivery."
    answer = "All customers receive free delivery."
    result = check_grounding(reference, answer)

    assert result["overall_verdict"] == VERDICT_UNSUPPORTED
    assert result["claims"][0]["verdict"] == VERDICT_UNSUPPORTED
    assert result["claims"][0]["contradiction"] is True


def test_partially_supported_mixed_claims() -> None:
    reference = (
        "Data exports remain downloadable for 60 days after cancellation. "
        "Monthly subscriptions stay active until the end of the billing cycle."
    )
    answer = (
        "Data exports remain downloadable for 60 days after cancellation. "
        "Canceled accounts receive an automatic $50 loyalty voucher."
    )
    result = check_grounding(reference, answer)

    assert result["overall_verdict"] == VERDICT_PARTIAL
    assert result["summary"]["supported"] == 1
    assert result["summary"]["unsupported"] == 1
    assert result["claims"][0]["verdict"] == VERDICT_SUPPORTED
    assert result["claims"][1]["verdict"] == VERDICT_UNSUPPORTED


@pytest.mark.parametrize(
    ("reference", "answer"),
    [
        ("Members can pause plans.", "Members cannot pause plans."),
        ("Returns are allowed in store.", "Returns are prohibited in store."),
        ("Digital gift cards are non-refundable once delivered.", "Digital gift cards are refundable once delivered."),
        ("Standard shipping is free.", "Standard shipping is paid."),
        ("Return shipping incurs a $7 restocking fee.", "Return shipping is free."),
        ("Storage is limited to 100 GB.", "Storage is unlimited."),
        ("A receipt is required for returns.", "A receipt is optional for returns."),
        ("Requests must arrive before shipment.", "Requests must arrive after shipment."),
        ("Orders greater than $50 qualify.", "Orders less than $50 qualify."),
    ],
)
def test_negation_antonym_and_directional_contradictions(reference: str, answer: str) -> None:
    result = check_grounding(reference, answer)
    claim = result["claims"][0]

    assert result["overall_verdict"] == VERDICT_UNSUPPORTED
    assert claim["verdict"] == VERDICT_UNSUPPORTED
    assert claim["contradiction"] is True


def test_no_false_contradiction_when_reference_mentions_both_sides() -> None:
    reference = "Cancel before renewal, as refunds process after billing closes."
    answer = "Cancel before renewal."
    result = check_grounding(reference, answer)

    assert result["claims"][0]["verdict"] == VERDICT_SUPPORTED
    assert result["claims"][0]["contradiction"] is False


def test_numeric_percentage_currency_and_date_conflicts() -> None:
    # Duration conflict
    res_dur = check_grounding(
        "Products can be returned within 30 days.",
        "Products can be returned within 90 days.",
    )
    assert res_dur["claims"][0]["verdict"] == VERDICT_UNSUPPORTED
    assert res_dur["claims"][0]["contradiction"] is True

    # Percentage conflict
    res_pct = check_grounding(
        "A 5% restocking fee applies.",
        "A 50% restocking fee applies.",
    )
    assert res_pct["claims"][0]["verdict"] == VERDICT_UNSUPPORTED
    assert res_pct["claims"][0]["contradiction"] is True

    # Currency unit & value conflicts
    res_cur_unit = check_grounding("Shipping costs 15 USD.", "Shipping costs 15 EUR.")
    assert res_cur_unit["claims"][0]["verdict"] == VERDICT_UNSUPPORTED
    assert res_cur_unit["claims"][0]["contradiction"] is True

    res_cur_sym = check_grounding("Shipping costs $15.", "Shipping costs €15.")
    assert res_cur_sym["claims"][0]["verdict"] == VERDICT_UNSUPPORTED
    assert res_cur_sym["claims"][0]["contradiction"] is True

    res_cur_val = check_grounding("Shipping costs $15.", "Shipping costs $25.")
    assert res_cur_val["claims"][0]["verdict"] == VERDICT_UNSUPPORTED
    assert res_cur_val["claims"][0]["contradiction"] is True

    # Date equivalence vs conflict (including abbreviated month)
    ref_date = "Refunds are available on 2026-01-05 and postmarked by 2026-07-15."
    ok_date = check_grounding(
        "Refunds are available on 2026-01-05.",
        "Refunds are available on Jan. 5, 2026.",
    )
    assert ok_date["overall_verdict"] == VERDICT_SUPPORTED

    bad_date = check_grounding(ref_date, "Refunds are available on August 1, 2026.")
    assert bad_date["claims"][0]["verdict"] == VERDICT_UNSUPPORTED
    assert bad_date["claims"][0]["contradiction"] is True


def test_claim_splitting_preserves_decimals_dates_and_splits_clauses() -> None:
    text = (
        "Shipping costs $4.99 for small orders, and expedited delivery arrives in 2 days. "
        "Refunds are available on Jan. 5, 2026; tracking numbers are emailed automatically. "
        "Supported formats (e.g. PDF and CSV) are exported."
    )
    claims = split_claims(text)
    assert claims == [
        "Shipping costs $4.99 for small orders",
        "expedited delivery arrives in 2 days.",
        "Refunds are available on Jan. 5, 2026",
        "tracking numbers are emailed automatically.",
        "Supported formats (e.g. PDF and CSV) are exported.",
    ]


def test_compound_claim_evaluated_independently() -> None:
    reference = (
        "Customers can cancel subscriptions at any time. "
        "Refunds are processed within 5 days."
    )
    answer = "Customers can cancel subscriptions, and refunds are processed within 5 days."
    result = check_grounding(reference, answer)

    assert len(result["claims"]) == 2
    assert result["overall_verdict"] == VERDICT_SUPPORTED


def test_empty_and_whitespace_inputs() -> None:
    res_empty_ans = check_grounding("Returns are accepted within 30 days.", "   \n  ")
    assert res_empty_ans["overall_verdict"] == VERDICT_UNSUPPORTED
    assert res_empty_ans["summary"]["total_claims"] == 0
    assert res_empty_ans["claims"] == []

    res_empty_ref = check_grounding("   ", "Returns are accepted within 30 days.")
    assert res_empty_ref["overall_verdict"] == VERDICT_UNSUPPORTED
    assert res_empty_ref["claims"][0]["verdict"] == VERDICT_UNSUPPORTED
    assert res_empty_ref["claims"][0]["evidence"] == []


def test_cli_reference_answer_json_and_error_handling(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ref_file = tmp_path / "reference.txt"
    ans_file = tmp_path / "answer.txt"
    ref_file.write_text(
        "Warranty coverage lasts 24 months from the purchase date.", encoding="utf-8"
    )
    ans_file.write_text(
        "Warranty coverage lasts 24 months from the purchase date.\n"
        "Accidental water damage is also covered for free.",
        encoding="utf-8",
    )

    exit_code = cli_main(["--reference", str(ref_file), "--answer", str(ans_file)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "Overall Verdict : PARTIALLY_SUPPORTED" in captured.out
    assert "Claim 1: [SUPPORTED]" in captured.out
    assert "Claim 2: [UNSUPPORTED]" in captured.out

    json_code = cli_main(
        ["--reference", str(ref_file), "--answer", str(ans_file), "--json"]
    )
    parsed = json.loads(capsys.readouterr().out)
    assert json_code == 0
    assert parsed["overall_verdict"] == VERDICT_PARTIAL

    # Missing file returns exit code 2
    missing_code = cli_main(
        ["--reference", str(tmp_path / "nope.txt"), "--answer", str(ans_file)]
    )
    assert missing_code == 2
    assert "not found" in capsys.readouterr().err.lower()

    # Conflicting / missing CLI flags raise SystemExit(2)
    with pytest.raises(SystemExit) as exc_info:
        cli_main(["--reference", str(ref_file)])
    assert exc_info.value.code == 2


def test_cli_subprocess_module_execution_help() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "groundcheck", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "--reference" in proc.stdout
    assert "--answer" in proc.stdout


def test_bundled_examples_produce_expected_claim_and_overall_verdicts() -> None:
    supported_ref, supported_ans = parse_example_file(
        (EXAMPLES_DIR / "supported.txt").read_text(encoding="utf-8")
    )
    res_a = check_grounding(supported_ref, supported_ans)
    assert res_a["overall_verdict"] == VERDICT_SUPPORTED
    assert [c["verdict"] for c in res_a["claims"]] == [VERDICT_SUPPORTED] * 4

    unsup_ref, unsup_ans = parse_example_file(
        (EXAMPLES_DIR / "unsupported.txt").read_text(encoding="utf-8")
    )
    res_b = check_grounding(unsup_ref, unsup_ans)
    assert res_b["overall_verdict"] == VERDICT_UNSUPPORTED
    assert [c["verdict"] for c in res_b["claims"]] == [VERDICT_UNSUPPORTED] * 4
    assert res_b["summary"]["contradictions"] == 3

    part_ref, part_ans = parse_example_file(
        (EXAMPLES_DIR / "partial.txt").read_text(encoding="utf-8")
    )
    res_c = check_grounding(part_ref, part_ans)
    assert res_c["overall_verdict"] == VERDICT_PARTIAL
    assert [c["verdict"] for c in res_c["claims"]] == [
        VERDICT_SUPPORTED,
        VERDICT_PARTIAL,
        VERDICT_SUPPORTED,
        VERDICT_UNSUPPORTED,
    ]
