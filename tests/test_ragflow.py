import json
from pathlib import Path

import pytest

from agent_quality_harness.cli import build_parser
from agent_quality_harness.ragflow import compare_retrieval

FIXTURE = Path(__file__).parent / "fixtures" / "ragflow-retrieval.json"


def run_comparison(path, *flags):
    args = build_parser().parse_args(["ragflow-compare", "--cases", str(path), *flags])
    return args.handler(args)


def test_loss_does_not_disappear_when_mean_recall_improves(capsys):
    assert run_comparison(FIXTURE, "--k", "2", "--fail-on-loss") == 1
    report = json.loads(capsys.readouterr().out)
    assert report["mean_recall"] == {"baseline": 0.5, "candidate": 0.75}
    refund, shipping = report["cases"]
    assert refund["candidate"] == {"first_rank": 1, "recall": 0.5}
    assert refund["lost"] == ["form"]
    assert shipping["baseline"] == {"first_rank": None, "recall": 0}
    assert shipping["candidate"]["first_rank"] == 2
    assert shipping["gained"] == ["rates"]
    assert run_comparison(FIXTURE, "--k", "2") == 0
    assert run_comparison(FIXTURE, "--k", "3", "--fail-on-loss") == 0


@pytest.mark.parametrize(
    "response",
    [
        {"code": 102, "message": "private"},
        {"code": False, "data": {"chunks": []}},
        {"code": 0, "data": {}},
        {"code": 0, "data": {"chunks": [{"id": "private"}]}},
        {"code": 0, "data": {"chunks": [{"document_id": " "}]}},
    ],
)
def test_bad_response_after_valid_case_aborts_without_echoing_input(response, tmp_path, capsys):
    cases = json.loads(FIXTURE.read_text())
    cases[1]["candidate"] = response
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    assert run_comparison(path) == 2
    output = capsys.readouterr()
    assert not output.out
    assert "1.candidate" in output.err
    assert "private" not in output.err


def test_rejects_ambiguous_cases_and_empty_denominators():
    cases = json.loads(FIXTURE.read_text())
    with pytest.raises(ValueError, match="positive"):
        compare_retrieval(cases, 0)
    with pytest.raises(ValueError, match="duplicate"):
        compare_retrieval(cases * 2, 2)
    with pytest.raises(ValueError, match="root"):
        compare_retrieval([], 2)
    cases[0]["expected_document_ids"] = []
    with pytest.raises(ValueError, match="expected_document_ids"):
        compare_retrieval(cases, 2)


def test_larger_cutoff_does_not_mask_an_earlier_loss(capsys):
    flags = ["--k", "2", "--k", "2", "--k", "3", "--fail-on-loss"]
    assert run_comparison(FIXTURE, *flags) == 1
    small, large = json.loads(capsys.readouterr().out)["reports"]
    assert [small["k"], large["k"]] == [2, 3]
    assert small["cases"][0]["lost"] == ["form"]
    assert large["cases"][0]["lost"] == []
    assert small["hit_rate"] == {"baseline": 0.5, "candidate": 1.0}
    assert small["mrr"] == {"baseline": 0.5, "candidate": 0.75}


def test_invalid_cutoff_produces_no_partial_report(capsys):
    assert run_comparison(FIXTURE, "--k", "0", "--k", "3") == 2
    assert not capsys.readouterr().out


def test_default_and_duplicate_cutoffs_preserve_single_report(capsys):
    assert run_comparison(FIXTURE) == 0
    default = json.loads(capsys.readouterr().out)
    assert default["k"] == 5
    assert set(default) == {"k", "mean_recall", "cases"}
    assert run_comparison(FIXTURE, "--k", "5", "--k", "5") == 0
    assert json.loads(capsys.readouterr().out) == default
