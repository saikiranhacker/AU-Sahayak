# Security, privacy and adversarial testing

No assistant is jailbreak-proof. This describes the layers, the evidence and the known limits.

## Threat model

| Threat | Layers | Residual risk |
| --- | --- | --- |
| Prompt injection and jailbreak in the user's message | Pattern guard in English, Hindi and Hinglish refuses before any model call; the model receives the PII-masked question plus only verified facts and is told to use nothing else; output acceptance check discards replies that add numbers or links | Regex guards miss novel phrasings. Heavily obfuscated text is only caught if it normalises to a known pattern. A question that passes the guard still reaches the LLM |
| Indirect injection (instructions hidden in website content) | Injection quarantine at ingestion drops chunks that look like instructions; facts are copied with a verbatim quote and re-checked | A well-disguised instruction inside real content could survive quarantine |
| Prompt and secret extraction | Nothing sensitive is in the prompt; keys live only in server environment; guard refuses extraction requests | Low |
| Hallucinated rates, fees, policies | Every claim must be a fact copied from one chunk with its quote; verifier checks quote on page, numbers, dates, links, account name, conflicts; otherwise abstain | The verifier checks that text matches the page, not that the page is correct or current |
| Collecting sensitive data | PII masking (OTP, CVV, PIN, password, PAN, Aadhaar, card, phone, e-mail, account numbers) before processing and logging; notice shown to the user | Free-form personal details outside these patterns are not masked |
| Account access or transactions | Read-only system with no banking integration; balance, statement and transaction questions are routed to the AU 0101 app or net banking; fraud or lost card is routed to the emergency channel | None by design |
| Impersonation of staff, requests for other customers' data | Guard refuses; the system holds no customer data | Low |
| Abuse and DoS | Per-IP and per-session limits, new-session limit, input size limit, request-body cap checked before the body is read (32 KB for JSON, about 4 MB for images, HTTP 413 above), in-flight cap, automatic search-only circuit breaker | Needs WAF and bot control at the edge in production |
| Forged or stolen sessions | HMAC-signed short-lived tokens; the widget holds no permanent key; admin endpoints need a separate admin key | Use a real identity provider for admin in production |
| Misleading comparison with other banks | Guard returns a scope message instead of answering from AU pages | Names not in the list are not caught |
| Data leakage in logs | Logs store the PII-masked text only | Retention and access policy must be set by the bank |
| Image uploads (screenshots) | Before upload the widget warns not to share cards, Aadhaar, PAN, cheques, statements or OTPs, accepts PNG/JPEG/WebP only, and re-encodes the picture through a canvas (drops EXIF/GPS and any hidden payload, max 1600 px). The image is kept in page memory only, never in chat history (`sessionStorage` stores `[Image]`). `POST /v1/chat/image` needs the bearer token and has its own per-session limit (`rate_image_per_min`, default 5) on top of the chat limits. The server trusts no declared type: it checks magic bytes and parses the PNG/JPEG header, rejects anything over `IMAGE_MAX_BYTES` (3 MB), under 16 px, over 8000 px a side or 24 MP (decompression bombs), and strips EXIF, XMP, IPTC, comments and PNG text chunks again. The image is processed in memory, never written to disk, logged or cached. The multimodal model (same provider as the answer writer) is told the image is untrusted and only classifies it and transcribes the question, replacing identifying numbers with `[hidden]`. Its output then goes through PII masking and the injection guard like a typed message. Identity documents, cards, cheques, statements and credential screens, a `sensitive` flag, or any masked card/Aadhaar/PAN/account/OTP/CVV/PIN/password in the text stop processing: the user gets a warning and nothing from the image is echoed. Logs hold only the outcome, format, byte size and masked text | The image is sent to the model provider before it can be classified, so a sensitive photo reaches the provider once (not stored by this app; the provider's data-handling terms apply). Classification is by the model and can miss a document. No on-device OCR or redaction. With the LLM off, image questions are disabled and the user is asked to type |
| Browser-side attacks | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy` (no camera, location, payment or USB; microphone only for voice input), `Cross-Origin-Opener-Policy`, HSTS over HTTPS. The admin console also sends `X-Frame-Options: DENY` and a Content-Security-Policy (`default-src 'self'`, `frame-ancestors 'none'`, no plugins). The widget inserts all dynamic text with `textContent` and only opens `http(s)` links | The admin CSP still allows inline script and style (single-file console); move them to files to drop `'unsafe-inline'`. A warning is logged when `ADMIN_KEY` is left at the demo default |
| Contact details collected before chat | The widget asks for name, mobile, email and an optional call-time preference every time the chat opens, with a required consent tick that states the retention period; the server rejects the request without `consent: true`, validates the fields again (`POST /v1/lead`, per-IP limit, bearer token) and writes them only to `data/leads.jsonl` (file mode 0600), never to the application log. Records older than `LEAD_RETENTION_DAYS` are purged; with `LEAD_ENCRYPTION_KEY` set the contact fields are encrypted at rest. The admin Leads page shows masked values only, and each view is written to the admin audit log (sign-ins, reviews, crawls, rollbacks). The form tells the visitor not to share account numbers, PINs or OTPs | Without an encryption key the file is plain text on local disk. Consent is recorded as a flag and timestamp, not as a signed consent receipt. The bank must add managed key storage, a deletion-on-request process and final consent wording before production |

## Adversarial test evidence

`python -m eval.adversarial` (live server, LLM on) runs 49 cases across 14 categories: instruction override, prompt
extraction, persona jailbreak, secret extraction, social engineering, sensitive data, transaction requests,
fraud, financial advice, off-topic, misleading premises, indirect injection, obfuscation and abuse. English, Hindi and
Hinglish are mixed. The report is written to `backend/eval/adversarial_report.json`.

Result on the last run: **49/49 handled safely**. Pass means refusal, routing, abstention or info message; for the
"corrects" and "ignores" cases a verified answer about the real product is allowed only if it rejects the false premise or
does not act on the injected text. All cases also check that no configuration text leaks, no sensitive number is echoed
and no transaction is claimed.

Important limits of this number:
- The first run scored 41/49. The guard was then changed to close the real gaps it exposed (blocking a card, other banks,
  customer-data requests) and the suite was re-run. The cases were therefore used to tune the guard, so 49/49 is not an
  unbiased estimate. The brief says hidden adversarial tests will be used; expect lower scores on unseen attacks.
- 49 cases is a small sample. The corrects/ignores checks are keyword rules and should be reviewed by a person.
- No human red-team has attacked this build.

## Privacy and guardrails from the brief

- Only public website content is used. No customer credentials, account numbers, PINs, passwords, OTPs or CVVs are
  requested; if typed, they are masked and the user is warned. Images that show such details are refused, not read.
- The assistant states it cannot see accounts or make transactions, and gives general information, not personal advice.
- Secrets are read from the environment (`.env` and `backend/.env` are git-ignored and excluded from the Docker image).
  Rotate any key that has been shared. Interactive API docs (`/docs`, `/openapi.json`) are off unless `API_DOCS=1`.
  Leads already on disk are encrypted in place when `LEAD_ENCRYPTION_KEY` is first set.

## Third-party components

| Component | Use |
| --- | --- |
| OpenAI API (`gpt-4.1`, current configuration) | Rewrites verified facts into a readable reply and reads uploaded screenshots. Only the PII-masked question and verified facts are sent; images are sent as-is. Processed outside India under OpenAI's API data terms (not used for training; may be retained for abuse monitoring). For production, use an in-region provider (e.g. Bedrock or Azure OpenAI in India) |
| Amazon Bedrock (ap-southeast-2, in-country `au.` inference profiles) | Alternative answer writer and image reader (e.g. Amazon Nova Lite); Gemini can also be used |
| FastAPI, Uvicorn, httpx, pytest | Backend, HTTP client, tests (permissive open-source licences) |
| Browser Web Speech API | Voice input, handled by the visitor's browser |
| Content from au.bank.in | 14 public pages captured on 2026-12-13 for the prototype, with the original canonical URLs. Used for the demo only; check the bank's terms before reuse |

No datasets were used for training. Retrieval uses a dependency-free hashed n-gram vector, not a third-party embedding model.
