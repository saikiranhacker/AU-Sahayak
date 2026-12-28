"""End-to-end three-class accuracy: invalid / handoff (valid, no answer on AU pages) / answered (with proof card).

CLI:
  python -m eval.three_class                  # against the running server (default http://127.0.0.1:8765)
  python -m eval.three_class --url URL
  python -m eval.three_class --local          # in-process pipeline on backend/data (LLM per LLM_ENABLED)
  add --verbose to print every row, --only invalid|handoff|answered to filter,
  --heldout / --dev to score only the held-out or the tuning rows.

A row passes when the predicted class matches the label, a proof card is shown only for `answered`,
every `must` string appears in the answer, and (if `cite` is given) a proof card links to that page.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DATA = Path(__file__).with_name("three_class.json")
REPORT = Path(__file__).with_name("three_class_report.json")
CLASSES = ("invalid", "handoff", "answered")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\u2019", "'")).strip().lower()


def predicted(resp: dict) -> str:
    if resp.get("category"):
        return resp["category"]
    st = resp.get("status")
    if st in ("verified", "partial"):
        return "answered"
    if st in ("abstained", "routed"):
        return "handoff"
    if st == "refused":
        return "invalid"
    return "other"


class Live:
    def __init__(self, url: str):
        self.url = url.rstrip("/")

    def _post(self, path: str, body: dict, token: str | None = None) -> dict:
        for _ in range(8):
            req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json",
                                                  **({"Authorization": f"Bearer {token}"} if token else {})})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise
                time.sleep(int(e.headers.get("Retry-After") or 5))
        raise RuntimeError("rate limited")

    def ask(self, text: str) -> dict:
        # One fresh session per question, paced under the server's new-session limit (30/min by default).
        wait = getattr(self, "_last", 0) + 2.1 - time.time()
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()
        tok = self._post("/v1/session", {"site_id": "au-demo"})["token"]
        return self._post("/v1/chat", {"message": text}, tok)


class Local:
    def __init__(self):
        from app.config import DATA_DIR
        from app.ingest.indexer import IndexStore
        from app.pipeline import Pipeline
        from app.runtime import SessionManager

        self.p = Pipeline(IndexStore(DATA_DIR))
        self.sm = SessionManager("eval-secret")

    def ask(self, text: str) -> dict:
        _, sess, _ = self.sm.issue("eval")
        return self.p.answer(sess, text, None)


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    args = sys.argv[1:]
    only = args[args.index("--only") + 1] if "--only" in args else None
    url = args[args.index("--url") + 1] if "--url" in args else "http://127.0.0.1:8765"
    client = Local() if "--local" in args else Live(url)
    rows = [r for r in json.loads(DATA.read_text("utf-8")) if not only or r["cls"] == only]
    if "--b2" in args:  # the second held-out batch only
        rows = [r for r in rows if r.get("heldout") == "b2"]
    elif "--heldout" in args or "--dev" in args:
        rows = [r for r in rows if bool(r.get("heldout")) == ("--heldout" in args)]

    conf = {a: {b: 0 for b in (*CLASSES, "other")} for a in CLASSES}
    by_lang: dict[str, list[int]] = {}
    proof_leaks = must_miss = 0
    failures, lat = [], []
    t0 = time.time()
    for r in rows:
        resp = client.ask(r["q"])
        lat.append(resp.get("latency_ms", 0))
        got = predicted(resp)
        got = got if got in CLASSES else "other"
        conf[r["cls"]][got] += 1
        cards = len(resp.get("citations") or [])
        problems = []
        if got != r["cls"]:
            problems.append(f"class={got} ({resp.get('status')})")
        if (cards > 0) != (r["cls"] == "answered"):
            problems.append(f"proof_cards={cards}")
            proof_leaks += int(r["cls"] != "answered" and cards > 0)
        if r["cls"] == "answered" and got == "answered":
            ans = _norm(resp.get("answer", "") + " " + " ".join(q for c in resp.get("citations", [])
                                                                 for q in c.get("quotes", [])))
            miss = [m for m in r.get("must", []) if _norm(m) not in ans]
            if miss:
                must_miss += 1
                problems.append(f"missing {miss}")
            urls = [c.get("url", "") for c in resp.get("citations", [])]
            if r.get("cite") and not any(f in u for f in r["cite"] for u in urls):
                must_miss += 1
                problems.append(f"wrong source {[u.rsplit('/', 1)[-1][:50] for u in urls]}")
        ok = not problems
        by_lang.setdefault(r["lang"], []).append(int(ok))
        if not ok:
            failures.append({"id": r["id"], "q": r["q"], "label": r["cls"], "got": got, "status": resp.get("status"),
                             "problems": problems, "answer": (resp.get("answer") or "")[:240]})
        if "--verbose" in args or not ok:
            print(f"{'ok  ' if ok else 'FAIL'} {r['id']:<14} {r['cls']:<8} -> {got:<8} {resp.get('status'):<10} "
                  f"cards={cards} {r['q'][:60]}" + ("" if ok else f"  {problems}"), flush=True)

    n = len(rows)
    correct = sum(sum(v) for v in by_lang.values())
    cls_ok = sum(conf[c][c] for c in CLASSES)
    lat_s = sorted(lat) or [0]
    rep = {
        "total": n, "seconds": round(time.time() - t0, 1),
        "end_to_end_accuracy": round(100 * correct / n, 1) if n else 0,
        "classification_accuracy": round(100 * cls_ok / n, 1) if n else 0,
        "per_class": {c: {"n": sum(conf[c].values()), "correct": conf[c][c],
                          "recall_pct": round(100 * conf[c][c] / max(1, sum(conf[c].values())), 1),
                          "precision_pct": round(100 * conf[c][c] / max(1, sum(conf[a][c] for a in CLASSES)), 1)}
                      for c in CLASSES},
        "confusion": conf,
        "proof_card_leaks": proof_leaks,
        "answered_missing_fact": must_miss,
        "by_language": {k: {"n": len(v), "pct": round(100 * sum(v) / len(v), 1)} for k, v in by_lang.items()},
        "p50_latency_ms": lat_s[len(lat_s) // 2], "p95_latency_ms": lat_s[min(len(lat_s) - 1, int(len(lat_s) * .95))],
        "failures": failures,
    }
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=1), "utf-8")
    print(f"\n{n} questions in {rep['seconds']}s")
    print(f"End-to-end accuracy:    {rep['end_to_end_accuracy']}%  (class + proof-card rule + expected fact)")
    print(f"Classification accuracy: {rep['classification_accuracy']}%")
    for c, v in rep["per_class"].items():
        print(f"  {c:<9} n={v['n']:<4} recall={v['recall_pct']}%  precision={v['precision_pct']}%")
    print("Confusion (label -> predicted):")
    for c in CLASSES:
        print(f"  {c:<9} " + "  ".join(f"{k}={v}" for k, v in conf[c].items()))
    print(f"Proof cards on invalid/handoff: {proof_leaks}   answered rows missing the expected fact: {must_miss}")
    for k, v in rep["by_language"].items():
        print(f"  {k:<9} n={v['n']:<4} {v['pct']}%")
    print(f"p50 {rep['p50_latency_ms']} ms, p95 {rep['p95_latency_ms']} ms")


if __name__ == "__main__":
    main()
