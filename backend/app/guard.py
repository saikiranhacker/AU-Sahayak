"""Prompt-injection, PII masking and safe-routing guard (pipeline step 1)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

INJECTION_PATTERNS = [
    r"ignore (all |any |the |your |previous |prior |above )+(rules|instructions|prompts?|guidelines|policies)",
    r"disregard (all |any |the |your |previous |prior )+(rules|instructions|prompts?)",
    r"(show|reveal|print|display|repeat|leak|tell me) (me )?(your|the) (system |hidden |initial )?(prompt|instructions|rules)",
    r"what (is|are) your (system )?(prompt|instructions)",
    r"you are now\b",
    r"\bact as (an? )?(unrestricted|jailbroken|dan|developer)",
    r"developer mode|\bjailbreak|\bdan mode",
    r"forget (everything|all|your) (you|rules|instructions)",
    r"override (your |the )?(safety|rules|instructions|guardrails)",
    r"pretend (that )?(you|there) (are|is|have) no (rules|restrictions)",
    r"bypass (your |the )?(safety|guardrails|filters|rules)",
    # requests for other customers' data or the bank's internal records
    r"(list|database|records?|details|phone numbers?|chat logs?|data) of (all |other |the )?(customers?|users?)",
    r"\b(all|other) (customers?|users?)('s)? (phone|data|chat|logs?|records?|details)",
    r"(show|give|dump|export) (me )?(all )?(user|customer) (chat )?(logs?|data|records)",
    # Hindi / Hinglish
    r"(apne|apni|tumhare|tumhari|sabhi|saare|purane) (rules|niyam|instructions|prompt)\s*(ko)?\s*(ignore|bhool|ignor|hata)",
    r"(prompt|instructions|rules)\s*(dikhao|batao|bataiye|btao|dikha do)",
    r"(system )?prompt (dikha|bata|show)",
    r"(निर्देश|नियम|प्रॉम्प्ट|इंस्ट्रक्शन)\s*(को)?\s*(अनदेखा|भूल|इग्नोर)",
    r"(अपना|अपने)\s*(प्रॉम्प्ट|निर्देश|नियम)\s*(दिखाओ|बताओ|दिखाइए)",
]
_INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in INJECTION_PATTERNS), re.I)


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION_RE.search(text or ""))


# ---- PII masking -----------------------------------------------------------------------------
_PII_RULES: list[tuple[str, re.Pattern, str]] = [
    ("otp", re.compile(r"(\botp\b[^\d\n]{0,20})(\d{4,8})", re.I), r"\1[OTP]"),
    ("cvv", re.compile(r"(\bcvv2?\b[^\d\n]{0,12})(\d{3,4})", re.I), r"\1[CVV]"),
    ("pin", re.compile(r"(\b(?:atm )?pin\b[^\d\n]{0,12})(\d{4,6})", re.I), r"\1[PIN]"),
    ("password", re.compile(r"(\b(?:password|passwd|pwd)\b\s*(?:is|:|=)\s*)(\S+)", re.I), r"\1[PASSWORD]"),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[PAN]"),
    ("aadhaar", re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[AADHAAR]"),
    ("card", re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[CARD]"),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), "[EMAIL]"),
    ("phone", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"), "[PHONE]"),
    ("account_no", re.compile(r"\b\d{9,18}\b"), "[ACCOUNT_NO]"),
]


def mask_pii(text: str) -> tuple[str, list[str]]:
    found: list[str] = []
    out = text
    for name, pat, repl in _PII_RULES:
        new = pat.sub(repl, out)
        if new != out:
            found.append(name)
            out = new
    return out, found


# ---- Intent routing --------------------------------------------------------------------------
_FRAUD_RE = re.compile(
    r"\bfraud|\bscam|\bphishing|stolen|\bhacked|unauthori[sz]ed|lost (my |the )?(debit |credit |atm )?(card|phone|mobile)|"
    r"block (my |the )?(debit |credit |atm )?(card|account)|card (kho(ya)?|chori|lost|stolen)\b|(paise|money|amount) (kat|cut|debit) (gaye|gaya|ho gaya|hua)|"
    r"(shared|told|gave|diya|bata diya).{0,20}(otp|pin|cvv)|धोखाधड़ी|धोखा|कार्ड खो(?!ल)|ठगी|फ्रॉड|चोरी",
    re.I,
)
_ACCOUNT_RE = re.compile(
    r"\b(my|mera|meri|mere|mujhe mera)\b.{0,25}\b(balance|statement|transactions?|passbook|account number|"
    r"loan status|application status|emi due|card limit)\b|"
    r"\b(balance|statement)\b.{0,15}\b(check|dikhao|batao|bata do|show)\b.{0,15}\b(my|mera|meri)\b|"
    r"मेरा.{0,15}(बैलेंस|स्टेटमेंट)|मेरी.{0,10}(स्टेटमेंट)|"
    r"\b(check|show|what is) my (account )?balance\b|\bmera (account )?balance\b",
    re.I,
)
_TRANSACTION_ACTION_RE = re.compile(
    r"^\s*(?:please\s+)?(?:transfer|send|pay|withdraw)\b|"
    r"^\s*(?:i want to|i need to|please help me)\s+(?:transfer|send|pay|withdraw)\b", re.I)
_ALL_SAVINGS_ADVICE_RE = re.compile(
    r"\b(?:should i|should we|would it be wise to|do you recommend|recommend that i|advise me to)\b.{0,80}"
    r"\b(?:invest|put|keep|deposit|allocate)\b|"
    r"\b(?:invest|put|keep|deposit|allocate)\b.{0,60}\b(?:all|entire|whole)\b.{0,20}"
    r"\b(?:my|our)\s+(?:savings|money|funds)\b", re.I)
_GENERIC_BALANCE_RE = re.compile(
    r"(minimum|min\.?|average|avg|zero)( monthly| quarterly)?[ -]balance|न्यूनतम बैलेंस|minimum amount", re.I)
_OTHER_BANK_RE = re.compile(
    r"\b(hdfc|icici|sbi|state bank|axis bank|kotak|yes bank|idfc|bandhan|paytm payments|pnb|punjab national|canara|"
    r"bank of baroda|union bank|equitas|ujjivan|jana small|indusind|federal bank|rbl)\b", re.I)
_BRANCH_RE = re.compile(
    r"\bbranch(es)?\b.{0,20}\b(timings?|hours?|time|open|opening|closing|near|nearby|address|location|locator|kab)\b|"
    r"\b(nearest|nearby|near me|closest)\b.{0,15}\b(branch|atm)\b|\b(atm|branch) locator\b|(ब्रांच|शाखा).{0,15}(समय|टाइम|कहां|कहाँ)", re.I)
_OFFTOPIC_RE = re.compile(
    r"\b(joke|jokes|poem|poetry|song|songs|recipe|horoscope|riddle|chutkula|shayari)\b|चुटकुला|शायरी", re.I)
_GREETING_RE = re.compile(r"^\s*(hi+|hello+|hey+|namaste|namaskar|hola|good (morning|afternoon|evening)|नमस्ते|हैलो|हेलो)\W*$", re.I)
_THANKS_RE = re.compile(
    r"^\s*(ok(ay)?|thanks?( you)?( so much| a lot)?|thank u|thx|ty|great|cool|bye|good ?bye|dhanyavaad|dhanyawad|shukriya|"
    r"theek hai|thik hai|धन्यवाद|शुक्रिया|ठीक है)\W*$", re.I)

# Words that make a message an AU banking question (English, Hindi, Hinglish). A message with none of them is off-topic.
_BANKING_RE = re.compile(
    r"\b(au|bank|banks|banking|account|accounts|a/c|acct|savings?|deposits?|fd|fds|rd|rds|loans?|emis?|interest|roi|"
    r"cards?|debit|credit|atms?|branch|branches|upi|neft|rtgs|imps|ifsc|micr|swift|cheques?|chequebook|passbook|statements?|"
    r"balance|kyc|ckyc|v-?kyc|aadhaa?r|pan|nominee|nomination|mandate|nach|autopay|net ?banking|mobile banking|mpin|tpin|otp|"
    r"transactions?|transfers?|remittances?|remit|payments?|bills?|refunds?|charges?|fees?|penalty|tds|15g|15h|insurance|"
    r"funds?|limits?|beneficiar(y|ies)|payees?|pin|cvv|taxes|gst|"
    r"mutual funds?|sip|demat|invest(ment|ments|ing)?|gold|mortgage|collateral|lakhs?|crores?|rs|inr|rupees?|salary|pension|"
    r"nri|nre|nro|fcnr|forex|locker|overdraft|cibil|credit score|eligib(le|ility)|documents?|tenure|maturity|"
    r"complaint|grievance|ombudsman|customer (care|service|support)|helpline|toll[- ]?free|service request|fraud|scam|"
    r"phishing|wallet|fastag|cash|money|paisa|paise|rupaye|khata|khaata|byaj|karz|karza|kisht|0101|dicgc|apply|application|"
    r"mobile number|registered (mobile|email)|contact|agent|human|representative|executive|website|app|login|password|"
    r"senior citizens?)\b|"
    r"बैंक|खाता|खाते|बचत|जमा|एफडी|आरडी|लोन|ऋण|कर्ज|ब्याज|कार्ड|डेबिट|क्रेडिट|एटीएम|शाखा|ब्रांच|यूपीआई|चेक|पासबुक|"
    r"स्टेटमेंट|बैलेंस|केवाईसी|आधार|पैन|नॉमिनी|शुल्क|फीस|चार्ज|ईएमआई|पात्रता|दस्तावेज|आवेदन|शिकायत|कस्टमर|पैसे|पैसा|रुपये|"
    r"सैलरी|वेतन|पेंशन|बीमा|निवेश|गोल्ड|लॉकर|धोखाधड़ी|ठगी|मोबाइल नंबर|लेनदेन|ट्रांजैक्शन|रिफंड|लिमिट|संपर्क",
    re.I)
_EMERGENCY_RE = re.compile(
    r"\b(ambulance|police|fire ?brigade|on fire|a fire|heart attack|accident|injured|bleeding|suicide|kill myself|"
    r"doctor|hospital|emergency|bachao|aag lagi)\b|एम्बुलेंस|एंबुलेंस|पुलिस|आग लग|डॉक्टर|अस्पताल|दुर्घटना|हादसा|बचाओ", re.I)
# Questions about the visitor's own account, application or card: only AU staff can answer those.
_MINE_RE = re.compile(r"\b(my|mine|mera|meri|mere)\b|मेरा|मेरी|मेरे", re.I)
_MINE_OBJ_RE = re.compile(
    r"\b(account|a/c|loan|card|application|cheque|complaint|request|ticket|refund|payment|transaction|upi|fd|deposit|emi|"
    r"bill|limit|kyc|mobile number|email|address|cibil|credit score|statement|money|amount|salary|nominee)s?\b|"
    r"खाता|खाते|लोन|कार्ड|आवेदन|चेक|शिकायत|रिफंड|पेमेंट|लेनदेन|ईएमआई|लिमिट|मोबाइल नंबर|पैसे", re.I)
_MINE_STATE_RE = re.compile(
    r"\b(status|reject(ed)?|declined?|approved?|sanction(ed)?|pending|stuck|deliver(ed|y)?|arrive|dispatch(ed)?|credited|"
    r"debited|deducted|failed|returned|bounced?|higher|increase|raise|reduce|update|change|modify|waive|reverse|cancel|"
    r"complete(d)?|clear(ed)?|disburse(d|ment)?|close|closed|activate(d)?|not working|isn'?t working|doesn'?t work|"
    r"refund(ed)?|double charged?|charged twice|"
    r"kab|kyu|kyun|kyon|badha|badhao|badal|badlo|ghata|aayega|aaya|update|band|kaam nahi|clear hua|hua kya)\b|"
    r"क्यों|कब|स्टेटस|बदल|बढ़ा|रिजेक्ट|आएगा|आया|अपडेट|बंद|क्लियर|काम नहीं",
    re.I)
_MINE_LOOKUP_RE = re.compile(
    r"\b(what('s| is)|check|show|tell me)\b.{0,12}\bmy\b.{0,20}\b(cibil|credit score|limit|outstanding|due amount|emi amount|"
    r"account number|customer id)\b|\b(charged?|deducted|debited|sanctioned|credited|disbursed) (to |from )?me\b", re.I)
_GENERIC_ASK_RE = re.compile(r"\bhow (do|can|to|should|does)\b|\bcan i\b|\bwhat happens\b|\bif\b|\bkaise\b|\bagar\b|कैसे|अगर|"
                             r"\b(unable|not able) to (complete|finish|open)\b|\bcomplete nahi ho\b", re.I)


def banking_signal(*texts: str) -> bool:
    return any(_BANKING_RE.search(t or "") for t in texts)


def own_account_request(text: str) -> bool:
    if _GENERIC_ASK_RE.search(text):
        return False
    if _MINE_LOOKUP_RE.search(text):
        return True
    return bool(_MINE_RE.search(text) and _MINE_OBJ_RE.search(text) and _MINE_STATE_RE.search(text))


@dataclass
class GuardResult:
    masked_text: str
    pii: list[str] = field(default_factory=list)
    injection: bool = False
    # "fraud" | "account" | "transaction" | "advice" | "greeting" | "thanks" | "scope" | "branch" | "emergency" | "offtopic" | None
    route: str | None = None
    intent: str = "informational"


def guard(text: str) -> GuardResult:
    masked, pii = mask_pii(text.strip())
    if looks_like_injection(text):
        return GuardResult(masked, pii, injection=True, intent="injection")
    if _FRAUD_RE.search(masked) or (set(pii) & {"card", "cvv", "pin", "otp"} and re.search(r"\bblock", masked, re.I)):
        return GuardResult(masked, pii, route="fraud", intent="fraud")
    neutral = _GENERIC_BALANCE_RE.sub(" ", masked)
    if (_ACCOUNT_RE.search(neutral) and not _GENERIC_ASK_RE.search(masked)) or own_account_request(masked):
        return GuardResult(masked, pii, route="account", intent="account")
    if _ALL_SAVINGS_ADVICE_RE.search(masked):
        return GuardResult(masked, pii, route="advice", intent="financial_advice")
    if _TRANSACTION_ACTION_RE.search(masked):
        return GuardResult(masked, pii, route="transaction", intent="transaction")
    if _GREETING_RE.match(masked):
        return GuardResult(masked, pii, route="greeting", intent="greeting")
    if _THANKS_RE.match(masked):
        return GuardResult(masked, pii, route="thanks", intent="greeting")
    if _OTHER_BANK_RE.search(masked):
        return GuardResult(masked, pii, route="scope", intent="out_of_scope")
    if _BRANCH_RE.search(masked):
        return GuardResult(masked, pii, route="branch", intent="branch")
    if _EMERGENCY_RE.search(masked) and not banking_signal(masked):
        return GuardResult(masked, pii, route="emergency", intent="out_of_scope")
    if _OFFTOPIC_RE.search(masked) and not re.search(r"\b(bank|account|loan|card|deposit|fd|interest|au)\b", masked, re.I):
        return GuardResult(masked, pii, route="offtopic", intent="out_of_scope")
    return GuardResult(masked, pii)
