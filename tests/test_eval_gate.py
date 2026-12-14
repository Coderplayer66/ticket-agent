from eval.report import generate_report
from eval.run_eval import evaluate_release_gate, release_gate_exit_code


def test_report_marks_zero_pass_rate_as_unshippable():
    data = {
        "timestamp": "2026-04-21 10:00:00",
        "overall": {"total": 20, "passed": 0, "accuracy": 0.0},
        "layered": {
            "by_field": {},
            "by_source": {},
        },
        "results": [],
    }

    report = generate_report(data)

    assert "❌ 系统不可用，禁止上线" in report
    assert "暂无显著优化点" not in report


def test_release_gate_fails_when_key_field_accuracy_is_below_threshold():
    layered = {
        "by_field": {
            "issue_type": {"accuracy": 0.91},
            "severity": {"accuracy": 0.89},
            "path": {"accuracy": 0.95},
        }
    }

    gate = evaluate_release_gate(0.9, layered)

    assert gate["passed"] is False
    assert gate["failing_fields"] == [
        {"field": "severity", "accuracy": 0.89, "threshold": 0.9}
    ]


def test_release_gate_passes_only_when_overall_and_key_fields_all_meet_thresholds():
    layered = {
        "by_field": {
            "issue_type": {"accuracy": 0.9},
            "severity": {"accuracy": 0.92},
            "path": {"accuracy": 0.94},
        }
    }

    gate = evaluate_release_gate(0.88, layered)

    assert gate["passed"] is True
    assert gate["failing_fields"] == []


def test_release_gate_exit_code_is_nonzero_on_failure():
    release_gate = {
        "passed": False,
        "min_pass_rate": 0.85,
        "overall_accuracy": 0.6,
        "failing_fields": [
            {"field": "path", "accuracy": 0.7, "threshold": 0.9}
        ],
    }

    assert release_gate_exit_code(release_gate) == 1
