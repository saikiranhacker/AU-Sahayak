"""Benchmark runner: scorecard against the deck's targets. CLI: python -m eval.run [--real] [--limit N] [--verbose]"""
from __future__ import annotations

import json
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path

BENCH = Path(__file__).with_name("benchmark.json")
BENCH_REAL = Path(__file__).with_name("benchmark_real.json")
TARGETS = {"correctness": 90.0, "citation_accuracy": 95.0, "recall_at_5": 90.0,
           "unsupported_claim_rate": 2.0, "language_gap": 5.0, "p95_latency_ms": 6000.0}

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _numbers(s: str) -> set[str]:
    s = _DATE.sub(" ", (s or "").translate(_DEVANAGARI_DIGITS))
    return {n.strip(",").replace(",", "") for n in _NUM.findall(s)}


def _unsupported(resp: dict) -> bool:
    """Independent check: numbers in each cited block must appear in the quotes of the cards it cites."""
    cards = {c["n"]: c for c in resp.get("citations", [])}
    for b in resp.get("blocks", []):
        cites = b.get("cite") or []
        if not cites or b.get("t") in ("text", "note"):
            continue
        quote_text = " ".join(q for n in cites for q in cards.get(n, {}).get("quotes", []))
        if not quote_text or not _numbers(b.get("text", "")) <= _numbers(quote_text):
            return True
    return False


def _pct(a: int, b: int) -> float:
    return round(100.0 * a / b, 1) if b else 100.0


def run_benchmark(pipeline, path: Path | None = None, limit: int | None = None, verbose: bool = False,
                  progress=None) -> dict:
    """`progress(done, total, failures_so_far)` is called after every question (used by the admin console)."""
    from app.runtime import SessionManager

    from app import config

    default = BENCH if config.CORPUS == "sample" else BENCH_REAL
    qs = json.loads(Path(path or default).read_text("utf-8"))
    if limit:
        qs = qs[:limit]
    sm = SessionManager("eval-secret")
    pipeline.cache.clear()
    t0 = time.time()

    ok_by_lang: dict[str, list[int]] = {}
    failures, latencies, retrieval_misses = [], [], []
    llm_observations = []
    cite_total = cite_ok = rec_total = rec_hit = answered = unsupported = 0
    if progress:
        progress(0, len(qs), 0)

    for n, q in enumerate(qs, 1):
        _, sess, _ = sm.issue("eval")
        resp = {}
        for turn in q["turns"]:
            resp = pipeline.answer(sess, turn, None)
        latencies.append(resp.get("latency_ms", 0))
        answer = _norm(resp.get("answer", ""))
        llm_info = (resp.get("trace") or {}).get("llm")
        if isinstance(llm_info, dict):
            llm_observations.append({"id": q["id"], **llm_info})
        # when the LLM wrote the reply, the page wording is in the verified facts it was given; the reply itself is
        # paraphrased or translated, so it must keep every number of the expected phrase instead of the exact words
        facts = _norm((resp.get("trace") or {}).get("extractive_answer") or "") or answer
        problems = []
        if resp.get("status") != q["expect"]:
            problems.append(f"status={resp.get('status')}")
        for m in q.get("must", []):
            if _norm(m) in answer:
                continue
            if _norm(m) not in facts:
                problems.append(f"missing '{m}'")
            elif not _numbers(m) <= _numbers(answer):
                problems.append(f"reply dropped '{m}'")
        for m in q.get("must_not", []):
            if _norm(m) in answer:
                problems.append(f"forbidden '{m}'")
        if q.get("route") and (resp.get("routing") or {}).get("type") != q["route"]:
            problems.append(f"route={(resp.get('routing') or {}).get('type')}")
        correct = not problems
        ok_by_lang.setdefault(q["lang"], []).append(int(correct))

        if q["expect"] == "verified" and q.get("cite"):
            cite_total += 1
            urls = [c["url"] for c in resp.get("citations", [])]
            quotes = _norm(" ".join(x for c in resp.get("citations", []) for x in c.get("quotes", [])))
            good = (resp.get("status") == "verified"
                    and all(any(f in u for u in urls) for f in q["cite"])
                    and all(_norm(m) in quotes for m in q.get("must", [])))
            cite_ok += int(good)
            hits = (resp.get("trace", {}).get("retrieval") or {}).get("hits")
            if hits is not None:
                rec_total += 1
                found = any(f in h.get("url", "") for h in hits[:5] for f in q["cite"])
                rec_hit += int(found)
                if not found:
                    retrieval_misses.append({
                        "id": q["id"], "q": " / ".join(q["turns"]), "expected_cite": q["cite"],
                        "top5": [h.get("url", "") for h in hits[:5]],
                        "answer_citations": [c.get("url", "") for c in resp.get("citations", [])],
                    })
        if resp.get("status") in ("verified", "partial"):
            answered += 1
            unsupported += int(_unsupported(resp))
        if problems:
            failures.append({"id": q["id"], "q": " / ".join(q["turns"]), "expected": q["expect"],
                             "got": f"{resp.get('status')}: " + "; ".join(problems)})
            if verbose:
                print("FAIL", q["id"], q["turns"], problems, file=sys.stderr)
        if progress:
            progress(n, len(qs), len(failures))

    total = len(qs)
    correct_n = sum(sum(v) for v in ok_by_lang.values())
    by_lang = {lg: {"n": len(v), "correct_pct": _pct(sum(v), len(v))} for lg, v in ok_by_lang.items()}
    pcts = [v["correct_pct"] for v in by_lang.values()] or [0]
    lat = sorted(latencies) or [0]
    p50 = statistics.median(lat)
    p95 = lat[min(len(lat) - 1, int(len(lat) * 0.95))]
    vals = {
        "correctness": _pct(correct_n, total),
        "citation_accuracy": _pct(cite_ok, cite_total),
        "recall_at_5": _pct(rec_hit, rec_total),
        "unsupported_claim_rate": _pct(unsupported, answered),
        "language_gap": round(max(pcts) - min(pcts), 1),
        "p95_latency_ms": float(p95),
    }
    meta = {
        "correctness": ("Answer correctness", ">=", "%"), "citation_accuracy": ("Citation accuracy", ">=", "%"),
        "recall_at_5": ("Retrieval recall@5", ">=", "%"), "unsupported_claim_rate": ("Unsupported-claim rate", "<", "%"),
        "language_gap": ("Max language gap", "<=", " pts"), "p95_latency_ms": ("p95 latency", "<=", " ms"),
    }
    metrics = {}
    for k, (label, op, unit) in meta.items():
        v, tgt = vals[k], TARGETS[k]
        passed = v >= tgt if op == ">=" else (v < tgt if op == "<" else v <= tgt)
        metrics[k] = {"label": label, "value": f"{v:g}{unit}", "target": f"{op} {tgt:g}{unit}", "pass": passed}
    metrics["p50_latency_ms"] = {"label": "p50 latency", "value": f"{p50:g} ms", "target": "-", "pass": True}
    llm_summary = {
        "eligible_answers": len(llm_observations),
        "attempted": sum(info.get("reason") != "disabled" for info in llm_observations),
        "used": sum(bool(info.get("used")) for info in llm_observations),
        "fallbacks": sum(str(info.get("reason", "")).startswith(("call_failed:", "rejected:"))
                         for info in llm_observations),
        "tokens": sum(int(info.get("tokens", 0) or 0) for info in llm_observations),
    }
    llm_summary["fallback_cases"] = [
        {"id": info["id"], "reason": info.get("reason", "unknown")}
        for info in llm_observations
        if str(info.get("reason", "")).startswith(("call_failed:", "rejected:"))
    ]
    return {"total": total, "seconds": round(time.time() - t0, 2),
            "scorecard": {"metrics": metrics, "by_language": by_lang},
            "failures": failures, "retrieval_misses": retrieval_misses, "llm": llm_summary}


def main() -> None:
    import os

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ["CORPUS"] = "real" if "--real" in sys.argv else "sample"  # before any `app` import
    if "--llm" in sys.argv:
        os.environ["LLM_ENABLED"] = "1"
    else:
        os.environ.setdefault("LLM_ENABLED", "0")
    from app.ingest.indexer import IndexStore, run_crawl
    from app import llm
    from app.pipeline import Pipeline
    from app.sample_server import start_sample_server

    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    real = "--real" in sys.argv
    if real:
        from app.config import SNAPSHOT_DIR
        srv, base = start_sample_server(SNAPSHOT_DIR, prefix="/snapshot/")
    else:
        srv, base = start_sample_server()
    store = IndexStore(Path(tempfile.mkdtemp()))
    run_crawl(store, [base + ("/snapshot/sitemap.xml" if real else "/site/sitemap.xml")])
    rep = run_benchmark(Pipeline(store), limit=limit, verbose="--verbose" in sys.argv)
    srv.shutdown()
    print(f"{rep['total']} questions in {rep['seconds']}s")
    for k, m in rep["scorecard"]["metrics"].items():
        print(f"  {'PASS' if m['pass'] else 'FAIL'}  {m['label']:<26}{m['value']:>10}   target {m['target']}")
    for lg, v in rep["scorecard"]["by_language"].items():
        print(f"  {lg:<9} n={v['n']:<4} correct={v['correct_pct']}%")
    if "--llm" in sys.argv:
        print(f"  LLM {llm.config.LLM_PROVIDER or 'unconfigured'}: {rep['llm']['used']} used, "
              f"{rep['llm']['fallbacks']} fallbacks, {rep['llm']['tokens']} reported tokens")
    else:
        print("  LLM disabled for this benchmark")
    print(f"{len(rep['failures'])} failures")
    Path(__file__).with_name("report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), "utf-8")
    for f in rep["failures"][:60]:
        print("  -", f["id"], "|", f["q"][:70], "|", f["got"][:90])


if __name__ == "__main__":
    main()
