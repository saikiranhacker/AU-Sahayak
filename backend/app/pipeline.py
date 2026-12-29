"""AU Sahayak pipeline: Guard -> Understand -> Retrieve -> Generate -> Verify, with abstention and routing."""
from __future__ import annotations

import copy
import re
import threading
import time
from dataclasses import dataclass
from datetime import date

from . import config, domain, lexicon, llm
from .config import CORPUS, SNAPSHOT_DIR
from .directory import Directory
from .generate import (BUSINESS_RE, COMPARE_TOPICS, Draft, _claim, _question_stems, generate, generate_compare,
                       rate_title_words, soft_in)
from .guard import banking_signal, guard
from .i18n import CHIPS, t
from .ingest.indexer import IndexStore
from .retrieval import Hit, Retriever, confidence
from .runtime import DEFAULT_CONFIG, AnswerCache, CircuitBreaker, Metrics, Session
from .textutil import content_stems, stems
from .understand import Normalizer, SessionContext, understand
from .verify import CHECK_LABELS, VerifyReport, verify, verify_claim

CONFIDENCE_THRESHOLD = 0.45
QM_IGNORE = set(content_stems("au small finance bank 0101 app"))  # every AU help heading says these
QM_SAME = {"chang": "updat", "modify": "updat", "edit": "updat"}  # 'change my address' asks 'update my address'
QUESTION_HEADING_RE = re.compile(r"^\W*(how|what|can|do|does|is|are|where|why|when|which|who|will|should)\b|\?\s*$", re.I)
CATEGORY_LABEL = {"savings": "AU savings accounts", "credit card": "AU credit cards", "loan": "AU loans",
                  "deposit": "AU fixed deposits", "current account": "AU current accounts", "debit card": "AU debit cards"}
CATEGORY_CHIPS = {
    "savings": ["documents", "min_balance", "interest", "eligibility", "compare"],
    "credit card": ["fees", "eligibility", "documents", "interest"],
    "loan": ["eligibility", "interest", "documents", "fees"],
    "deposit": ["interest", "eligibility", "documents", "fees"],
    "current account": ["min_balance", "eligibility", "documents", "fees"],
    "debit card": ["features", "fees", "apply"],
}
# What people usually ask next after each topic; the chips follow the conversation instead of the category alone.
NEXT_TOPICS = {
    "eligibility": ["documents", "apply", "interest", "fees"],
    "documents": ["apply", "eligibility", "fees"],
    "interest": ["eligibility", "fees", "documents"],
    "fees": ["features", "interest", "eligibility"],
    "min_balance": ["fees", "features", "interest"],
    "apply": ["documents", "eligibility", "fees"],
    "features": ["eligibility", "fees", "apply"],
    "schedule": ["fees", "features", "eligibility"],
}
CALC_CHIP = {"loan": "emi_calc", "deposit": "fd_calc"}
CALC_QUERY = {"emi_calc": "EMI calculator", "fd_calc": "FD calculator"}  # English so the widget opens its calculator
PRODUCT_CHIPS = {
    "documents": {"en": "Documents for {p}", "hi": "{p} के लिए ज़रूरी दस्तावेज़", "hinglish": "{p} ke documents"},
    "min_balance": {"en": "{p} minimum balance", "hi": "{p} न्यूनतम बैलेंस", "hinglish": "{p} minimum balance"},
    "interest": {"en": "{p} interest rate", "hi": "{p} ब्याज दर", "hinglish": "{p} interest rate"},
    "eligibility": {"en": "{p} eligibility", "hi": "{p} पात्रता", "hinglish": "{p} eligibility"},
    "fees": {"en": "{p} fees and charges", "hi": "{p} शुल्क", "hinglish": "{p} fees aur charges"},
    "apply": {"en": "How to apply for {p}", "hi": "{p} के लिए आवेदन कैसे करें", "hinglish": "{p} ke liye apply kaise karein"},
    "features": {"en": "{p} features and benefits", "hi": "{p} सुविधाएं और लाभ", "hinglish": "{p} features aur benefits"},
}
TOPIC_LABELS = {
    "min_balance": {"en": "Minimum balance", "hi": "न्यूनतम बैलेंस", "hinglish": "Minimum balance"},
    "interest": {"en": "Interest rate", "hi": "ब्याज दर", "hinglish": "Interest rate"},
    "documents": {"en": "Documents", "hi": "दस्तावेज़", "hinglish": "Documents"},
    "eligibility": {"en": "Eligibility", "hi": "पात्रता", "hinglish": "Eligibility"},
}
MISSING = {"en": "Not found on official pages", "hi": "आधिकारिक पेजों पर नहीं मिला",
           "hinglish": "Official pages par nahi mila"}
CLARIFY = [
    {"q": {"en": "Do you want an account with no minimum balance?", "hi": "क्या आप बिना न्यूनतम बैलेंस वाला खाता चाहते हैं?",
           "hinglish": "Kya aapko minimum balance ke bina wala account chahiye?"},
     "options": [{"en": "Yes, zero balance", "hi": "हां, ज़ीरो बैलेंस", "hinglish": "Haan, zero balance"},
                 {"en": "No, I can maintain a balance", "hi": "नहीं, बैलेंस रख सकता हूं", "hinglish": "Nahi, balance rakh sakta hoon"}]},
    {"q": {"en": "Do you want to open it fully online?", "hi": "क्या आप इसे पूरी तरह ऑनलाइन खोलना चाहते हैं?",
           "hinglish": "Kya aap ise poori tarah online kholna chahte hain?"},
     "options": [{"en": "Online only", "hi": "सिर्फ ऑनलाइन", "hinglish": "Sirf online"},
                 {"en": "Branch is fine", "hi": "शाखा ठीक है", "hinglish": "Branch theek hai"}]},
    {"q": {"en": "Which matters more to you?", "hi": "आपके लिए क्या ज्यादा जरूरी है?",
           "hinglish": "Aapke liye kya zyada zaroori hai?"},
     "options": [{"en": "Higher interest", "hi": "ज्यादा ब्याज", "hinglish": "Zyada interest"},
                 {"en": "Lower requirements", "hi": "कम शर्तें", "hinglish": "Kam conditions"}]},
]
JOURNEYS = [
    {"id": "open_savings", "label": {"en": "Open a savings account", "hi": "बचत खाता खोलें", "hinglish": "Savings account kholein"},
     "query": {"en": "What documents are needed to open a savings account?", "hi": "बचत खाता खोलने के लिए कौन से दस्तावेज़ चाहिए?",
               "hinglish": "savings account kholne ke liye kya documents chahiye?"}},
    {"id": "credit_card", "label": {"en": "Apply for a credit card", "hi": "क्रेडिट कार्ड के लिए आवेदन", "hinglish": "Credit card ke liye apply karein"},
     "query": {"en": "Credit card eligibility", "hi": "क्रेडिट कार्ड की पात्रता", "hinglish": "credit card ki eligibility kya hai"}},
    {"id": "loan_eligibility", "label": {"en": "Check loan eligibility", "hi": "लोन की पात्रता देखें", "hinglish": "Loan eligibility dekhein"},
     "query": {"en": "Personal loan eligibility", "hi": "पर्सनल लोन की पात्रता", "hinglish": "personal loan ki eligibility"}},
    {"id": "fees", "label": {"en": "Fees and charges", "hi": "शुल्क और चार्ज", "hinglish": "Fees aur charges"},
     "query": {"en": "Latest schedule of charges", "hi": "नवीनतम शुल्क अनुसूची", "hinglish": "latest schedule of charges"}},
    {"id": "problem", "label": {"en": "Report a banking problem", "hi": "बैंकिंग समस्या बताएं", "hinglish": "Banking problem report karein"},
     "query": {"en": "I am unable to complete my account opening", "hi": "मेरा खाता खुल नहीं पा रहा",
               "hinglish": "mera account opening complete nahi ho raha"}},
]
if CORPUS in ("real", "live"):  # wording that the au.bank.in pages can answer
    for _j in JOURNEYS:
        if _j["id"] == "fees":
            _j["label"] = {"en": "Loan fees and charges", "hi": "लोन शुल्क और चार्ज", "hinglish": "Loan fees aur charges"}
            _j["query"] = {"en": "Personal loan processing fee", "hi": "पर्सनल लोन की प्रोसेसिंग फीस",
                           "hinglish": "personal loan ki processing fee"}
        elif _j["id"] == "problem":
            _j["label"] = {"en": "Raise a complaint", "hi": "शिकायत दर्ज करें", "hinglish": "Complaint register karein"}
            _j["query"] = {"en": "How to raise a complaint", "hi": "शिकायत कैसे दर्ज करें",
                           "hinglish": "complaint kaise register karein"}
    JOURNEYS += [  # the full site is indexed: starters can span deposits, home loans and NRI banking too
        {"id": "fd_rates", "label": {"en": "FD interest rates", "hi": "FD ब्याज दरें", "hinglish": "FD interest rates"},
         "query": {"en": "What is the FD interest rate?", "hi": "एफडी पर ब्याज दर क्या है", "hinglish": "FD ka interest rate kitna hai"}},
        {"id": "home_loan", "label": {"en": "Home loan eligibility", "hi": "होम लोन पात्रता", "hinglish": "Home loan eligibility"},
         "query": {"en": "Home loan eligibility", "hi": "होम लोन की पात्रता", "hinglish": "home loan ki eligibility kya hai"}},
        {"id": "nri", "label": {"en": "NRI banking", "hi": "NRI बैंकिंग", "hinglish": "NRI banking"},
         "query": {"en": "NRI savings account eligibility", "hi": "NRI बचत खाते की पात्रता",
                   "hinglish": "NRI savings account ki eligibility"}},
    ]
OUT_OF_CATALOG = re.compile(
    r"\b(home|housing|car|auto|gold|education|business|vehicle|two[- ]wheeler|mortgage)\s+loans?\b|"
    r"\b(fixed|recurring)\s+deposits?\b|\binsurance\b|\bmutual funds?\b|\bdemat\b|\bforex\b|\bcurrent account\b", re.I)  # Devanagari forms reach this via the lexicon (होम -> home, ...)
HELPLINE = "1800 1200 1200"  # AU's published 24x7 customer care number
CONTACT_RE = re.compile(
    r"\b(customer (care|service|support)|helpline|help line|toll[- ]?free|call cent(er|re)|phone banking)\b|"
    r"\bcontact (number|no|details|au|you|the bank)\b|\bhow (do|can) i (contact|call|reach|talk to)\b|"
    r"कस्टमर केयर|हेल्पलाइन|टोल फ्री", re.I)
RARE_IDF = 7.0  # a question word this rare must appear in the cited sources
# words that name the product asked about ('space travel loan', 'joint FD') must appear in the cited sources too
NAMED_PRODUCT_RE = re.compile(r"((?:[a-z0-9]+[\s-]+){1,2})(loans?|accounts?|cards?|deposits?|fds?)\b")
MODIFIER_STOP = {"the", "and", "for", "your", "bank", "banks", "what", "which", "best", "new", "any", "all", "this",
                 "that", "type", "types", "kind", "open", "get", "have", "with", "about", "rate", "interest", "apply",
                 "existing", "good", "one", "two", "take", "want", "need"}
FILLER_WORDS = {"karein", "kijiye", "dijiye", "milega", "milegi", "milta", "milti", "batayein", "bataye", "kab", "kyu",
                "kyun", "kyon", "hua", "hui", "gaya", "gayi", "jayega", "aayega", "koi", "kuch", "sab", "abhi", "jaldi",
                "kar", "kare", "karu", "karo", "karna", "karne", "karni", "karen", "khole", "kholein", "kholna", "khol",
                "bhare", "bharein", "bharna", "dena", "lena", "chahiye", "sakta", "sakte", "sakti", "raha", "rahi", "rahe",
                "hoga", "hogi", "hota", "hoti", "wala", "wali", "wale", "par", "pe", "liye", "deta", "deti", "dete",
                "keep", "fail",  # "keeps failing": troubleshooting phrasing, not a product term
                "who", "whom", "whose", "which", "much", "many", "give", "get", "need", "tell", "know", "want"}


@dataclass
class EngineState:
    idx: dict
    retriever: Retriever
    normalizer: Normalizer
    conflicts: dict
    failed: set
    version: int


class Pipeline:
    def __init__(self, store: IndexStore, cache: AnswerCache | None = None, metrics: Metrics | None = None,
                 breaker: CircuitBreaker | None = None):
        self.store = store
        self.cache = cache or AnswerCache()
        self.metrics = metrics or Metrics()
        self.breaker = breaker or CircuitBreaker()
        self.st: EngineState | None = None
        self._contact_cache: tuple[int | None, dict | None] = (None, None)
        self._chip_ok: dict[tuple, bool] = {}  # (index version, product, topic) -> that chip gets a verified answer
        self._inflight: dict[tuple, threading.Event] = {}  # cache key -> answer being computed (single-flight)
        self._inflight_lock = threading.Lock()
        self.directory = Directory.load(SNAPSHOT_DIR / "site_directory.json") if CORPUS in ("real", "live") else None
        self.reload()
        store.add_listener(self.reload)

    # ---- index lifecycle -------------------------------------------------------------------
    def reload(self) -> None:
        idx = self.store.active_index()
        if not idx:
            self.st = None
            return
        retr = Retriever(idx["chunks"])
        self.st = EngineState(
            idx=idx, retriever=retr, normalizer=Normalizer(retr.vocab),
            conflicts={c["id"]: c for c in idx.get("conflicts", []) if c.get("type") in ("same_rank", "outranked")},
            failed={f["url"] for f in self.store.state.get("failed_urls", [])}, version=idx["version"])
        self.cache.clear()
        self._chip_ok = {}
        threading.Thread(target=self._warm_chips, args=(self.st,), daemon=True, name="chip-warmup").start()

    def config(self) -> dict:
        return {**DEFAULT_CONFIG, **self.store.state.get("config", {})}

    @staticmethod
    def today() -> date:
        return date.today()

    # ---- public entry -----------------------------------------------------------------------
    def answer(self, sess: Session, text: str, lang_pref: str | None = None) -> dict:
        t0 = time.perf_counter()
        self.breaker.enter()
        try:
            resp = self._answer(sess, text, lang_pref)
        except Exception as e:  # never leak internals to the widget
            resp = self._base(sess, "en")
            resp.update(status="error", answer="Something went wrong on our side. Please try again.",
                        trace={"error": type(e).__name__})
        finally:
            self.breaker.leave()
        resp["latency_ms"] = int((time.perf_counter() - t0) * 1000)
        resp["session_id"] = sess.id
        resp["category"] = resp.get("category") or self._category(resp)
        if resp["category"] in ("invalid", "handoff"):  # proof cards only back real answers
            resp["citations"] = []
        self.metrics.record(resp["status"], resp["language"], resp["latency_ms"], resp.get("cached", False),
                            tokens=resp.get("_tokens", 0), category=resp["category"])
        resp.pop("_tokens", None)
        sess.turns += 1
        return resp

    # ---- helpers ------------------------------------------------------------------------------
    @staticmethod
    def _base(sess: Session, lang: str) -> dict:
        return {"session_id": sess.id, "language": lang, "status": "verified", "answer": "", "blocks": [], "table": None,
                "citations": [], "gaps": [], "conflicts": [], "caveats": [], "routing": None, "clarify": None,
                "closest_page": None, "suggestions": [], "pii_masked": [], "cached": False, "trace": {},
                "index_version": None}

    def _chips(self, lang: str, category: str | None, topic: str | None, product: str | None = None) -> list[dict]:
        """Follow-ups that depend on what was just asked: the natural next step for the topic, limited to the
        product's category and (when the product is known) to topics the index actually has content for."""
        cat = category if category in CATEGORY_CHIPS else "savings"
        allowed = set(CATEGORY_CHIPS[cat]) | {"apply", "features"}
        order = list(dict.fromkeys(NEXT_TOPICS.get(topic, []) + CATEGORY_CHIPS[cat]))
        keys = [k for k in order if k in allowed and k != topic]
        if product and self.st:  # never offer a follow-up that would end in "I could not find this"
            keys = [k for k in keys if k == "compare" or self._chip_answerable(product, k)]
        calc = CALC_CHIP.get(cat) if topic in ("interest", "eligibility", "fees") else None
        keys = keys[:2] + [calc] if calc else keys[:3]
        short = full = None
        if product:
            full = domain.product_name(product)
            short = full[3:] if full.startswith("AU ") else full
        out = []
        for k in keys:
            if k in CALC_QUERY:
                out.append({"label": CHIPS[k].get(lang) or CHIPS[k]["en"], "query": CALC_QUERY[k]})
            elif product and k in PRODUCT_CHIPS:
                tpl = PRODUCT_CHIPS[k].get(lang) or PRODUCT_CHIPS[k]["en"]
                out.append({"label": tpl.format(p=short), "query": tpl.format(p=full)})
            else:
                label = CHIPS[k].get(lang) or CHIPS[k]["en"]
                out.append({"label": label, "query": label})
        return out

    def _chip_answerable(self, product: str, topic: str) -> bool:
        """Probed result when the warm-up has reached this pair; until then, whether the product has its own
        content for the topic (never blocks a request on a probe)."""
        st = self.st
        ok = self._chip_ok.get((st.version, product, topic))
        if ok is None:
            ok = bool(st.retriever._own.get((product, topic)))
        return ok

    def _probe_chip(self, st: EngineState, product: str, topic: str) -> bool:
        """Dry-run the chip's own question through understand -> retrieve -> generate -> verify, with no LLM call
        and no session."""
        q = PRODUCT_CHIPS[topic]["en"].format(p=domain.product_name(product))
        try:
            u = understand(q, SessionContext(), st.normalizer, "en")
            if u.products != [product] or u.topic != topic or u.compare:
                return False  # the chip would be read as a different question
            resp = self._base(Session("probe"), "en")
            self._facts_flow(st, Session("probe"), u, resp, "en", product, u.rewritten or u.normalized, probe=True)
            return resp["status"] == "verified"
        except Exception:  # a failed probe only hides a chip
            return False

    def _warm_chips(self, st: EngineState) -> None:
        """Background: probe every product/topic chip once per index version."""
        for product, info in domain.PRODUCTS.items():
            allowed = set(CATEGORY_CHIPS.get(info["category"], ())) | {"apply", "features"}
            for topic in PRODUCT_CHIPS:
                if self.st is not st:
                    return  # a newer index replaced this one
                if topic in allowed:
                    self._chip_ok[(st.version, product, topic)] = self._probe_chip(st, product, topic)

    def _add_related(self, resp: dict, query_n: str, lang: str) -> None:
        """Link other real au.bank.in pages that match the question (title and URL words only; never a source of facts)."""
        if not self.directory or resp["status"] not in ("verified", "partial", "abstained"):
            return
        shown = {c["url"] for c in resp.get("citations", [])}
        if resp.get("closest_page"):
            shown.add(resp["closest_page"]["url"])
        related = self.directory.search(query_n, k=4)
        if re.search(r"\bschedule of (?:charges|fees)\b", query_n, re.I) and self.st:
            notice = self._page_by_hint(self.st, "/notice-board")
            if notice and notice["url"] not in shown:
                related = [notice] + [r for r in related if r["url"] != notice["url"]]
        if resp["status"] == "abstained" and related and not (shown & {r["url"] for r in related}):
            # a title-matched official page is a better pointer than an unrelated nearest chunk
            best = related.pop(0)
            lines = resp["answer"].split("\n")
            parts = [lines[0], t("closest_page", lang, title=best["title"]), lines[-1]]
            resp["closest_page"] = best
            resp["answer"] = "\n".join(parts)
            resp["blocks"] = [{"t": "text", "text": p} for p in parts]
        related = [r for r in related if r["url"] not in shown and r["url"] != (resp.get("closest_page") or {}).get("url")]
        understood = resp.get("trace", {}).get("understand", {})
        if resp["status"] == "abstained" and understood.get("topic") == "interest":
            related = []  # the closest official rates page is already shown; do not add unrelated loan-rate pages
        prod = resp.get("_ctx_product")
        seen_titles: set[str] = set()
        keep = []
        for r in related:
            key = re.sub(r"s\b", "", re.sub(r"[^a-z ]", "", r["title"].lower())).strip()
            named = domain.detect_products(r["title"])
            if key in seen_titles or (prod and named and prod not in named):  # near-duplicate or another product's page
                continue
            seen_titles.add(key)
            keep.append(r)
        related = keep[:3]
        if related:
            resp["related_pages"] = related

    def _closest(self, hits) -> dict | None:
        for h in hits:
            if h.chunk["rank"] < 5:
                return {"title": h.chunk["title"], "url": h.chunk["url"]}
        return None

    def _update_ctx(self, sess: Session, u, draft_product: str | None, topic: str | None) -> None:
        c = sess.ctx
        prod = draft_product or (u.products[0] if u.products else None)
        if prod:
            c.last_product = prod
            c.last_category = domain.PRODUCTS[prod]["category"]
        elif u.category:
            c.last_category = u.category
            if not u.followup:
                c.last_product = None
        if topic and topic != "faq":
            c.last_topic = topic
        c.last_lang = u.lang

    # ---- main flow -----------------------------------------------------------------------------
    def _answer(self, sess: Session, text: str, lang_pref: str | None) -> dict:
        st = self.st
        text = (text or "").strip()[:1000]
        resp = self._base(sess, lang_pref or "en")
        if st is None:
            resp.update(status="error", answer="The knowledge index is not ready yet. Please try again shortly.")
            return resp
        resp["index_version"] = st.version
        if not text:
            resp.update(status="info", answer=t("empty", resp["language"]))
            return resp

        # 1. Guard
        g = guard(text)
        resp["pii_masked"] = g.pii
        resp["trace"]["guard"] = {"pii": g.pii, "injection": g.injection, "route": g.route, "intent": g.intent}
        from .understand import detect_language
        lang = lang_pref if lang_pref in ("en", "hi", "hinglish") else detect_language(g.masked_text)
        resp["language"] = lang
        if g.injection:
            resp.update(status="refused", answer=t("refusal", lang))
            return resp
        if g.route == "fraud":
            page = self._page_by_hint(st, "report-fraud", "safe-banking")
            resp.update(status="routed", answer=t("route_fraud", lang), routing={"type": "fraud", "page": page})
            return resp
        if g.route == "account":
            resp.update(status="routed", answer=t("route_account", lang), routing={"type": "account", "page": None})
            return resp
        if g.route == "transaction":
            resp.update(status="routed", answer=t("route_transaction", lang), routing={"type": "transaction", "page": None})
            return resp
        if g.route == "advice":
            resp.update(status="info", answer=t("financial_advice", lang))
            return resp
        if g.route == "scope":
            resp.update(status="info", answer=t("route_scope", lang), category="invalid")
            return resp
        if g.route == "branch":  # timings and addresses differ per branch: the official locator is the source
            page = self._page_by_hint(st, "/branch-locator") or {"title": "Branch Locator", "url": "https://www.au.bank.in/branch-locator"}
            resp.update(status="routed", answer=t("route_branch", lang), routing={"type": "branch", "page": page})
            return resp
        if g.route == "emergency":
            resp = self._offtopic(resp, lang)
            resp["caveats"].append(t("route_emergency", lang))
            return resp
        if g.route == "offtopic":
            return self._offtopic(resp, lang)
        if g.route in ("greeting", "thanks"):
            resp.update(status="info", answer=t(g.route, lang))
            resp["suggestions"] = [{"label": j["label"][lang], "query": j["query"][lang]} for j in JOURNEYS[:3]]
            return resp
        if g.pii:
            resp["caveats"].append(t("pii_notice", lang))

        # 2. Understand
        u = understand(g.masked_text, sess.ctx, st.normalizer, lang_pref)
        lang = u.lang
        resp["language"] = lang
        resp["trace"]["understand"] = {
            "language": lang, "corrected": u.corrected, "normalized": u.normalized, "rewritten": u.rewritten,
            "products": u.products, "category": u.category, "topic": u.topic, "compare": u.compare,
            "definition": u.definition, "suitability": u.suitability, "followup": u.followup,
            "inherited": u.inherited}
        product = u.products[0] if len(u.products) == 1 else None
        query_n = u.rewritten or u.normalized

        # not a banking question at all (weather, cricket, recipes, general knowledge): say so, no sources
        if not self._is_banking(u, g.masked_text):
            resp["trace"]["guard"]["route"] = "offtopic"
            return self._offtopic(resp, lang)
        if u.topic == "support" and re.search(r"\b(?:complete|finish)\s+(?:a|the|this|that)\s+process\b", u.normalized):
            resp.update(status="clarify", answer=t("clarify_process", lang))
            return resp
        # circuit breaker: search-only fallback
        cfg = self.config()
        if cfg["search_only"] or self.breaker.in_flight > cfg["max_in_flight"]:
            hits = st.retriever.hybrid(u.original, query_n, k=3, product=product, topic=u.topic, category=u.category)
            resp.update(status="search_only", answer=t("search_only", lang))
            self._cards(st, resp, [h.chunk for h in hits])
            return resp

        # suitability: ask questions, never pick
        if u.suitability and not u.compare:
            resp.update(status="clarify", answer=t("clarify", lang),
                        clarify={"questions": [{"q": q["q"][lang], "options": [o[lang] for o in q["options"]]}
                                               for q in CLARIFY]})
            label = CHIPS["compare"][lang]
            resp["suggestions"] = [{"label": label, "query": label}]
            self._update_ctx(sess, u, None, None)
            return resp

        # cache
        key = (st.version, lang, query_n, tuple(u.products), u.category, u.topic, u.compare)

        def from_cache() -> dict | None:
            cached = self.cache.get(key)
            if cached is None:
                return None
            out = copy.deepcopy(cached)
            out.update(session_id=sess.id, cached=True, pii_masked=g.pii)
            out["caveats"] = list(out["caveats"]) + ([t("pii_notice", lang)] if g.pii else [])
            self._update_ctx(sess, u, out.pop("_ctx_product", None), u.topic)
            out.pop("_ctx_product", None)
            return out

        if (out := from_cache()) is not None:
            return out
        # single-flight: when many users ask the same new question at once, one computes it and the rest reuse it
        with self._inflight_lock:
            ev = self._inflight.get(key)
            leader = ev is None
            if leader:
                ev = self._inflight[key] = threading.Event()
        if not leader:
            ev.wait(timeout=config.LLM_TIMEOUT_S + 5)
            if (out := from_cache()) is not None:
                return out
        try:
            if u.compare:
                self._compare_flow(st, sess, u, resp, lang)
            else:
                self._facts_flow(st, sess, u, resp, lang, product, query_n)
            resp["_tokens"] = resp.get("_tokens", 0) or int(len(text) / 4 + 700)
            self._add_related(resp, f"{query_n} {u.original}", lang)
            if resp["status"] in ("verified", "partial", "abstained"):
                stash = copy.deepcopy(resp)
                stash["_ctx_product"] = resp.get("_ctx_product")
                self.cache.put(key, stash)
        finally:
            if leader:
                with self._inflight_lock:
                    self._inflight.pop(key, None)
                ev.set()
        resp.pop("_ctx_product", None)
        return resp

    def _page_by_hint(self, st: EngineState, *hints: str) -> dict | None:
        for hint in hints:
            for url, p in st.idx["pages"].items():
                if hint in url:
                    return {"title": p["title"], "url": url}
        return None

    @staticmethod
    def _offtopic(resp: dict, lang: str) -> dict:
        resp.update(status="info", answer=t("route_offtopic", lang), category="invalid")
        resp["suggestions"] = [{"label": j["label"][lang], "query": j["query"][lang]} for j in JOURNEYS[:3]]
        return resp

    @staticmethod
    def _is_banking(u, text: str) -> bool:
        """Banking words in the message (or its spelling-corrected / Hindi-mapped form), a named AU product, or a
        follow-up ("aur iska?") to an earlier banking turn."""
        if banking_signal(text, u.normalized, u.corrected):
            return True
        if u.products and "product" not in u.inherited:
            return True
        if domain.detect_category(u.normalized):
            return True
        if u.topic == "support":
            return True
        low = text.lower().strip()
        marker = low.split()[:1] and low.split()[0] in lexicon.FOLLOWUP_OPENERS or low.startswith(lexicon.FOLLOWUP_PHRASES)
        return bool(u.inherited) and bool(marker)

    @staticmethod
    def _glossary_chunks(retr, u) -> list[dict]:
        terms = set(content_stems(u.normalized))
        out = []
        for chunk in retr.docs:
            if "glossary" not in chunk["title"].lower() or not chunk.get("breadcrumb"):
                continue
            match = re.match(r"\s*\d+[.)]?\s*([A-Z][A-Z0-9-]{1,})\b", chunk["breadcrumb"][-1])
            if match and match.group(1).lower() in terms and any(f["kind"] == "sentence" for f in chunk["facts"]):
                out.append(chunk)
        return out

    @staticmethod
    def _category(resp: dict) -> str:
        st = resp["status"]
        if st in ("verified", "partial"):
            return "answered" if resp.get("citations") else "handoff"
        if st in ("abstained", "routed", "error"):
            return "handoff"
        if st == "refused":
            return "invalid"
        return "chat"  # greeting, thanks, clarify, search-only

    # ---- facts flow ------------------------------------------------------------------------------
    def _facts_flow(self, st, sess, u, resp, lang, product, query_n, probe: bool = False) -> None:
        retr = st.retriever
        if CONTACT_RE.search(f"{u.original} {u.normalized}") and not re.search(r"\b(charges?|fees?)\b", u.normalized):
            if self._contact_answer(st, sess, u, resp, lang):
                return
        if u.topic == "support":  # generic wording ("account not opening") must still reach the support page
            query_n = f"{query_n} {domain.TOPIC_WORDS['support']} unable complete process grievance"
        hits = retr.hybrid(u.original, query_n, k=6, product=product, topic=u.topic, category=u.category)
        glossary_chunks = self._glossary_chunks(retr, u) if u.definition else []
        priority_chunks = list(glossary_chunks)
        if glossary_chunks:
            have = {h.chunk["id"] for h in hits}
            hits = hits + [Hit(c) for c in glossary_chunks if c["id"] not in have]
        category = u.category
        conf = confidence(hits)
        if u.topic == "support" and hits:  # a support answer needs the steps and the channels from the same page
            have = {h.chunk["id"] for h in hits}
            by_url: dict[str, int] = {}
            for c in retr.docs:  # the support page with the most published steps and channels answers
                if c["page_type"] == "support":
                    by_url[c["url"]] = by_url.get(c["url"], 0) + sum(
                        1 for f in c["facts"] if f.get("topic") == "support" and f["kind"] != "sentence")
            top_url = max(by_url, key=by_url.get) if by_url else min(hits, key=lambda h: h.chunk["rank"]).chunk["url"]
            hits = hits + [Hit(c) for c in retr.docs if c["url"] == top_url and c["id"] not in have]
        if u.topic == "schedule":  # the official charges page may be titled "Service Fees and Charges"
            have = {h.chunk["id"] for h in hits}
            schedule_chunks = [c for c in retr.docs if c["page_type"] == "charges_schedule" and any(
                f.get("topic") == "schedule" and (f.get("label", "").lower().startswith("effective")
                    or (re.match(r"download\s+pdf\s+for\b", str(f.get("value") or "").strip(), re.I)
                        and "old" not in str(f.get("value") or "").lower()))
                for f in c["facts"])]
            priority_chunks.extend(schedule_chunks)
            hits = hits + [Hit(c) for c in schedule_chunks if c["id"] not in have]
        if priority_chunks:
            # Exact glossary-term matches and the current official charges schedule are deterministic
            # retrievals. Put them ahead of generic lexical neighbors while retaining their scored Hit
            # objects when they were already in the hybrid results.
            hit_by_id = {h.chunk["id"]: h for h in hits}
            promoted = [hit_by_id.get(c["id"], Hit(c)) for c in priority_chunks]
            promoted_ids = {h.chunk["id"] for h in promoted}
            hits = promoted + [h for h in hits if h.chunk["id"] not in promoted_ids]
        resp["trace"]["retrieval"] = {"confidence": round(conf, 3), "hits": [h.brief() for h in hits[:5]]}
        if u.topic == "interest" and hits:  # a rate table is numbers, so it ranks low lexically: pull in the whole table page
            have = {h.chunk["id"] for h in hits}
            rate_urls = {h.chunk["url"] for h in hits if h.chunk["page_type"] == "interest_rates"}
            if product:  # with thousands of FAQ/blog chunks about "interest", the product's own rate page must still be consulted
                rate_urls |= {c["url"] for c in retr.docs if c["page_type"] == "interest_rates" and c.get("product") == product}
            hits = hits + [Hit(c) for c in retr.docs if c["url"] in rate_urls and c["id"] not in have]
            # a variant's own rate page ('Green FD Interest Rates') is not tagged with the base product
            qst = set(content_stems(f"{query_n} {u.original}"))
            variant = {c["url"] for c in retr.docs if c["page_type"] == "interest_rates" and c.get("product") != product
                       and rate_title_words(c["title"], c["url"]) & qst}
            if variant:
                have = {h.chunk["id"] for h in hits}
                hits = hits + [Hit(c) for c in retr.docs if c["url"] in variant and c["id"] not in have]
                product = category = None

        m = OUT_OF_CATALOG.search(u.original + " " + u.normalized)
        out_of_scope = bool(m) and any(s not in retr.vocab for s in content_stems(m.group(0)))
        if out_of_scope or not hits:
            return self._abstain(resp, lang, hits, "not_found")
        low_conf = conf < CONFIDENCE_THRESHOLD  # only a help-centre page that restates the question may still answer
        published = self._published_question(retr, query_n, product) if u.topic is None else []
        if published:
            resp["trace"]["published_question"] = published[0]["id"]
            have = {h.chunk["id"] for h in hits}
            hits = hits + [Hit(c) for c in published if c["id"] not in have]
        pub_ids = {c["id"] for c in published} | {c["id"] for c in glossary_chunks}

        today = self.today()
        link_ok = lambda url: url in st.idx["pages"] and url not in st.failed
        attempts: list[tuple[Draft, VerifyReport]] = []
        exclude: set[str] = set()
        for attempt in range(2):
            draft = generate(hits, topic=u.topic, product=product, category=category,
                             query_original=u.original, query_normalized=query_n, exclude=exclude, published=published,
                             today=today)
            if low_conf and not (draft.topic == "faq" and draft.claims and all(
                    retr.by_id[c["chunk_id"]]["page_type"] == "support"
                    or (u.definition and retr.by_id[c["chunk_id"]]["page_type"] == "faq")
                    or c["chunk_id"] in pub_ids
                    for c in draft.claims)):
                return self._abstain(resp, lang, hits, "not_found")
            if not draft.claims:
                break
            text_all = self._text(draft, {c["id"] for c in draft.claims}, lang, {}, [])
            rep = verify(draft, retr, st.conflicts, today=today, link_ok=link_ok, answer_text=text_all)
            attempts.append((draft, rep))
            if rep.ok:
                break
            exclude |= rep.failed_chunks(draft)
        resp["trace"]["generate"] = {"attempts": len(attempts)}
        if not attempts:
            return self._abstain(resp, lang, hits, "not_covered" if u.topic == "faq" else "not_found")
        draft, rep = max(attempts, key=lambda a: (a[1].ok, len(a[1].supported_ids())))
        if not rep.supported_ids():
            stale_rate = u.topic == "interest" and any(
                "rate/charge period has ended" in problem
                for result in rep.results.values() for problem in result["problems"])
            if stale_rate:
                return self._abstain(resp, lang, hits, "stale_rate", gaps=rep.gaps)
            return self._abstain(resp, lang, hits, "not_found", gaps=rep.gaps)
        resp["trace"]["verify"] = {cid: {"status": r["status"], "checks": r["checks"], "problems": r["problems"]}
                                   for cid, r in rep.results.items()}
        off = self._unmatched_terms(retr, u, {c["chunk_id"] for c in draft.claims if c["id"] in rep.supported_ids()})
        if off:  # the sources never mention what was asked about ("NFT-backed loans"): not an answer to this question
            resp["trace"]["unmatched_terms"] = off
            return self._abstain(resp, lang, hits, "not_found")
        if probe:  # chip dry-run: the answer would be verified; skip composing it
            resp["status"] = "verified"
            return
        self._finish_facts(st, sess, u, resp, lang, draft, rep, hits, today, link_ok)

    @staticmethod
    def _published_question(retr, text: str, product: str | None = None) -> list[dict]:
        """A section whose own heading is the question asked ('How do I update my address with AU Small Finance Bank?')
        answers it, even on a blog page that keyword ranking pushes down."""
        def key(s: str) -> set[str]:
            return {QM_SAME.get(w, w) for w in _question_stems(s) if w.isalpha() and len(w) > 1} - QM_IGNORE

        idx = getattr(retr, "_qm", None)
        if idx is None:
            idx = [(lab, key(c["title"]), c) for c in retr.docs if QUESTION_HEADING_RE.search(c["breadcrumb"][-1])
                   and len(lab := key(c["breadcrumb"][-1])) >= 2]
            retr._qm = idx
        q = key(text)
        if len(q) < 2:
            return []
        business = bool(BUSINESS_RE.search(text))
        best = None
        for lab, title, c in idx:
            if len(lab) / len(q) < 0.4 or not all(soft_in(w, q) for w in lab):
                continue
            if not any(soft_in(w, q) for w in title):  # 'changed mobile number?' on a Google Pay page is about Google Pay
                continue
            if "/business/" in c["url"] and not business:  # AU 0101 Business App steps do not answer a retail customer
                continue
            if product and c.get("product") not in (None, product):
                continue
            au = "au" in content_stems(c["breadcrumb"][-1])  # 'with AU Small Finance Bank' beats 'with your bank'
            s = len(lab) / len(q) + (0.4 if au else 0) - 0.02 * c["rank"]
            if best is None or s > best[0]:
                best = (s, c)
        return [best[1]] if best else []

    @staticmethod
    def _unmatched_terms(retr, u, chunk_ids: set[str]) -> list[str]:
        terms = {s for s in content_stems(u.normalized)
                 if s.isascii() and s.isalpha() and len(s) > 2 and s not in lexicon.HINGLISH_STOP
                 and s not in lexicon.HINGLISH_MARKERS and s not in FILLER_WORDS}
        # A word missing from a small vocabulary says nothing; from the full site it means AU never mentions it.
        unknown_idf = 99.0 if len(retr.idf) >= 5000 else 0.0

        def idf(s: str) -> float:
            if s in retr.idf:
                return retr.idf[s]
            near = [v for w, v in retr.idf.items() if len(w) >= 5 and len(s) >= 5 and (w.startswith(s) or s.startswith(w))]
            return min(near) if near else unknown_idf

        rare = [s for s in terms if idf(s) >= RARE_IDF and (u.lang == "en" or s in retr.idf)]
        for m in NAMED_PRODUCT_RE.finditer(u.normalized.lower()):
            rare += [s for w in m.group(1).split() if w not in MODIFIER_STOP for s in content_stems(w)
                     if s.isascii() and s.isalpha() and len(s) > 2 and s not in lexicon.HINGLISH_STOP
                     and s not in lexicon.HINGLISH_MARKERS and s not in FILLER_WORDS]
        if not rare:
            return []
        seen: set[str] = set()
        for cid in chunk_ids:
            ch = retr.by_id.get(cid) or {}
            seen.update(stems(f"{ch.get('text', '')} {ch.get('title', '')} {ch.get('breadcrumb') or ''} "
                              f"{domain.product_name(ch.get('product')) or ''} "
                              f"{ch.get('url', '').rsplit('/', 1)[-1].replace('-', ' ')}"))
        return sorted(s for s in rare if not soft_in(s, seen))

    def _contact_claim(self, st) -> dict | None:
        """The published customer-care line, quoted from the best-ranked official page that prints it."""
        if self._contact_cache[0] == st.version:
            return self._contact_cache[1]
        best = None
        for ch in st.retriever.docs:
            if ch["rank"] >= 4 or HELPLINE not in ch["text"]:
                continue
            for s in re.split(r"(?<=[.!?])\s+|\n", ch["text"]):
                s = s.strip(" -")
                if HELPLINE in s and len(s) < 200:
                    key = (ch["rank"], 0 if re.search(r"customer care", s, re.I) else 1, len(s))
                    if best is None or key < best[0]:
                        best = (key, s, ch)
        claim = None
        if best:
            _, s, ch = best
            claim = _claim(1, {"id": f"{ch['id']}:contact", "kind": "sentence", "label": "Customer care", "value": s,
                               "quote": s, "topic": "support", "product": None}, ch)
        self._contact_cache = (st.version, claim)
        return claim

    def _contact_answer(self, st, sess, u, resp, lang) -> bool:
        claim = self._contact_claim(st)
        if not claim:
            return False
        today = self.today()
        link_ok = lambda url: url in st.idx["pages"] and url not in st.failed
        draft = Draft(topic="support", product=None, claims=[dict(claim)])
        rep = verify(draft, st.retriever, st.conflicts, today=today, link_ok=link_ok, answer_text=claim["text"])
        if not rep.supported_ids():
            return False
        resp["trace"]["contact"] = claim["chunk_id"]
        self._finish_facts(st, sess, u, resp, lang, draft, rep, [], today, link_ok)
        return True

    def _finish_facts(self, st, sess, u, resp, lang, draft, rep, hits, today, link_ok) -> None:
        ok_ids = {cid for cid, r in rep.results.items() if r["status"] == "verified"}
        conflict_ids = {cid for cid, r in rep.results.items() if r["status"] == "conflict"}
        extra: list[dict] = []
        results = dict(rep.results)
        conflict_blocks: list[dict] = []
        for key in {f"{c.get('product')}:{c.get('topic')}" for c in draft.claims if c["id"] in conflict_ids}:
            entry = st.conflicts[key]
            conflict_blocks.append(entry)
            for s in entry["sources"]:
                chunk = st.retriever.by_id.get(s["chunk_id"])
                if not chunk:
                    continue
                for f in chunk["facts"]:
                    if f["id"] in s["fact_ids"]:
                        cl = _claim(900 + len(extra), f, chunk)
                        cl["id"] = f"x{len(extra) + 1}"
                        cl["conflict_source"] = s["url"]
                        extra.append(cl)
                        results[cl["id"]] = verify_claim(cl, st.retriever, today=today, link_ok=link_ok)
        used = [c for c in draft.claims if c["id"] in ok_ids] + extra
        cites = self._cite_map(used)
        blocks, answer = self._layout(draft, ok_ids, lang, cites, conflict_blocks, extra)
        if not conflict_blocks and not extra and not any(b["t"] == "grid" for b in blocks):  # conflicts and rate grids keep the literal layout
            facts = [b["text"] for b in blocks if b["t"] in ("h", "li", "n", "text")]
            names = [domain.product_name(p) for p in draft.products]
            written, info = llm.compose(u.original, lang, facts, names)
            resp["trace"]["llm"] = info
            resp["_tokens"] = info.get("tokens", 0)
            if written:
                resp["trace"]["extractive_answer"] = answer
                written[0]["cite"] = sorted(set(cites.values()))
                blocks = written
                answer = "\n".join(b["text"] for b in written)
        gaps = rep.gaps
        if gaps:
            blocks.append({"t": "note", "text": t("gaps_intro", lang, gaps="; ".join(gaps))})
            answer += "\n" + blocks[-1]["text"]
        # caveats
        for cv in draft.caveats:
            resp["caveats"].append(t(f"{cv}_caveat", lang))
        if (not u.products and draft.product and u.category and draft.topic not in ("fees", "schedule", "support", "faq")
                and len(domain.products_in_category(u.category)) > 1 and len(draft.products) == 1):
            resp["caveats"].append(t("ambiguous_product", lang, product=domain.product_name(draft.product)))
        if draft.topic == "support":
            blocks.append({"t": "note", "text": t("support_channel", lang)})
            answer += "\n" + t("support_channel", lang)
        resp.update(status="verified" if not gaps else "partial", answer=answer, blocks=blocks, gaps=gaps)
        resp["conflicts"] = [self._public_conflict(e) for e in conflict_blocks]
        outranked = [self._public_conflict(e) for e in rep.conflicts if e["type"] == "outranked"]
        resp["conflicts"] += [c for c in outranked if c not in resp["conflicts"]]
        resp["citations"] = self._proof_cards(st, used, results, cites, today)
        resp["suggestions"] = self._chips(lang, domain.PRODUCTS[draft.product]["category"] if draft.product else u.category,
                                          u.topic, draft.product)
        resp["_ctx_product"] = draft.product
        self._update_ctx(sess, u, draft.product, u.topic)

    def _public_conflict(self, e: dict) -> dict:
        return {"id": e["id"], "type": e["type"], "status": e.get("status"), "product": e.get("product"),
                "topic": e.get("topic"), "winner_url": e.get("winner_url"),
                "sources": [{k: s[k] for k in ("url", "title", "rank_label", "effective_from", "values")} for s in e["sources"]]}

    def _abstain(self, resp: dict, lang: str, hits, key: str, gaps: list[str] | None = None) -> None:
        closest = self._closest(hits)
        resp["status"] = "abstained"
        parts = [t(key, lang)]
        if closest:
            parts.append(t("closest_page", lang, title=closest["title"]))
            resp["closest_page"] = closest
        parts.append(t("live_agent", lang))
        resp["answer"] = "\n".join(parts)
        resp["blocks"] = [{"t": "text", "text": p} for p in parts]
        resp["gaps"] = gaps or []

    # ---- compare flow ---------------------------------------------------------------------------------
    def _compare_flow(self, st, sess, u, resp, lang) -> None:
        retr = st.retriever
        indexed = {c["product"] for c in retr.docs if c.get("product")}
        products = [p for p in u.products if p in indexed]
        if len(products) < 2:
            cat = u.category or (domain.PRODUCTS[u.products[0]]["category"] if u.products else None)
            if cat is None:
                if banking_signal(u.original, u.normalized):  # 'UPI vs IMPS vs NEFT': a published FAQ may answer it
                    return self._facts_flow(st, sess, u, resp, lang, None, u.rewritten or u.normalized)
                resp.update(status="info", answer=t("no_context", lang))
                return
            products = [p for p in domain.products_in_category(cat) if p in indexed]
        if len(products) < 2:
            return self._abstain(resp, lang, [], "not_found")
        topics = [u.topic] if u.topic in COMPARE_TOPICS else None
        today = self.today()
        link_ok = lambda url: url in st.idx["pages"] and url not in st.failed
        exclude: set[str] = set()
        attempts = []
        for _ in range(2):
            draft = generate_compare(retr, products, topics, exclude, today=today)
            if not draft.claims:
                break
            rep = verify(draft, retr, st.conflicts, today=today, link_ok=link_ok,
                         answer_text=" ".join(domain.product_name(p) for p in products))
            attempts.append((draft, rep))
            if rep.ok:
                break
            exclude |= rep.failed_chunks(draft)
        if not attempts:
            return self._abstain(resp, lang, [], "not_found")
        draft, rep = max(attempts, key=lambda a: (a[1].ok, len(a[1].supported_ids())))
        if not rep.supported_ids():
            return self._abstain(resp, lang, [], "not_found", gaps=rep.gaps)
        resp["trace"]["verify"] = {cid: {"status": r["status"], "problems": r["problems"]} for cid, r in rep.results.items()}
        results = dict(rep.results)
        by_id = {c["id"]: c for c in draft.claims}
        shown = [c for c in draft.claims if rep.results[c["id"]]["status"] in ("verified", "conflict")]
        # conflicting cells: also cite the alternative sources
        alt: dict[str, list[dict]] = {}
        for c in shown:
            if rep.results[c["id"]]["status"] == "conflict":
                entry = st.conflicts[f"{c['product']}:{c['topic']}"]
                lst = []
                for s in entry["sources"]:
                    chunk = retr.by_id[s["chunk_id"]]
                    for f in chunk["facts"]:
                        if f["id"] in s["fact_ids"]:
                            cl = _claim(900 + len(lst), f, chunk)
                            cl["id"] = f"{c['id']}x{len(lst) + 1}"
                            results[cl["id"]] = verify_claim(cl, retr, today=today, link_ok=link_ok)
                            cl["_date"] = s["effective_from"]
                            lst.append(cl)
                alt[c["id"]] = lst
                resp["conflicts"].append(self._public_conflict(entry))
        used = shown[:]
        for lst in alt.values():
            used += lst
        cites = self._cite_map(used)
        rows = []
        for row in draft.table["rows"]:
            cells = []
            for ids in row["cells"]:
                ids = [i for i in (ids or []) if i in by_id and rep.results[i]["status"] in ("verified", "conflict")]
                if not ids:
                    cells.append({"text": MISSING[lang], "cites": [], "status": "missing"})
                    continue
                if rep.results[ids[0]]["status"] == "conflict":
                    alts = alt.get(ids[0], [])
                    txt = " / ".join(f"{a['value']} ({a['_date'] or 'undated'})" for a in alts)
                    cells.append({"text": txt, "cites": sorted({cites[a["chunk_id"]] for a in alts}), "status": "conflict"})
                else:
                    cells.append({"text": ", ".join(by_id[i]["value"] for i in ids),
                                  "cites": sorted({cites[by_id[i]["chunk_id"]] for i in ids}), "status": "ok"})
            label = TOPIC_LABELS.get(row["topic"], {"en": row["topic"]})
            rows.append({"topic": row["topic"], "label": label.get(lang) or label["en"], "cells": cells})
        resp["table"] = {"columns": [c["name"] for c in draft.table["columns"]], "rows": rows}
        resp["conflicts"] = [c for i, c in enumerate(resp["conflicts"]) if c not in resp["conflicts"][:i]]
        lines = [t("compare_intro", lang)]
        for r in rows:
            lines.append(f"{r['label']}: " + " | ".join(f"{n}: {c['text']}" for n, c in zip(resp["table"]["columns"], r["cells"])))
        lines.append(t("compare_no_pick", lang))
        resp["answer"] = "\n".join(lines)
        resp["blocks"] = [{"t": "text", "text": t("compare_intro", lang)}, {"t": "text", "text": t("compare_no_pick", lang)}]
        resp["gaps"] = rep.gaps
        resp["status"] = "verified" if not rep.gaps else "partial"
        if any(c["status"] == "conflict" for r in rows for c in r["cells"]):
            resp["caveats"].append(t("conflict_intro", lang))
        resp["citations"] = self._proof_cards(st, used, results, cites, today)
        resp["suggestions"] = self._chips(lang, domain.PRODUCTS[products[0]]["category"], "compare")
        self._update_ctx(sess, u, None, None)
        sess.ctx.last_category = domain.PRODUCTS[products[0]]["category"]

    # ---- composition -------------------------------------------------------------------------------------
    @staticmethod
    def _cite_map(claims: list[dict]) -> dict[str, int]:
        cites: dict[str, int] = {}
        for c in claims:
            cites.setdefault(c["chunk_id"], len(cites) + 1)
        return cites

    def _header(self, d: Draft, lang: str) -> str:
        if d.topic is None or d.topic == "overview":
            return t("h_generic", lang)
        key = f"h_{d.topic}"
        if d.product and len(d.products) <= 1:
            label = domain.product_name(d.product)
        elif d.products:
            cats = {domain.PRODUCTS[p]["category"] for p in d.products if p in domain.PRODUCTS}
            label = CATEGORY_LABEL.get(next(iter(cats))) if len(cats) == 1 else "AU"
        else:
            titles = {self._title_of(c) for c in d.claims}
            label = titles.pop() if len(titles) == 1 else "AU"  # 'Planet First - AU Green Fixed Deposit'
        from .i18n import T
        return t(key if key in T else "h_generic", lang, product=label)

    def _text(self, d: Draft, ids: set[str], lang: str, cites: dict, conflict_blocks: list) -> str:
        return self._layout(d, ids, lang, cites or {c["chunk_id"]: 0 for c in d.claims}, conflict_blocks, [])[1]

    def _layout(self, d: Draft, ids: set[str], lang: str, cites: dict, conflict_blocks: list, extra: list):
        claims = [c for c in d.claims if c["id"] in ids]
        blocks: list[dict] = []
        lines: list[str] = []
        if d.topic == "faq" and claims:  # the answer, then any rows or steps published under it
            c = claims[0]
            blocks.append({"t": "text", "text": c["value"], "cite": [cites[c["chunk_id"]]]})
            lines.append(c["value"])
            for i, c in enumerate(claims[1:], 1):
                kind = "n" if d.layout == "numbered" else "li"
                blocks.append({"t": kind, "n": i, "text": c["text"], "cite": [cites[c["chunk_id"]]]})
                lines.append(f"{i}. {c['text']}" if kind == "n" else f"- {c['text']}")
            return blocks, "\n".join(lines)
        if d.topic == "schedule" and claims:
            c = claims[0]
            title = self._title_of(c)
            head = t("h_schedule", lang, title=title)
            blocks.append({"t": "text", "text": head})
            blocks.append({"t": "li", "text": c["text"], "cite": [cites[c["chunk_id"]]]})
            return blocks, head + "\n" + c["text"]
        if claims or conflict_blocks:
            head = self._header(d, lang)
            blocks.append({"t": "h", "text": head})
            lines.append(head)
            grid = self._grid(claims, cites) if not conflict_blocks else None
            if grid:  # a rate table with several value columns (general / senior citizen ...) keeps its column names
                blocks.append(grid)
                lines += [f"- {c['text']}" for c in claims]
                return blocks, "\n".join(lines)
            multi = len(d.products) > 1
            for i, c in enumerate(claims, 1):
                txt = c["text"]
                if multi and c.get("product") and not (c["kind"] == "row" and c["label"].lower().startswith("au ")):
                    txt = f"{domain.product_name(c['product'])}: {txt}"
                kind = "n" if d.layout == "numbered" else "li"
                blocks.append({"t": kind, "n": i, "text": txt, "cite": [cites[c["chunk_id"]]]})
                lines.append(f"{i}. {txt}" if kind == "n" else f"- {txt}")
        if conflict_blocks:
            blocks.append({"t": "note", "text": t("conflict_intro", lang)})
            lines.append(t("conflict_intro", lang))
            for e in conflict_blocks:
                for s in e["sources"]:
                    txt = f"{domain.product_name(e.get('product')) or ''} {', '.join(s['values'])} - {s['title']} ({s['effective_from'] or 'undated'})".strip()
                    cite = [cites[s["chunk_id"]]] if s["chunk_id"] in cites else []
                    blocks.append({"t": "li", "text": txt, "cite": cite})
                    lines.append(f"- {txt}")
        return blocks, "\n".join(lines)

    @staticmethod
    def _grid(claims: list[dict], cites: dict) -> dict | None:
        heads = claims[0].get("headers") if claims else None
        if not heads or len(heads) < 3 or len(claims) < 2:
            return None
        rows = []
        for c in claims:
            cells = [x.strip() for x in str(c["value"]).split("|")]
            if c.get("kind") != "row" or c.get("headers") != heads or len(cells) != len(heads) - 1:
                return None
            rows.append({"label": c["label"], "cells": cells, "cite": [cites[c["chunk_id"]]]})
        return {"t": "grid", "columns": heads, "rows": rows}

    def _title_of(self, claim: dict) -> str:
        chunk = self.st.retriever.by_id.get(claim["chunk_id"]) if self.st else None
        return chunk["title"] if chunk else ""

    def _proof_cards(self, st, claims: list[dict], results: dict, cites: dict, today: date) -> list[dict]:
        cards: dict[str, dict] = {}
        for c in claims:
            chunk = st.retriever.by_id.get(c["chunk_id"])
            if not chunk:
                continue
            n = cites[c["chunk_id"]]
            card = cards.setdefault(c["chunk_id"], {
                "n": n, "title": chunk["title"], "url": chunk["url"], "breadcrumb": " > ".join(chunk["breadcrumb"]),
                "page_type": chunk["page_type"], "rank": chunk["rank"], "rank_label": domain.rank_label(chunk["rank"]),
                "quotes": [], "published": chunk.get("published"), "effective_from": chunk.get("effective_from"),
                "last_crawled": chunk.get("last_crawled"), "verified_on": today.isoformat(),
                "flags": chunk.get("flags", []), "checks": {}})
            if c["quote"] not in card["quotes"]:
                card["quotes"].append(c["quote"])
            for k, v in results.get(c["id"], {}).get("checks", {}).items():
                card["checks"][k] = card["checks"].get(k, True) and v
        out = sorted(cards.values(), key=lambda x: x["n"])
        for card in out:
            card["check_labels"] = [{"id": k, "label": CHECK_LABELS.get(k, k), "ok": v} for k, v in card["checks"].items()]
        return out

    def _cards(self, st, resp: dict, chunks: list[dict]) -> None:
        seen = set()
        for ch in chunks:
            if ch["url"] in seen:
                continue
            seen.add(ch["url"])
            resp["citations"].append({"n": len(seen), "title": ch["title"], "url": ch["url"],
                                      "breadcrumb": " > ".join(ch["breadcrumb"]), "rank_label": domain.rank_label(ch["rank"]),
                                      "quotes": [], "published": ch.get("published"),
                                      "effective_from": ch.get("effective_from"), "last_crawled": ch.get("last_crawled"),
                                      "check_labels": []})
        resp["blocks"] = [{"t": "text", "text": resp["answer"]}]
