import json
import re

from assistant.services.groq_client import get_groq_client, is_configured
from assistant.services.verifier import mask_pii
from policies.services import tokenize

SKILL_LEXICON = [
    "python", "django", "react", "javascript", "typescript", "sql", "postgresql",
    "mysql", "rest", "api", "docker", "kubernetes", "aws", "azure", "gcp",
    "machine learning", "nlp", "llm", "rag", "langchain", "pandas", "numpy",
    "testing", "pytest", "ci/cd", "git", "agile", "figma", "ui", "ux",
    "communication", "leadership", "sales", "marketing", "accounting", "excel",
]

STOPWORDS = {
    "the", "and", "for", "with", "you", "are", "our", "will", "this", "that",
    "have", "has", "from", "your", "they", "them", "then", "than", "into",
    "years", "year", "experience", "work", "working", "team", "role", "job",
}


def _skills_in(text):
    lowered = (text or "").lower()
    found = []
    for skill in SKILL_LEXICON:
        if re.search(r"\b" + re.escape(skill) + r"\b", lowered):
            found.append(skill)
    return found


def _evidence_quotes(resume_text, skills):
    quotes = []
    sentences = re.split(r"(?<=[.!])\s+", resume_text or "")
    lowered_skills = [skill.lower() for skill in skills]
    for sentence in sentences:
        lowered = sentence.lower()
        if any(skill in lowered for skill in lowered_skills):
            quotes.append(sentence.strip()[:240])
        if len(quotes) >= 4:
            break
    return quotes


def _fallback_questions(job_description):
    skills = _skills_in(job_description)[:3]
    focus = ", ".join(skills) if skills else "the core requirements of this role"
    return [
        f"Walk me through your hands-on experience with {focus}.",
        "Describe a challenging problem you solved in a recent role and how you approached it.",
        "How do you prioritize when requirements change mid-project?",
        "Tell me about a time you disagreed with a stakeholder — how did you resolve it?",
        "Where do you see yourself growing in the next 12 months in this role?",
    ]


def deterministic_screen(job_description, resume_text):
    jd_skills = _skills_in(job_description)
    resume_skills = _skills_in(resume_text)
    matched = [skill for skill in jd_skills if skill in resume_skills]
    missing = [skill for skill in jd_skills if skill not in resume_skills]
    if jd_skills:
        score = round(100 * len(matched) / len(jd_skills))
    else:
        jd_tokens = {t for t in tokenize(job_description) if t not in STOPWORDS}
        resume_tokens = set(tokenize(resume_text))
        overlap = len(jd_tokens & resume_tokens)
        score = round(100 * overlap / max(1, len(jd_tokens))) if jd_tokens else 0
    score = max(0, min(100, score))
    if score >= 70:
        recommendation = "STRONG_FIT"
    elif score >= 40:
        recommendation = "MODERATE_FIT"
    else:
        recommendation = "LOW_FIT"
    return {
        "fit_score": score,
        "matched_skills": matched,
        "missing_skills": missing,
        "evidence_quotes": _evidence_quotes(resume_text, matched),
        "interview_questions": _fallback_questions(job_description),
        "recommendation": recommendation,
    }


def llm_screen(job_description, resume_text):
    client = get_groq_client()
    prompt = (
        "You are a recruiting screener. Compare the resume against the job description.\n"
        "Respond with ONLY a JSON object with keys: fit_score (0-100 integer), "
        "matched_skills (list), missing_skills (list), evidence_quotes (exact short "
        "snippets copied from the resume), interview_questions (exactly 5 role-specific "
        "questions), recommendation (STRONG_FIT, MODERATE_FIT or LOW_FIT).\n\n"
        f"JOB DESCRIPTION:\n{job_description[:4000]}\n\nRESUME:\n{resume_text[:6000]}"
    )
    response = client.complete(
        [{"role": "user", "content": prompt}],
        max_tokens = 1800,
        temperature = 0.2,
    )
    content = response.choices[0].message.content or ""
    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        raise ValueError("LLM did not return JSON")
    data = json.loads(match.group(0))
    score = max(0, min(100, int(data.get("fit_score", 0))))
    recommendation = str(data.get("recommendation", "")).upper()
    if recommendation not in ("STRONG_FIT", "MODERATE_FIT", "LOW_FIT"):
        recommendation = "STRONG_FIT" if score >= 70 else "MODERATE_FIT" if score >= 40 else "LOW_FIT"
    questions = [str(q) for q in (data.get("interview_questions") or [])][:5]
    return {
        "fit_score": score,
        "matched_skills": [str(s) for s in (data.get("matched_skills") or [])],
        "missing_skills": [str(s) for s in (data.get("missing_skills") or [])],
        "evidence_quotes": [str(s) for s in (data.get("evidence_quotes") or [])][:5],
        "interview_questions": questions,
        "recommendation": recommendation,
    }


def screen_candidate(job_description, resume_text):
    masked_resume = mask_pii(resume_text or "")
    if is_configured():
        try:
            return llm_screen(job_description, masked_resume)
        except Exception:
            return deterministic_screen(job_description, masked_resume)
    return deterministic_screen(job_description, masked_resume)
