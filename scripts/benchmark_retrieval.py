"""Reproducible synthetic full-text retrieval benchmark for content_index."""
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
import time
import zipfile
from pathlib import Path

from monash_study_kit import content_index as CI
from monash_study_kit import edlib, lessons, moodlelib

SYNTHETIC_MOODLE_FILES = {
    "FIT9001/Week 01/lecture-notes.md": (
        "# Week 1 Overview\n\n"
        "Deterministic finite automata accept regular languages using state transitions.\n\n"
        "Pumping lemma shows non-regular languages cannot be recognized by finite memory.\n"
    ),
    "FIT9001/Week 03/lecture-recording.transcript.md": (
        "**[02:15]** Welcome to week three on context free grammars and parse trees.\n\n"
        "**[14:40]** Ambiguous grammars produce multiple leftmost derivations for one string.\n\n"
        "**[28:05]** CYK algorithm runs in cubic time using Chomsky normal form tables.\n"
    ),
    "FIT9001/Week 05/starter-pack.zip": {
        "src/parser_helper.py": (
            "def parse_tokens(stream):\n"
            "    \"\"\"Recursive descent parser for arithmetic expressions.\"\"\"\n"
            "    return list(stream)\n"
        ),
        "README.txt": "Run pytest on parser_helper before submitting task two.",
    },
    "FIT9001/Week 07/assignment-rubric.md": (
        "# Assignment 2 Rubric\n\n"
        "Marks are split across correctness (60%), edge-case testing (25%), and clarity (15%).\n"
    ),
    "FIT9002/Week 02/concurrency-slides.md": (
        "# Locks and Semaphores\n\n"
        "Compare mutex locks and counting semaphores for bounded buffer synchronization.\n\n"
        "Deadlock requires mutual exclusion, hold and wait, no preemption, and circular wait.\n"
    ),
    "FIT9002/Week 04/raft-consensus.txt": (
        "Raft elects a leader via randomized election timeouts and replicates log entries.\n"
    ),
}

SYNTHETIC_ED_LESSONS = [
    ("FIT9001", "Week 04 Lab", "lab4-guide.md", "Turing machine deciders halt on every input string."),
    ("FIT9002", "Week 06 Lab", "memory-notes.md", "Page replacement algorithms compare LRU against FIFO anomalies."),
]

SYNTHETIC_QUERIES = [
    {"query": "finite automata", "course": "FIT9001", "expected": "FIT9001/Week 01/lecture-notes.md"},
    {"query": "pumping lemma", "course": "FIT9001", "expected": "FIT9001/Week 01/lecture-notes.md"},
    {"query": '"leftmost derivations"', "course": "FIT9001", "expected": "FIT9001/Week 03/lecture-recording.transcript.md", "loc": "14:40"},
    {"query": "Chomsky normal form", "course": "FIT9001", "expected": "FIT9001/Week 03/lecture-recording.transcript.md", "loc": "28:05"},
    {"query": "recursive descent", "course": "FIT9001", "expected": "FIT9001/Week 05/starter-pack.zip", "inner": "src/parser_helper.py"},
    {"query": "parser_helper", "course": "FIT9001", "expected": "FIT9001/Week 05/starter-pack.zip"},
    {"query": "rubric edge-case", "course": "FIT9001", "expected": "FIT9001/Week 07/assignment-rubric.md"},
    {"query": "Turing deciders", "course": "FIT9001", "expected": "ed:FIT9001/lab4-guide.md"},
    {"query": "bounded buffer", "course": "FIT9002", "expected": "FIT9002/Week 02/concurrency-slides.md"},
    {"query": "circular wait", "course": "FIT9002", "expected": "FIT9002/Week 02/concurrency-slides.md"},
    {"query": "election*", "course": "FIT9002", "expected": "FIT9002/Week 04/raft-consensus.txt"},
    {"query": "page replacement", "course": "FIT9002", "expected": "ed:FIT9002/memory-notes.md"},
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * pct))))
    return ordered[idx]


def _write_fixtures(files_dir: Path, ed_dir: Path, ed_con: sqlite3.Connection) -> None:
    for rel, content in SYNTHETIC_MOODLE_FILES.items():
        target = files_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, dict):
            with zipfile.ZipFile(target, "w") as zf:
                for inner, body in content.items():
                    zf.writestr(inner, body)
        else:
            target.write_text(content, encoding="utf-8")

    ed_con.execute("INSERT INTO courses (id, code, name, tracked) VALUES (1, 'FIT9001', 'Theory', 1)")
    ed_con.execute("INSERT INTO courses (id, code, name, tracked) VALUES (2, 'FIT9002', 'Systems', 1)")
    for idx, (code, lesson_title, fname, body) in enumerate(SYNTHETIC_ED_LESSONS, 1):
        cid = 1 if code == "FIT9001" else 2
        ed_con.execute("INSERT INTO lessons (id, course_id, title, idx) VALUES (?, ?, ?, ?)", (idx, cid, lesson_title, idx))
        rel = f"{code}/{fname}"
        dest = ed_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")
        ed_con.execute(
            "INSERT INTO lesson_files (id, lesson_id, course_id, title, local_path, idx) VALUES (?, ?, ?, ?, ?, 1)",
            (idx, idx, cid, fname, rel),
        )
    ed_con.commit()


def run_benchmark(workspace: Path | None = None) -> dict:
    """Index synthetic multi-format fixtures in an isolated directory and measure Recall@5, MRR, and latency."""
    if workspace is None:
        with tempfile.TemporaryDirectory(prefix="study-kit-bench-") as tmp:
            return run_benchmark(Path(tmp))

    files_dir = workspace / "files"
    ed_dir = workspace / "ed-files"
    moodle_db = workspace / "moodle.db"
    ed_db = workspace / "ed.db"

    old_files, old_ed_files, old_ed_db, old_data_dir = CI.FILES_DIR, CI.ED_FILES_DIR, CI.ED_DB, moodlelib.DATA_DIR
    CI.FILES_DIR = files_dir
    CI.ED_FILES_DIR = ed_dir
    CI.ED_DB = ed_db
    moodlelib.DATA_DIR = workspace

    mcon = moodlelib.db_connect(moodle_db)
    econ = edlib.db_connect(ed_db)
    lessons.ensure_lessons_schema(econ)
    try:
        _write_fixtures(files_dir, ed_dir, econ)
        econ.close()
        econ = None
        t0 = time.perf_counter()
        index_stats = CI.index(mcon)
        index_ms = (time.perf_counter() - t0) * 1000.0

        cases = []
        latencies_ms: list[float] = []
        for case in SYNTHETIC_QUERIES:
            qt0 = time.perf_counter()
            hits = CI.search(mcon, case["query"], case.get("course"), limit=5)
            elapsed_ms = (time.perf_counter() - qt0) * 1000.0
            latencies_ms.append(elapsed_ms)

            rank = None
            for idx, hit in enumerate(hits, 1):
                if hit.get("path") != case["expected"]:
                    continue
                if case.get("loc") and hit.get("loc") != case["loc"]:
                    continue
                if case.get("inner") and hit.get("inner") != case["inner"]:
                    continue
                rank = idx
                break

            cases.append({
                "query": case["query"],
                "course": case.get("course"),
                "expected": case["expected"],
                "hit": rank is not None,
                "rank": rank,
                "latency_ms": round(elapsed_ms, 3),
                "top5_paths": [h.get("path") for h in hits],
            })

        total = len(cases)
        hits_count = sum(1 for c in cases if c["hit"])
        mrr = sum((1.0 / c["rank"]) for c in cases if c["rank"] is not None) / max(total, 1)
        return {
            "total_queries": total,
            "hits": hits_count,
            "recall_at_5": round(hits_count / max(total, 1), 4),
            "mrr": round(mrr, 4),
            "index_ms": round(index_ms, 3),
            "p50_ms": round(_percentile(latencies_ms, 0.5), 3),
            "p95_ms": round(_percentile(latencies_ms, 0.95), 3),
            "indexed_files": index_stats["indexed"],
            "indexed_chunks": index_stats["chunks"],
            "cases": cases,
        }
    finally:
        mcon.close()
        if econ is not None:
            econ.close()
        CI.FILES_DIR, CI.ED_FILES_DIR, CI.ED_DB, moodlelib.DATA_DIR = (
            old_files, old_ed_files, old_ed_db, old_data_dir
        )


def format_markdown(report: dict) -> str:
    lines = [
        "# Retrieval Benchmark Report (Synthetic Fixtures)",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Queries | {report['total_queries']} |",
        f"| Recall@5 | {report['recall_at_5'] * 100:.1f}% |",
        f"| MRR | {report['mrr']:.4f} |",
        f"| Index time | {report['index_ms']:.2f} ms ({report['indexed_files']} files, {report['indexed_chunks']} chunks) |",
        f"| Search P50 / P95 | {report['p50_ms']:.2f} ms / {report['p95_ms']:.2f} ms |",
        "",
        "## Per-query results",
        "",
        "| Query | Course | Expected | Rank | Latency (ms) |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for case in report["cases"]:
        rank = str(case["rank"]) if case["rank"] is not None else "MISS"
        lines.append(
            f"| `{case['query']}` | {case['course'] or '-'} | `{case['expected']}` | {rank} | {case['latency_ms']:.2f} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run synthetic content_index retrieval benchmark.")
    ap.add_argument("--json-out", type=Path, help="Optional path to write JSON benchmark output.")
    ap.add_argument("--md-out", type=Path, help="Optional path to write Markdown benchmark summary.")
    ap.add_argument("--min-recall", type=float, default=0.9, help="Minimum required Recall@5 (default: 0.9).")
    args = ap.parse_args(argv)

    report = run_benchmark()
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(payload + "\n", encoding="utf-8")
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(format_markdown(report), encoding="utf-8")
    print(payload)
    return 0 if report["recall_at_5"] >= args.min_recall else 1


if __name__ == "__main__":
    raise SystemExit(main())
