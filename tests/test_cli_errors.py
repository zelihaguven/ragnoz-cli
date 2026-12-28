from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from ragnoz.cli import app
from ragnoz.demo import demo_path

runner = CliRunner()

GOLDEN = str(demo_path() / "golden.jsonl")
VALID_TRACE = '{"question_id": "Q1", "answer": "Paris"}\n'


@pytest.mark.parametrize(("content", "expected"), [
    ((VALID_TRACE + '{"question_id": "Q2", "answer": \n').encode(), "satır 2: geçersiz JSON"),
    ((VALID_TRACE + "[1, 2]\n").encode(), "satır 2: JSON nesnesi (obje) bekleniyor"),
    (b'{"question_id": "Q1", "latency_ms": "x"}\n', "satır 1: latency_ms:"),
    ('{"question_id": "Q1", "answer": "şehir"}\n'.encode("cp1254"), "UTF-8"),
])
def test_unreadable_traces_end_with_a_message_not_a_traceback(tmp_path: Path, content: bytes, expected: str):
    traces = tmp_path / "traces.jsonl"
    traces.write_bytes(content)
    for args in (["import", str(traces)], ["eval", "--golden", GOLDEN, "--traces", str(traces)]):
        result = runner.invoke(app, args)
        assert result.exit_code == 1
        assert isinstance(result.exception, SystemExit), result.exception
        assert expected in " ".join(result.output.split())


def test_broken_golden_reports_file_line_and_field(tmp_path: Path):
    golden, traces = tmp_path / "golden.jsonl", tmp_path / "traces.jsonl"
    golden.write_text('{"id": "Q1", "question": "A?"}\n\n{"question": "B?"}\n', encoding="utf-8")
    traces.write_text(VALID_TRACE, encoding="utf-8")
    result = runner.invoke(app, ["eval", "--golden", str(golden), "--traces", str(traces)])
    assert result.exit_code == 1
    assert "golden.jsonl satır 3: id: Field required" in " ".join(result.output.split())


def test_broken_yaml_and_python_sources_end_with_a_message(tmp_path: Path):
    broken_yaml, broken_py = tmp_path / "architecture.yaml", tmp_path / "adapter.py"
    broken_yaml.write_text("modules:\n - {", encoding="utf-8")
    broken_py.write_text("def f(:\n", encoding="utf-8")
    for args in (["architecture", "approve", str(broken_yaml)], ["inspect", str(broken_py)]):
        result = runner.invoke(app, args)
        assert result.exit_code == 1
        assert isinstance(result.exception, SystemExit), result.exception
        assert "Girdi okunamadı" in result.output
