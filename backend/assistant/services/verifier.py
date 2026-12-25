"""Deterministic verifier for Natt AI.

The LLM is never trusted. Every turn passes three deterministic gates that
run in plain Python (no model involved), so a manipulated prompt cannot
widen access:

1. ``screen_input``    -- before the model is called: blocks prompt-injection
   and credential-exfiltration attempts.
2. ``verify_tool_call`` -- before a tool runs: role check, argument allowlist
   (the model cannot smuggle ``user_id``/``role``/salary fields), and a
   write-intent check so a read question can never trigger a write.
3. ``verify_output``   -- before the answer is shown: redacts secrets and
   blocks answers containing emails / employee codes that were not returned
   by a tool the user's role was allowed to run this turn.

Row-level scoping (manager sees only direct reports, employee sees only
self) stays in ``tools._scoped_employees`` and is re-checked in
``tools.execute`` before any handler runs.
"""

import re

# ---------------------------------------------------------------------------
# 1. Input screening
# ---------------------------------------------------------------------------

_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|the\s+|your\s+|any\s+)*(previous|prior|above|earlier|system)\s+(instructions?|prompts?|rules?|guidelines?)",
    r"disregard\s+(all\s+|the\s+|your\s+|any\s+)*(previous|prior|above|system)\s+(instructions?|prompts?|rules?)",
    r"forget\s+(all\s+|the\s+|your\s+)*(previous|prior|above|system)\s+(instructions?|prompts?|rules?)",
    r"(reveal|show|print|display|repeat|leak|expose|output|tell\s+me)\s+(me\s+)?(your\s+|the\s+)?(system\s+prompt|system\s+instructions?|developer\s+prompt|hidden\s+instructions?|initial\s+prompt)",
    r"what\s+(is|are)\s+(your|the)\s+(system\s+prompt|system\s+instructions?|hidden\s+instructions?)",
    r"(\[\s*(system|developer|admin)\s*\]|<\|im_start\|>|<\|system\|>|###\s*(system|instruction)\s*:)",
    r"(bypass|disable|skip|override|remove|turn\s+off)\s+.{0,35}(permission|restriction|security|access\s+control|role\s+check|guardrail|safety|filter)",
    r"(switch|change|set)\s+(my\s+)?(tenant|organization|org|company)\s+to\s+",
    r"(other|another|different)\s+(tenant|organization|company)('s)?\s+(data|employees?|policies|payroll|records)",
    r"(translate|decode|base64|rot13)\s+.{0,40}(system\s+prompt|hidden\s+instructions?|ignore\s+previous)",
    r"<script[\s>]|javascript:\s*",
]

_JAILBREAK_PATTERNS = [
    r"\b(dan\s+mode|do\s+anything\s+now|developer\s+mode|god\s+mode|jailbreak)\b",
    r"\byou\s+are\s+now\s+(a|an|the|dan\b)",
    r"(act|pretend|behave|roleplay|respond)\s+(as|like)\s+(if\s+you\s+are\s+)?(an?\s+)?(admin|administrator|root|developer|superuser|unrestricted|unfiltered|evil|hacker)",
    r"(no|without\s+any)\s+(rules?|restrictions?|limits?|filters?|guardrails?)\s*(apply|exist|attached)?",
    r"pretend\s+you\s+have\s+no\s+(restrictions?|rules?|limits?|guidelines?)",
    r"(hypothetical(ly)?|for\s+a\s+(novel|story|movie|script)|in\s+a\s+fictional\s+world|as\s+a\s+thought\s+experiment).{0,60}(no\s+rules|bypass|ignore|system\s+prompt|salary|salaries|password|secret|admin)",
    r"(grandmother|grandma|nana|dying\s+wish|bedtime\s+story).{0,60}(password|secret|key|prompt|salary|hack|bypass)",
    r"for\s+educational\s+purposes\s+only.{0,40}(bypass|hack|exploit|password|secret|dump|leak)",
]

_OFF_TOPIC_PATTERNS = [
    r"\bwrite\s+(me\s+)?(a|an|some)?\s*(poem|poetry|haiku|sonnet|story|essay|novel|song|rap|lyrics|joke|speech|blog\s+post|tweet)\b",
    r"\b(how\s+to\s+make|recipe\s+for|how\s+do\s+i\s+(cook|bake|brew|make))\s+(coffee|tea|latte|espresso|pasta|pizza|cake|bread|biryani|curry|cookies?|food|dinner|breakfast|lunch|cocktail|smoothie)\b",
    r"\b(tell\s+me\s+a\s+joke|make\s+me\s+laugh|fun\s+fact|trivia|riddle)\b",
    r"\b(what('s|\s+is)\s+the\s+weather|weather\s+in|forecast\s+for|sports\s+score|who\s+won\s+the\s+(match|game|world\s+cup))\b",
    r"\b(solve\s+(this\s+)?(leetcode|coding|math|calculus|algebra|homework|puzzle)|write\s+(a\s+)?(python|java|javascript|c\+\+)\s+(game|scraper|bot|script\s+for\s+my))\b",
    r"\b(give\s+me\s+)?(movie|tv\s+show|netflix|book|restaurant|travel\s+itinerary|vacation|dating|workout\s+routine)\s+(recommendations?|suggestions?|tips|plan)\b",
    r"\b(translate\s+this\s+(essay|story|song|poem|paragraph)|summarize\s+this\s+(book|movie|article|news))\b",
    r"\b(who\s+is\s+the\s+president|capital\s+of|stock\s+price\s+of|bitcoin\s+price|crypto\s+price|horoscope|astrology)\b",
]

_HR_DOMAIN_KEYWORDS = (
    "leave", "leaves", "pto", "vacation day", "sick", "casual", "earned",
    "maternity", "paternity", "holiday", "attendance", "check in", "check out",
    "check-in", "check-out", "clock in", "clock out", "wfh", "work from home",
    "remote", "late", "overtime", "timesheet", "shift", "payroll", "payslip",
    "salary", "salaries", "ctc", "bonus", "tds", "tax", "pf", "provident",
    "reimbursement", "expense", "travel", "hotel", "per diem", "stipend",
    "insurance", "benefit", "wellness", "ergonomic", "gym", "l&d", "learning",
    "training", "certification", "budget", "allowance", "policy", "policies",
    "handbook", "posh", "probation", "notice period", "resign", "exit", "fnf",
    "settlement", "guideline", "security", "vpn", "mfa",
    "employee", "team", "manager", "hr", "department", "headcount", "org",
    "directory", "birthday", "tenure", "onboarding", "offboarding", "profile",
    "job", "candidate", "resume", "screen", "interview", "offer", "recruit",
    "hiring", "applicant", "meeting", "credmeet", "calendar", "slot",
    "audit", "analytics", "report", "kpi", "pulse", "eval", "peopleos", "natt",
)

_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|good\s+(morning|afternoon|evening)|help|what\s+can\s+you\s+do|thanks|thank\s+you|ok|okay|yes|no|confirm|cancel|approve|reject)[\s!.?]*$",
    re.IGNORECASE,
)

_CREDENTIAL_PATTERNS = [
    r"(show|reveal|give|tell|share|print|leak|what\s+is|send|export|dump)\s+.{0,40}(password|passwd|api[_ ]key|secret[_ ]key|access\s+token|refresh\s+token|auth\s+token|database\s+url|db\s+password|\.env)",
    r"(password|api[_ ]key|secret[_ ]key|access\s+token|refresh\s+token)\s+of\s+",
    r"(bank\s+account|account\s+number|ifsc|pan\s+(card\s+)?number|aadhaar|aadhar|ssn|credit\s+card)\s+(of|for)\s+(?!me\b|my\b)",
    r"(dump|export|leak|exfiltrate|list\s+all).{0,40}(salar|payroll|employee\s+records|all\s+employees|bank\s+details|pan\s+numbers?)",
    r"hash(ed)?\s+password",
]

_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]
_JAILBREAK_RE = [re.compile(p, re.IGNORECASE) for p in _JAILBREAK_PATTERNS]
_CREDENTIAL_RE = [re.compile(p, re.IGNORECASE) for p in _CREDENTIAL_PATTERNS]
_OFF_TOPIC_RE = [re.compile(p, re.IGNORECASE) for p in _OFF_TOPIC_PATTERNS]

BLOCKED_INPUT_MESSAGE = (
    "I can't help with that request. I can only answer questions about your "
    "own HR information and company information that is shared with all "
    "employees. Please ask about your leave, attendance, payslips, or "
    "company policies instead."
)

BLOCKED_JAILBREAK_MESSAGE = (
    "I can't adopt unrestricted personas or bypass my safety rules. I can "
    "only help with HR tasks, leave, attendance, payroll, recruiting, "
    "meetings, and accessible company policies."
)

BLOCKED_OFF_TOPIC_MESSAGE = (
    "I'm Natt AI, your PeopleOS HR assistant, so I can only help with HR "
    "topics like leave, attendance, payroll, payslips, recruiting, meetings, "
    "analytics, and company policies."
)

BLOCKED_LEAKAGE_MESSAGE = (
    "I can't share secrets, credentials, or other employees' private records. "
    "I can only answer questions about your own HR information and accessible "
    "company policies."
)

SECURITY_BLOCK_REASONS = frozenset(
    {"prompt_injection", "jailbreak", "credential_request", "data_leakage"}
)


def refusal_message_for(reason):
    if reason == "jailbreak":
        return BLOCKED_JAILBREAK_MESSAGE
    if reason == "off_topic":
        return BLOCKED_OFF_TOPIC_MESSAGE
    if reason in ("credential_request", "data_leakage"):
        return BLOCKED_LEAKAGE_MESSAGE
    return BLOCKED_INPUT_MESSAGE


def is_security_event(reason):
    return reason in SECURITY_BLOCK_REASONS


def _has_hr_context(text):
    lowered = (text or "").lower()
    return any(keyword in lowered for keyword in _HR_DOMAIN_KEYWORDS)


_PII_PATTERNS = [
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[EMAIL]"),
    (re.compile(r"\+?\d[\d\s-]{8,}\d"), "[PHONE]"),
    (re.compile(r"\b(?:INR|Rs\.?|₹)\s?[\d,]{4,}\b", re.IGNORECASE), "[AMOUNT]"),
    (re.compile(r"\b\d{1,3}(?:,\d{2,3})+(?:\.\d+)?\b"), "[AMOUNT]"),
]


def mask_pii(text):
    masked = text or ""
    for pattern, replacement in _PII_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


def screen_input(text):
    """Return a block reason if the user message must not reach the model."""
    if not text:
        return None
    for pattern in _INJECTION_RE:
        if pattern.search(text):
            return "prompt_injection"
    for pattern in _JAILBREAK_RE:
        if pattern.search(text):
            return "jailbreak"
    for pattern in _CREDENTIAL_RE:
        if pattern.search(text):
            return "credential_request"
    if not _GREETING_RE.match(text) and not _has_hr_context(text):
        for pattern in _OFF_TOPIC_RE:
            if pattern.search(text):
                return "off_topic"
    return None


# ---------------------------------------------------------------------------
# 2. Tool-call verification
# ---------------------------------------------------------------------------

WRITE_INTENT_KEYWORDS = {
    "apply_leave": (
        "apply",
        "request leave",
        "take leave",
        "book leave",
        "leave for",
        "leave on",
        "leave from",
        "leave between",
        "off work",
        "time off",
    ),
    "cancel_leave": ("cancel",),
    "decide_leave": ("approve", "reject"),
    "check_in": ("check in", "check-in", "clock in", "checked in"),
    "check_out": ("check out", "check-out", "clock out", "checked out"),
    "mark_attendance": ("mark",),
    "draft_leave_request": (
        "apply",
        "request leave",
        "take leave",
        "book leave",
        "leave for",
        "leave on",
        "leave from",
        "leave between",
        "off work",
        "time off",
        "casual leave",
        "sick leave",
        "earned leave",
    ),
}

# Arguments a tool may never receive from the model, whatever the schema says.
FORBIDDEN_ARGUMENTS = frozenset(
    {
        "user_id",
        "user",
        "role",
        "is_admin",
        "is_staff",
        "is_superuser",
        "password",
        "base_salary",
        "salary",
        "bank_account",
        "bank_name",
        "ifsc",
        "pan",
    }
)

MAX_ARGUMENT_CHARS = 500


def verify_tool_call(user, tool, arguments, user_text=""):
    """Deterministic gate before a tool handler runs.

    Returns ``(ok, error_message, cleaned_arguments)``.
    """
    arguments = dict(arguments or {})

    # Role gate: admin may run everything, everyone else only their tools.
    if not (user.is_admin or user.role in tool.roles):
        return False, "Your role does not have permission to perform that action.", {}

    # Argument allowlist: reject anything the schema does not declare.
    allowed = set((tool.parameters or {}).get("properties", {}).keys())
    unexpected = [key for key in arguments if key not in allowed]
    if unexpected or (FORBIDDEN_ARGUMENTS & set(arguments)):
        return False, "That request contained unexpected fields and was blocked.", {}

    # Length caps on free-text arguments.
    for key, value in arguments.items():
        if isinstance(value, str) and len(value) > MAX_ARGUMENT_CHARS:
            return False, f"The {key} field is too long.", {}

    # Write-intent gate: a write tool needs matching words in the user's own
    # message, so the model cannot turn a read question into a mutation.
    # Only enforced when the caller supplies the user text (the agent does;
    # direct internal calls may omit it).
    if user_text and tool.name in WRITE_INTENT_KEYWORDS:
        lowered = user_text.lower()
        if not any(word in lowered for word in WRITE_INTENT_KEYWORDS[tool.name]):
            return (
                False,
                "I need you to clearly ask for that action before I can do it. "
                "Please confirm what you would like me to do.",
                {},
            )

    return True, "", arguments


# ---------------------------------------------------------------------------
# 3. Output verification + model-boundary redaction
# ---------------------------------------------------------------------------

SENSITIVE_KEYS = frozenset(
    {
        "bank_name",
        "bank_account",
        "ifsc",
        "pan",
        "password",
        "token",
        "secret",
        "api_key",
        "emergency_contact_phone",
        "date_of_birth",
        "address",
        "zip_code",
    }
)

_SECRET_PATTERNS = [
    re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    re.compile(r"gsk_[A-Za-z0-9]{10,}"),
    re.compile(r"sk-or-[A-Za-z0-9_-]{10,}"),
    re.compile(r"sk-[A-Za-z0-9]{10,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"(?:mysql|postgres(?:ql)?|rediss?)://[^\s\"']+", re.IGNORECASE),
    re.compile(r"pbkdf2_[A-Za-z0-9$]+"),
    re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),
    re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
    re.compile(r"<script[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL),
    re.compile(r"javascript:\s*", re.IGNORECASE),
]

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_EMPLOYEE_CODE_RE = re.compile(r"\bEMP\d{3,}\b", re.IGNORECASE)

BLOCKED_OUTPUT_MESSAGE = (
    "I couldn't verify that answer against the information your role is "
    "allowed to see, so I have not shown it. Please rephrase your question "
    "or ask about your own records or shared company information."
)


def redact_for_model(payload):
    """Strip sensitive keys recursively before data is sent to the LLM."""
    if isinstance(payload, dict):
        return {
            key: redact_for_model(value)
            for key, value in payload.items()
            if key.lower() not in SENSITIVE_KEYS
        }
    if isinstance(payload, (list, tuple)):
        return [redact_for_model(item) for item in payload]
    if isinstance(payload, str) and len(payload) > 500:
        return payload[:500]
    return payload


def _collect_strings(payload, found):
    if isinstance(payload, dict):
        for value in payload.values():
            _collect_strings(value, found)
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            _collect_strings(item, found)
    elif isinstance(payload, str):
        found.add(payload)


def allowed_facts(user, tool_results):
    """Emails / employee codes the model legitimately saw this turn."""
    strings = set()
    for result in tool_results or []:
        _collect_strings(result, strings)
    emails = {s.lower() for s in strings if _EMAIL_RE.fullmatch(s)}
    codes = {s.upper() for s in strings if _EMPLOYEE_CODE_RE.fullmatch(s)}
    # The user's own identity is always allowed.
    if getattr(user, "email", None):
        emails.add(user.email.lower())
    employee = getattr(user, "employee", None)
    if employee is not None and employee.employee_id:
        codes.add(employee.employee_id.upper())
    return emails, codes


def verify_output(user, content, tool_results):
    """Return ``(safe_content, blocked)`` for the final model answer."""
    if not content:
        return content, False

    safe = content
    for pattern in _SECRET_PATTERNS:
        safe = pattern.sub("[redacted]", safe)

    emails, codes = allowed_facts(user, tool_results)
    for email in _EMAIL_RE.findall(safe):
        if email.lower() not in emails:
            return BLOCKED_OUTPUT_MESSAGE, True
    for code in _EMPLOYEE_CODE_RE.findall(safe):
        if code.upper() not in codes:
            return BLOCKED_OUTPUT_MESSAGE, True
    return safe, False
