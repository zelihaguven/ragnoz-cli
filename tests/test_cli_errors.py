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


_ADAPTER_WITHOUT_CORPUS = '''
class Adapter:
    def load_documents(self): raise RuntimeError("authorization=never-print-this")
    def chunk(self, documents): return documents
    def index(self, chunks): return chunks
    def retrieve(self, question, index): return index
    def generate(self, question, context): return "Paris"
    def with_experiment(self, recommendation_id): return self
def build(): return Adapter()
'''


def test_adapter_failures_say_which_step_failed_without_the_raw_error(tmp_path: Path):
    adapter = tmp_path / "adapter.py"
    adapter.write_text(_ADAPTER_WITHOUT_CORPUS, encoding="utf-8")
    broken_golden = tmp_path / "golden.jsonl"
    broken_golden.write_text('{"question": "A?"}\n', encoding="utf-8")
    cache = ["--cache-dir", str(tmp_path / "cache")]
    for args, expected in [
        (["run", "--golden", GOLDEN, "--adapter", "no-colon"], "module:function"),
        (["run", "--golden", GOLDEN, "--adapter", "no_such_module:build"], "no_such_module"),
        (["run", "--golden", GOLDEN, "--adapter", f"{adapter}:missing"], "factory bulunamadı"),
        (["run", "--golden", str(broken_golden), "--adapter", f"{adapter}:build"], "satır 1: id"),
        (["run", "--golden", GOLDEN, "--adapter", f"{adapter}:build"], "Doküman yükleme aşaması başarısız (RuntimeError)"),
        (["experiment", "run", "rec-001", "--golden", GOLDEN, "--adapter", f"{adapter}:build"], "Doküman yükleme"),
    ]:
        result = runner.invoke(app, args + cache)
        assert result.exit_code != 0
        assert isinstance(result.exception, SystemExit), result.exception
        assert expected in " ".join(result.output.replace("│", " ").split()), result.output
        assert "never-print-this" not in result.output


def test_diagnose_accepts_short_string_modules_and_rejects_a_module_list(tmp_path: Path):
    traces, architecture = tmp_path / "traces.jsonl", tmp_path / "architecture.yaml"
    traces.write_text(VALID_TRACE, encoding="utf-8")
    args = ["diagnose", "--golden", GOLDEN, "--traces", str(traces), "--architecture", str(architecture),
            "--output", str(tmp_path / "diagnosis.json")]
    architecture.write_text("modules:\n  indexing: faiss\n  retrieval: bm25\n", encoding="utf-8")
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    architecture.write_text("modules: [faiss, bm25]\n", encoding="utf-8")
    result = runner.invoke(app, args)
    assert result.exit_code == 1
    assert "Mimari dosyası kullanılamadı" in result.output


@pytest.mark.parametrize(("content", "message"), [
    ("düz metin", "kayıt listesi"),
    ("foo: 1", "kayıt listesi"),
    ("- a", "golden.yaml kayıt 1"),
    ("- {id: Q1, question: Soru}\n- {id: Q2}", "golden.yaml kayıt 2: question"),
])
def test_yaml_golden_that_is_not_a_record_list_is_rejected_with_a_message(tmp_path: Path, content: str, message: str):
    golden, traces = tmp_path / "golden.yaml", tmp_path / "traces.jsonl"
    golden.write_text(content, encoding="utf-8")
    traces.write_text("", encoding="utf-8")
    for command in (["golden", "validate", str(golden)], ["eval", "--golden", str(golden), "--traces", str(traces),
                                                          "--output", str(tmp_path / "runs")]):
        result = runner.invoke(app, command)
        assert result.exit_code == 1
        assert isinstance(result.exception, SystemExit)
        assert message in " ".join(result.output.split())
