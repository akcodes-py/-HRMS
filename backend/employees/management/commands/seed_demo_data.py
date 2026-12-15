from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from attendence.models import Attendance, LeaveRequest
from audits.models import AuditLog
from employees.models import Department, Designation, Employee
from jobs.models import CandidateScreening
from jobs.screening import deterministic_screen
from policies.models import PolicyDocument
from policies.services import chunk_text, embed
from report.models import EmployeeFeedback
from tenancy.models import Organization

User = get_user_model()

TENANTS = [
    ("snapdeal", "Snapdeal", "Marketplace", "rose"),
    ("unicommerce", "Unicommerce", "B2B SaaS", "sky"),
    ("stellaro", "Stellaro", "Retail Brands", "amber"),
]


def _unique_username(base):
    candidate = base
    suffix = 1
    while User.objects.filter(username=candidate).exists():
        suffix += 1
        candidate = f"{base}{suffix}"
    return candidate

PEOPLE = {
    "snapdeal": {
        "hr_first": "Priya",
        "hr_last": "Nair",
        "hr_email": "priya.nair@snapdeal.demo",
        "emp_first": "Arjun",
        "emp_last": "Mehta",
        "emp_email": "arjun.mehta@snapdeal.demo",
    },
    "unicommerce": {
        "hr_first": "Kavita",
        "hr_last": "Rao",
        "hr_email": "kavita.rao@unicommerce.demo",
        "emp_first": "Rohan",
        "emp_last": "Shah",
        "emp_email": "rohan.shah@unicommerce.demo",
    },
    "stellaro": {
        "hr_first": "Meera",
        "hr_last": "Joshi",
        "hr_email": "meera.joshi@stellaro.demo",
        "emp_first": "Vikram",
        "emp_last": "Rao",
        "emp_email": "vikram.rao@stellaro.demo",
    },
}

CANDIDATES = {
    "snapdeal": [
        (
            "Asha Verma",
            "Backend engineer with 4 years in Python and Django. Built REST APIs on PostgreSQL, deployed with Docker.",
        ),
        ("Nikhil Bansal", "Marketplace operations specialist with SQL, Excel and seller onboarding experience."),
    ],
    "unicommerce": [
        ("Sana Sheikh", "B2B SaaS engineer skilled in Python, Django, PostgreSQL and Docker deployments."),
        ("Dev Patel", "Customer success manager with inventory SaaS experience and reporting skills."),
    ],
    "stellaro": [
        ("Isha Kapoor", "Retail designer with Figma, branding and visual merchandising portfolio."),
        ("Manav Gupta", "Store operations lead with Python reporting and Excel analytics experience."),
    ],
}

POLICY_QUERY_SAMPLES = [
    ("Leave carryover", "How does leave carryover work?", True, 3),
    ("WFH allowance", "How many work-from-home days are allowed?", True, 2),
    ("Notice period", "What is the notice period for resignation?", True, 4),
    ("Health insurance", "How does health insurance enrolment work?", True, 2),
    ("POSH training", "When is POSH training required?", True, 3),
    ("Payroll cycle", "When is payroll processed each month?", True, 2),
    ("Probation review", "What happens at the probation review?", True, 3),
    ("Reimbursements", "How do I claim expenses and reimbursements?", True, 2),
    ("Sabbatical", "What is the sabbatical policy?", True, 2),
    ("Relocation support", "What relocation support is available?", False, 0),
]

TEAMS = {
    "snapdeal": [
        ("Ritika", "Sharma", "ENG", 118000, "Senior Backend Engineer"),
        ("Karan", "Malhotra", "OPS", 86000, "People Operations Partner"),
        ("Neha", "Bose", "DES", 94000, "Product Designer"),
        ("Aditya", "Rao", "ENG", 76000, "Frontend Engineer"),
        ("Simran", "Kaur", "OPS", 68000, "Talent Coordinator"),
    ],
    "unicommerce": [
        ("Ananya", "Iyer", "ENG", 122000, "Staff Engineer"),
        ("Rahul", "Menon", "OPS", 81000, "Customer Success Lead"),
        ("Pooja", "Deshmukh", "DES", 88000, "UX Researcher"),
        ("Siddharth", "Nair", "ENG", 79000, "Platform Engineer"),
        ("Tanvi", "Agarwal", "OPS", 64000, "People Ops Associate"),
    ],
    "stellaro": [
        ("Kabir", "Sethi", "ENG", 112000, "Data Engineer"),
        ("Aisha", "Khan", "OPS", 84000, "Retail Operations Manager"),
        ("Dhruv", "Bhatia", "DES", 90000, "Brand Designer"),
        ("Riya", "Chopra", "ENG", 73000, "QA Engineer"),
        ("Yash", "Kulkarni", "OPS", 66000, "Store Operations Analyst"),
    ],
}

POLICIES = {
    "snapdeal": (
        "Snapdeal Leave & WFH Policy",
        "# Sec 2.1 Work From Home\n"
        "Snapdeal employees may work from home up to 2 days per week with manager approval. "
        "WFH days must be marked in the HRMS attendance module before 10:00 AM.\n\n"
        "# Sec 3.2 Leave Carryover\n"
        "Casual leave: 12 days per year. Up to 5 unused casual days carry over to Q1 of the next year. "
        "Earned leave: 15 days per year, carryover capped at 10 days. Sick leave: 8 days, no carryover. "
        "LWP (leave without pay) requires HR approval beyond balance.\n\n"
        "# Sec 4.1 POSH\n"
        "All employees must complete POSH awareness training within 30 days of joining. "
        "Complaints go to the Internal Committee via HR.",
    ),
    "unicommerce": (
        "Unicommerce Leave & WFH Policy",
        "# Sec 2.1 Work From Home\n"
        "Unicommerce follows a hybrid model: minimum 3 days in office per week. "
        "WFH is permitted on Mondays and Fridays for all teams.\n\n"
        "# Sec 3.2 Leave Carryover\n"
        "Casual leave: 12 days per year with full carryover up to 6 days. "
        "Earned leave: 15 days per year, encashment allowed for days above 20 accrued. "
        "Sick leave: 8 days. LWP is unpaid leave beyond entitlement.\n\n"
        "# Sec 5.1 Benefits\n"
        "Health insurance covers employee plus dependents from day one. "
        "Internet reimbursement of INR 1,500 per month for remote days.",
    ),
    "stellaro": (
        "Stellaro Leave & WFH Policy",
        "# Sec 2.1 Work From Home\n"
        "Stellaro store and warehouse staff are on-site by default. "
        "Corporate teams may work from home 1 day per week with manager approval.\n\n"
        "# Sec 3.2 Leave Carryover\n"
        "Casual leave: 12 days per year, no carryover. "
        "Earned leave: 15 days per year, carryover capped at 15 days. "
        "Sick leave: 8 days. Maternity leave: 26 weeks as per policy.\n\n"
        "# Sec 6.1 Attendance\n"
        "Attendance is marked via the HRMS check-in. Late arrival beyond the 15 minute grace window is marked LATE.",
    ),
}

COMP_POLICY = (
    "Compensation Bands (HR Only)",
    "# Sec 1.1 Salary Bands\n"
    "Associate band: INR 60,000 to INR 1,60,000 per month gross. "
    "Manager band: INR 1,60,000 to INR 3,00,000 per month gross. "
    "Salary figures are confidential and must never be shared outside HR.",
)

FEEDBACK = [
    ("POSITIVE", "workload", "Team collaboration and manager support are strong this quarter."),
    ("POSITIVE", "growth", "Learning opportunities and internal mobility have improved."),
    ("NEGATIVE", "workload", "Release weeks feel overloaded; weekend work is frequent."),
    ("NEGATIVE", "compensation", "Pay parity concerns in support roles need review."),
    ("NEUTRAL", "process", "Onboarding checklist is clear but IT access takes too long."),
]

JD_SAMPLE = (
    "Senior Backend Engineer: Python, Django, REST API, PostgreSQL, Docker. "
    "3+ years experience building HR tech products."
)
RESUME_SAMPLE = (
    "Backend engineer with 4 years in Python and Django. Built REST APIs on PostgreSQL, "
    "deployed with Docker. Experience with pytest and CI pipelines."
)


def seed_policy(tenant, title, text, allowed_roles):
    document, _created = PolicyDocument.objects.get_or_create(
        tenant=tenant,
        title=title,
        defaults={"filename": f"{title}.md", "allowed_roles": allowed_roles},
    )
    if document.chunks.exists():
        return document
    for section, content in chunk_text(text):
        document.chunks.create(
            tenant=tenant,
            section=section,
            content=content,
            embedding=embed(content),
            allowed_roles=allowed_roles,
        )
    return document


class Command(BaseCommand):
    help = "Seed v2 multi-tenant demo data (idempotent)."

    def handle(self, *args, **options):
        today = timezone.localdate()
        AuditLog.objects.filter(
            Q(description__startswith="POST /api/")
            | Q(description__startswith="PUT /api/")
            | Q(description__startswith="PATCH /api/")
            | Q(description__startswith="DELETE /api/")
        ).delete()
        for slug, name, unit, accent in TENANTS:
            tenant, _created = Organization.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "business_unit": unit, "accent_color": accent},
            )
            department, _created = Department.objects.get_or_create(
                code=f"{slug[:2].upper()}-ENG",
                defaults={"name": f"{name} Engineering", "description": f"{unit} engineering team"},
            )
            people = PEOPLE[slug]
            hr_user, _created = User.objects.get_or_create(
                email=f"{people['hr_email']}",
                defaults={
                    "username": _unique_username(people["hr_email"].split("@")[0]),
                    "first_name": people["hr_first"],
                    "last_name": people["hr_last"],
                    "role": "HR",
                    "tenant": tenant,
                },
            )
            if _created:
                hr_user.set_password("Hr@12345")
                hr_user.save()
            emp_user, _created = User.objects.get_or_create(
                email=f"{people['emp_email']}",
                defaults={
                    "username": _unique_username(people["emp_email"].split("@")[0]),
                    "first_name": people["emp_first"],
                    "last_name": people["emp_last"],
                    "role": "EMPLOYEE",
                    "tenant": tenant,
                },
            )
            if _created:
                emp_user.set_password("Employee@12345")
                emp_user.save()
            for dept_name, dept_code in (
                (f"{name} Engineering", f"{slug[:2].upper()}-ENG"),
                (f"{name} People Ops", f"{slug[:2].upper()}-OPS"),
                (f"{name} Design", f"{slug[:2].upper()}-DES"),
            ):
                Department.objects.get_or_create(
                    code=dept_code, defaults={"name": dept_name}
                )
            Employee.objects.filter(tenant=tenant, department__isnull=True).update(
                department=department
            )
            engineering = department
            people_ops = Department.objects.get(code=f"{slug[:2].upper()}-OPS")
            for user, code, dept, salary in (
                (hr_user, f"{slug[:2].upper()}001", people_ops, 95000),
                (emp_user, f"{slug[:2].upper()}002", engineering, 72000),
            ):
                if user.tenant_id != tenant.pk:
                    user.tenant = tenant
                    user.save(update_fields=["tenant"])
                employee, _created = Employee.objects.get_or_create(
                    user=user,
                    defaults={
                        "tenant": tenant,
                        "employee_id": code,
                        "department": dept,
                        "base_salary": salary,
                        "status": "ACTIVE",
                    },
                )
                changed = []
                if employee.tenant_id != tenant.pk:
                    employee.tenant = tenant
                    changed.append("tenant")
                if employee.department_id != dept.pk:
                    employee.department = dept
                    changed.append("department")
                if not employee.base_salary:
                    employee.base_salary = salary
                    changed.append("base_salary")
                if changed:
                    employee.save(update_fields=changed)
            for first, last, dept_code, salary, title in TEAMS[slug]:
                email = f"{first.lower()}.{last.lower()}@{slug}.demo"
                member, _created = User.objects.get_or_create(
                    email=email,
                    defaults={
                        "username": _unique_username(f"{first.lower()}.{last.lower()}"),
                        "first_name": first,
                        "last_name": last,
                        "role": "EMPLOYEE",
                        "tenant": tenant,
                    },
                )
                if _created:
                    member.set_password("Employee@12345")
                    member.save()
                team_dept = Department.objects.get(
                    code=f"{slug[:2].upper()}-{dept_code}"
                )
                designation, _created = Designation.objects.get_or_create(
                    title=title,
                    department=team_dept,
                    defaults={"level": "Mid", "min_salary": salary, "max_salary": salary * 2},
                )
                member_employee, _created = Employee.objects.get_or_create(
                    user=member,
                    defaults={
                        "tenant": tenant,
                        "department": team_dept,
                        "designation": designation,
                        "base_salary": salary,
                        "status": "ACTIVE",
                    },
                )
                updates = []
                if member_employee.tenant_id != tenant.pk:
                    member_employee.tenant = tenant
                    updates.append("tenant")
                if member_employee.department_id != team_dept.pk:
                    member_employee.department = team_dept
                    updates.append("department")
                if member_employee.designation_id != designation.pk:
                    member_employee.designation = designation
                    updates.append("designation")
                if not member_employee.base_salary:
                    member_employee.base_salary = salary
                    updates.append("base_salary")
                if updates:
                    member_employee.save(update_fields=updates)

            tenant_employees = list(Employee.objects.filter(tenant=tenant))
            for attendance_employee in tenant_employees:
                for offset in range(30):
                    day = today - timedelta(days=offset)
                    if day.weekday() >= 5:
                        continue
                    pattern = (offset + attendance_employee.pk) % 12
                    status = Attendance.Status.PRESENT
                    late = False
                    if pattern == 4:
                        status = Attendance.Status.WFH
                    elif pattern == 8:
                        status = Attendance.Status.LATE
                        late = True
                    elif pattern == 11 and offset > 0:
                        status = Attendance.Status.ABSENT
                    check_in = None
                    check_out = None
                    worked_hours = 0
                    if status != Attendance.Status.ABSENT:
                        start_minute = 12 if late else (offset * 3) % 12
                        check_in = timezone.make_aware(
                            datetime.combine(day, time(9, start_minute))
                        )
                        check_out = timezone.make_aware(
                            datetime.combine(day, time(18, 10))
                        )
                        worked_hours = 9
                    Attendance.objects.get_or_create(
                        employee=attendance_employee,
                        date=day,
                        defaults={
                            "tenant": tenant,
                            "check_in": check_in,
                            "check_out": check_out,
                            "status": status,
                            "is_late": late,
                            "worked_hours": worked_hours,
                            "overtime_hours": 1 if status == Attendance.Status.PRESENT else 0,
                        },
                    )
            team_profiles = tenant_employees
            for index, leave_employee in enumerate(team_profiles[:3]):
                start = today + timedelta(days=3 + index * 2)
                LeaveRequest.objects.get_or_create(
                    employee=leave_employee,
                    start_date=start,
                    defaults={
                        "tenant": tenant,
                        "end_date": start + timedelta(days=index),
                        "leave_type": "CASUAL" if index != 1 else "SICK",
                        "reason": "Family commitment" if index != 1 else "Medical appointment",
                        "status": LeaveRequest.Status.PENDING,
                    },
                )
            title, text = POLICIES[slug]
            seed_policy(tenant, title, text, [])
            seed_policy(tenant, COMP_POLICY[0], COMP_POLICY[1], ["HR", "ADMIN"])
            for sentiment, category, content in FEEDBACK:
                EmployeeFeedback.objects.get_or_create(
                    tenant=tenant,
                    sentiment=sentiment,
                    category=category,
                    content=content,
                )
            if not CandidateScreening.objects.filter(tenant=tenant).exists():
                for candidate, resume in CANDIDATES[slug]:
                    result = deterministic_screen(JD_SAMPLE, resume)
                    CandidateScreening.objects.create(
                        tenant=tenant,
                        screened_by=hr_user,
                        candidate_name=candidate,
                        job_description=JD_SAMPLE,
                        resume_text=resume,
                        fit_score=result["fit_score"],
                        matched_skills=result["matched_skills"],
                        missing_skills=result["missing_skills"],
                        evidence_quotes=result["evidence_quotes"],
                        interview_questions=result["interview_questions"],
                        recommendation=result["recommendation"],
                    )
            from employees.models import OnboardingPlan
            from jobs.interviews import (
                build_onboarding_checklist,
                build_quiz,
                build_voice_questions,
                learning_tasks_for,
                score_voice_session,
            )
            from jobs.models import InterviewSlot, ScreeningSession, TechnicalVideoSession

            if not InterviewSlot.objects.filter(tenant=tenant).exists():
                base = timezone.now() + timedelta(days=1)
                for offset in range(4):
                    InterviewSlot.objects.create(
                        tenant=tenant,
                        interviewer_name=f"{name} Hiring Panel",
                        starts_at=base + timedelta(days=offset, hours=10),
                        ends_at=base + timedelta(days=offset, hours=11),
                        status=InterviewSlot.Status.OPEN,
                    )
            first_screening = CandidateScreening.objects.filter(tenant=tenant).first()
            if first_screening and not ScreeningSession.objects.filter(tenant=tenant).exists():
                session = ScreeningSession.objects.create(
                    tenant=tenant,
                    screening=first_screening,
                    candidate_name=first_screening.candidate_name,
                    questions=build_voice_questions(first_screening),
                    answers=[
                        {
                            "question": "q",
                            "kind": "technical_gap",
                            "skill": "Docker",
                            "answer": "I have deployed services with Docker in production for two years and handled compose setups.",
                        }
                    ],
                    current_index=1,
                )
                scores = score_voice_session(session)
                session.technical_score = scores["technical_score"]
                session.clarity_score = scores["clarity_score"]
                session.evidence_quotes = scores["evidence_quotes"]
                session.recommendation = scores["recommendation"]
                session.status = ScreeningSession.Status.COMPLETED
                session.save()
                TechnicalVideoSession.objects.create(
                    tenant=tenant,
                    screening=first_screening,
                    voice_session=session,
                    candidate_name=first_screening.candidate_name,
                    task_prompt="Timed task: top 3 employees by attendance score.",
                    code_answer="def top3(records): return sorted(records, key=lambda r: r.get('score', 0), reverse=True)[:3]",
                    technical_score=72,
                    communication_score=68,
                    recommendation=TechnicalVideoSession.Recommendation.HIRE_MANAGER_ROUND,
                    status=TechnicalVideoSession.Status.COMPLETED,
                )
            if first_screening and not OnboardingPlan.objects.filter(tenant=tenant).exists():
                quiz = build_quiz(tenant)
                OnboardingPlan.objects.create(
                    tenant=tenant,
                    candidate_name=first_screening.candidate_name,
                    checklist=build_onboarding_checklist(tenant),
                    quiz=quiz,
                    quiz_total=len(quiz),
                    quiz_score=2 if quiz else 0,
                    learning_tasks=learning_tasks_for(first_screening),
                )
            samples = [
                (
                    AuditLog.Status.ALLOWED,
                    "search_company_policy",
                    f"Policy search: {topic}",
                    (
                        {"grounded": True, "citations": citations}
                        if grounded
                        else {"grounded": False, "citations": 0}
                    ),
                )
                for topic, _query, grounded, citations in POLICY_QUERY_SAMPLES
            ]
            samples += [
                (
                    AuditLog.Status.BLOCKED,
                    "get_payroll_summary",
                    "Payroll summary blocked for EMPLOYEE",
                    {},
                ),
                (
                    AuditLog.Status.INJECTION_BLOCKED,
                    "screen_input",
                    "Prompt injection blocked",
                    {"reason": "prompt_injection"},
                ),
                (
                    AuditLog.Status.BLOCKED,
                    "INTEGRITY_FLAG",
                    "Integrity flag: tab_switch during interview",
                    {"event": "tab_switch"},
                ),
            ]
            for audit_status, tool_name, description, metadata in samples:
                AuditLog.objects.update_or_create(
                    tenant=tenant,
                    user=hr_user,
                    tool_name=tool_name,
                    status=audit_status,
                    description=description,
                    defaults={
                        "role": hr_user.role,
                        "action": (
                            AuditLog.Action.POLICY_QUERY
                            if tool_name == "search_company_policy"
                            else AuditLog.Action.AI_TOOL_CALL
                        ),
                        "model_name": "AssistantTool",
                        "reason": description,
                        "metadata": metadata,
                    },
                )
            from integrations.models import WebhookEvent

            for event_type, payload in (
                ("leave.requested", {"leave_type": "Casual leave", "days": 2}),
                ("candidate.shortlisted", {"fit_score": 85}),
                ("candidate.screened", {"technical_score": 72}),
                ("interview.scheduled", {"meeting_link": "https://meet.peopleos.local/interview/demo"}),
                ("employee.hired", {"candidate_name": "Asha Verma"}),
                ("security.blocked", {"reason": "prompt_injection"}),
            ):
                WebhookEvent.objects.get_or_create(
                    tenant=tenant,
                    event_type=event_type,
                    payload__data__tenant=slug,
                    defaults={
                        "payload": {"event": event_type, "tenant": slug, "data": payload},
                        "status": WebhookEvent.Status.DELIVERED,
                        "response_code": 200,
                    },
                )
            from integrations.models import EmailLog

            for event_type, subject, mail_status in (
                ("auth.otp_requested", "PeopleOS password reset code", EmailLog.Status.CONSOLE),
                ("candidate.shortlisted", "Candidate shortlisted", EmailLog.Status.SENT),
                ("leave.requested", "Leave request received", EmailLog.Status.CONSOLE),
                ("security.blocked", "Security alert: INJECTION_BLOCKED", EmailLog.Status.SENT),
            ):
                EmailLog.objects.get_or_create(
                    tenant=tenant,
                    recipient_email=hr_user.email,
                    event_type=event_type,
                    subject=subject,
                    defaults={"status": mail_status},
                )
            self.stdout.write(self.style.SUCCESS(f"Seeded tenant {slug} ({name})"))
        from audits.chain import backfill_chain

        for tenant in Organization.objects.all():
            rows = backfill_chain(tenant)
            self.stdout.write(f"Audit chain rebuilt for {tenant.slug}: {rows} rows")
        self.stdout.write("")
        self.stdout.write("Demo credentials (per tenant):")
        for slug, name, _unit, _accent in TENANTS:
            people = PEOPLE[slug]
            self.stdout.write(f"  {name} HR       : {people['hr_email']} / Hr@12345")
            self.stdout.write(f"  {name} Employee : {people['emp_email']} / Employee@12345")
