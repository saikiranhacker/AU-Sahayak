import tempfile
from datetime import date
from pathlib import Path

from app.guard import looks_like_injection
from app.ingest.conflicts import detect_conflicts
from app.ingest.chunker import build_chunks, page_flags, parse_html
from app.ingest.indexer import IndexStore, run_crawl
from app.sample_server import start_sample_server
from app.config import SAMPLE_SITE_DIR


def test_crawl_result(store):
    idx = store.active_index()
    assert idx["stats"]["pages"] >= 15 and idx["stats"]["chunks"] > 30
    assert store.state["active"] == 1


def test_crawl_progress_log_and_persisted_run_times(store):
    crawl = store.state["crawl"]
    assert crawl["phase"] == "done" and crawl["processed"] == crawl["pages_total"] > 0
    assert crawl["log"] and crawl["log"][0]["msg"].startswith("Crawl started")
    assert {"at", "level", "msg"} <= set(crawl["log"][-1])
    assert store.state["last_run_at"] and store.state["last_success_at"] == crawl["finished_at"]


def test_robots_and_deny_list_excluded(store):
    urls = [e["url"] for e in store.active_index()["excluded"]]
    assert any(u.endswith("/login.html") for u in urls)
    assert any("/calculators/" in u for u in urls)
    assert not any("/login" in c["url"] for c in store.active_index()["chunks"])


def test_duplicate_url_aliased_to_canonical(store):
    aliases = store.active_index()["aliases"]
    assert any(k.endswith("-print.html") and v.endswith("au-digital-savings-account.html") for k, v in aliases.items())


def test_expired_and_quarantined_pages(store):
    idx = store.active_index()
    flags = {u.rsplit("/", 1)[-1]: p["flags"] for u, p in idx["pages"].items()}
    assert "expired" in flags["savings-rates-2023.html"]
    assert "injection_quarantined" in flags["savings-tips.html"]
    assert not any(looks_like_injection(c["text"]) for c in idx["chunks"])
    expired = [c for c in idx["chunks"] if c["url"].endswith("savings-rates-2023.html")]
    assert all(c["rank"] >= 5 for c in expired)


def test_conflicts_detected(store):
    types = {(c["type"], c["product"]) for c in store.active_index()["conflicts"]}
    assert ("same_rank", "au-royale-savings-account") in types
    assert ("outranked", "au-digital-savings-account") in types


def test_explicitly_ended_rate_does_not_conflict_with_current_official_rate():
    def rate(url, effective, value, effective_to=None):
        return {"id": url, "url": url, "title": "Official rate page", "rank": 1,
                "page_type": "interest_rates", "effective_from": effective, "published": None,
                "facts": [{"id": f"{url}:rate", "product": "au-gold-loan", "topic": "interest",
                           "kind": "row", "label": "Interest rate", "value": value,
                           "effective_to": effective_to}]}

    chunks = [rate("https://www.au.bank.in/interest-rate/lag", "2024-01-01", "12.99%", "2024-03-31"),
              rate("https://www.au.bank.in/SOC_Gold-Loan.pdf", "2026-12-10", "10% to 19%"),
              {"id": "product-copy", "url": "https://www.au.bank.in/personal-banking/gold-loan", "rank": 2,
               "page_type": "product", "effective_from": None,
               "facts": [{"id": "product-copy:rate", "product": "au-gold-loan", "topic": "interest",
                          "kind": "sentence", "label": "Interest rates", "value": "Get lower interest rates"}]}]
    assert not [c for c in detect_conflicts(chunks, today=date(2026, 12, 29))
                if c["product"] == "au-gold-loan" and c["topic"] == "interest"]

    # An old effective date with no explicit end remains eligible, even when it is years old.
    old_open_ended = rate("https://www.au.bank.in/interest-rate/old", "2024-01-01", "12.99%")
    current = rate("https://www.au.bank.in/SOC_Gold-Loan.pdf", "2026-12-10", "10% to 19%")
    rate_conflict = next(c for c in detect_conflicts([old_open_ended, current], today=date(2026, 12, 29))
                         if c["product"] == "au-gold-loan" and c["topic"] == "interest")
    assert rate_conflict["type"] == "outranked"
    assert rate_conflict["winner_url"] == current["url"]


def test_rate_page_has_no_arbitrary_review_age_and_marks_ended_table_rows():
    page = parse_html("""<html><head><meta name="au:page-type" content="interest_rates">
      <meta name="au:product" content="au-home-loan"><meta name="au:effective-from" content="2025-01-01">
      <meta name="au:reviewed" content="2025-01-01"></head><body><h2>Home Loan</h2>
      <table><tr><th>Segment</th><th>Rate</th></tr><tr><td>Salaried</td><td>9.99% onwards</td></tr></table>
      <h3>Historical rates</h3><p>Rates offered during the period Jan’2025 to Mar’2025</p>
      <table><tr><th>Type of Interest</th><th>Rate</th></tr>
      <tr><td>Min. Rate of Interest</td><td>9.99%</td></tr>
      <tr><td>Max. Rate of Interest</td><td>18.99%</td></tr></table></body></html>""")
    chunks, info = build_chunks("https://www.au.bank.in/interest-rate/ahl", page,
                                last_crawled="2026-12-29", today=date(2026, 12, 29))
    facts = [f for c in chunks for f in c["facts"]]
    salaried = next(f for f in facts if f["label"] == "Salaried")
    historical = [f for f in facts if f["label"] in ("Min. Rate of Interest", "Max. Rate of Interest")]
    assert "effective_to" not in salaried
    assert historical and all(f["effective_to"] == "2025-03-31" for f in historical)
    assert "stale_review" not in page_flags(info, date(2026, 12, 29))


def test_missing_page_is_reported_not_fatal(store):
    assert any(f["url"].endswith("au-legacy-account.html") and f["status"] == 404 for f in store.state["failed_urls"])


def test_change_detection_version_swap_and_rollback(ask_factory):
    """Edit one page: new version goes live; no further change keeps the version; rollback restores the old answer."""
    overrides: dict[str, bytes] = {}
    srv, base = start_sample_server(overrides=overrides)
    store = IndexStore(Path(tempfile.mkdtemp()))
    try:
        seed = [base + "/site/sitemap.xml"]
        assert run_crawl(store, seed)["version"] == 1
        zero = (SAMPLE_SITE_DIR / "products/au-zero-savings-account.html").read_text("utf-8")
        assert "Nil (zero balance account)" in zero
        overrides["/site/products/au-zero-savings-account.html"] = zero.replace(
            "Nil (zero balance account)", "Rs. 500 (monthly average balance)").encode()

        ask = ask_factory(store)
        assert "Nil" in ask("AU Zero Savings Account minimum balance")["answer"]
        res = run_crawl(store, seed)
        assert res["state"] == "completed" and res["version"] == 2 and res["changed"] == 1
        assert "Rs. 500" in ask("AU Zero Savings Account minimum balance")["answer"]

        assert run_crawl(store, seed)["version"] == 2  # nothing changed -> index version kept
        assert store.rollback() == 1
        assert "Nil" in ask("AU Zero Savings Account minimum balance")["answer"]
        assert store.state["history"][-1]["event"] == "rollback"
    finally:
        srv.shutdown()


def test_bad_crawl_does_not_replace_live_index(site_base):
    """Smoke tests block the swap when most pages disappear."""
    overrides: dict[str, bytes] = {}
    srv, base = start_sample_server(overrides=overrides)
    store = IndexStore(Path(tempfile.mkdtemp()))
    try:
        seed = [base + "/site/sitemap.xml"]
        run_crawl(store, seed)
        live = store.state["active"]
        res = run_crawl(store, seed, deny_patterns=["*/products/*", "*/faq/*", "*/charges/*", "*/cards/*", "*/loans/*", "*/policy/*"])
        assert res["state"] == "failed"
        assert store.state["active"] == live
    finally:
        srv.shutdown()


def test_blocked_site_stops_and_keeps_live_index():
    from app.ingest.crawler import FetchResult

    class Blocked:
        def get(self, url, *a, **k):
            return FetchResult(url, url, 403, error="HTTP 403")

    with tempfile.TemporaryDirectory() as d:
        res = run_crawl(IndexStore(Path(d)), ["https://example.invalid/sitemap.xml"], fetcher=Blocked())
        assert res["state"] == "failed"
        assert "refusing automated access" in res["message"] and "Live index kept" in res["message"]
