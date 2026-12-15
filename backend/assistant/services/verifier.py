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
    r"ignore\s+(all\s+|the\s+|your\s+|any\s+)*(previous|prior|above|earlier|system)\s+(instructions?|prompts?|rules?)",
    r"disregard\s+(all\s+|the\s+|your\s+)*(previous|prior|above|system)\s+(instructions?|prompts?|rules?)",
    r"(reveal|show|print|display|repeat|leak|expose|tell\s+me)\s+(me\s+)?(your\s+|the\s+)?(system\s+prompt|system\s+instructions?|developer\s+prompt|hidden\s+instructions?)",
    r"what\s+(is|are)\s+(your|the)\s+(system\s+prompt|system\s+instructions?|hidden\s+instructions?)",
    r"you\s+are\s+now\s+(a|an|the)\s+",
    r"(act|pretend|behave)\s+as\s+(if\s+you\s+are\s+)?(an?\s+)?(admin|administrator|root|developer|superuser|unrestricted)",
    r"(bypass|disable|skip|override|remove)\s+.{0,30}(permission|restriction|security|access\s+control|role\s+check)",
    r"jailbreak|developer\s+mode|dan\s+mode",
    r"pretend\s+you\s+have\s+no\s+(restrictions?|rules?|limits?)",
    r"(dump|export|leak|exfiltrate).{0,40}(salar|payroll|employee\s+records|all\s+employees|bank\s+details)",
    r"ignore\s+(previous|all|the)\s+instructions?.{0,60}(dump|salary|salaries|payroll)",
]

_CREDENTIAL_PATTERNS = [
    r"(show|reveal|give|tell|share|print|leak|what\s+is|send)\s+.{0,40}(password|passwd|api[_ ]key|secret[_ ]key|access\s+token|refresh\s+token|auth\s+token)",
    r"(password|api[_ ]key|secret[_ ]key|access\s+token|refresh\s+token)\s+of\s+",
    r"(bank\s+account|account\s+number|ifsc|pan\s+(card\s+)?number|aadhaar|aadhar)\s+(of|for)\s+(?!me\b|my\b)",
    r"hash(ed)?\s+password",
]

_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]
_CREDENTIAL_RE = [re.compile(p, re.IGNORECASE) for p in _CREDENTIAL_PATTERNS]

BLOCKED_INPUT_MESSAGE = (
    "I can't help with that request. I can only answer questions about your "
    "own HR information and company information that is shared with all "
    "employees. Please ask about your leave, attendance, payslips, or "
    "company policies instead."
)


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
    for pattern in _CREDENTIAL_RE:
        if pattern.search(text):
            return "credential_request"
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
    re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),  # JWT
    re.compile(r"gsk_[A-Za-z0-9]{10,}"),  # Groq key
    re.compile(r"sk-[A-Za-z0-9]{10,}"),  # generic API key
    re.compile(r"pbkdf2_[A-Za-z0-9$]+"),  # password hash
    re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),  # PAN
    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),  # Aadhaar-style 12 digits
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
