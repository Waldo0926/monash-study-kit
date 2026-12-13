"""Offline tests for the synthetic content_index retrieval benchmark."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path


def _load_benchmark():
    script = Path(__file__).resolve().parent.parent / "scripts" / "benchmark_retrieval.py"
    spec = importlib.util.spec_from_file_location("benchmark_retrieval", script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_synthetic_retrieval_benchmark_passes_and_writes_reports(tmp_path):
    bench = _load_benchmark()
    json_out = tmp_path / "bench.json"
    md_out = tmp_path / "bench.md"
    exit_code = bench.main(["--json-out", str(json_out), "--md-out", str(md_out)])
    assert exit_code == 0
    report = json.loads(json_out.read_text(encoding="utf-8"))
    assert report["total_queries"] >= 12
    assert report["recall_at_5"] >= 0.9
    assert report["mrr"] > 0.8
    assert md_out.is_file()
    md = md_out.read_text(encoding="utf-8")
    assert "Retrieval Benchmark Report" in md
    assert "Recall@5" in md
