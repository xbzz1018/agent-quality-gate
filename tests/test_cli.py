import argparse
import json

import pytest

from agent_quality_harness.cli import gate_command, gate_exit_code


def test_gate_cli_exit_codes() -> None:
    assert gate_exit_code("ship") == 0
    assert gate_exit_code("warn") == 0
    assert gate_exit_code("block") != 0
    assert gate_exit_code("failed") != 0


def test_gate_cli_warn_prints_github_annotation(tmp_path, capsys) -> None:
    report = tmp_path / "gate.json"
    report.write_text(
        json.dumps(
            {
                "decision": "warn",
                "reasons": [
                    {
                        "severity": "warn",
                        "rule_id": "latency_growth",
                        "threshold": 0.2,
                        "actual": 0.21,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    args = argparse.Namespace(report=report, run_id=None, api_url="")

    assert gate_command(args) == 0
    assert "::warning::" in capsys.readouterr().out


@pytest.mark.parametrize(
    "report",
    [
        None,
        [],
        {"decision": "unknown"},
        {"decision": "ship", "reasons": None},
        {"decision": "ship", "reasons": [{"severity": "info"}, None]},
        {"decision": "ship", "reasons": [{"severity": 1}]},
    ],
)
def test_bad_report_never_prints_a_partial_decision(report, tmp_path, capsys) -> None:
    path = tmp_path / "gate.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    assert gate_command(argparse.Namespace(report=path)) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith("FAILED:")


def test_missing_baseline_explains_why_the_run_has_no_decision(tmp_path, capsys) -> None:
    path = tmp_path / "gate.json"
    path.write_text('{"status":"baseline_required","run_id":1}', encoding="utf-8")
    assert gate_command(argparse.Namespace(report=path)) == 2
    assert "baseline" in capsys.readouterr().err
