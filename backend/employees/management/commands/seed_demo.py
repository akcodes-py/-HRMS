"""Seed a realistic demo dataset so the UI has something to show.

Usage:
    python manage.py seed_demo           # create data (idempotent)
    python manage.py seed_demo --flush   # wipe HRMS data first
"""

import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from attendence.models import Attendance, LeaveRequest
from employees.models import Department, Designation, Employee
from jobs.models import JobApplication, JobPosting
from payroll.models import PayrollRun, SalaryStructure
from payroll.services import generate_payroll_run

User = get_user_model()

DEPARTMENTS = [
    ("Engineering", "ENG", "Product engineering and platform"),
    ("Human Resources", "HR", "People operations"),
    ("Sales", "SALES", "Revenue and partnerships"),
    ("Finance", "FIN", "Accounting and payroll"),
    ("Design", "DES", "Product and brand design"),
    ("Marketing", "MKT", "Growth and communications"),
]

PEOPLE = [
    ("Aarav", "Sharma", "ADMIN", "Engineering", "Engineering Manager", 180000),
    ("Priya", "Nair", "HR", "Human Resources", "HR Manager", 120000),
    ("Rohan", "Mehta", "MANAGER", "Engineering", "Senior Engineer", 140000),
    ("Isha", "Verma", "MANAGER", "Sales", "Sales Lead", 110000),
    ("Kabir", "Singh", "EMPLOYEE", "Engineering", "Backend Engineer", 95000),
    ("Ananya", "Iyer", "EMPLOYEE", "Engineering", "Frontend Engineer", 92000),
    ("Vikram", "Rao", "EMPLOYEE", "Design", "Product Designer", 88000),
    ("Sneha", "Gupta", "EMPLOYEE", "Marketing", "Growth Marketer", 76000),
    ("Arjun", "Patel", "EMPLOYEE", "Finance", "Accountant", 82000),
    ("Meera", "Joshi", "EMPLOYEE", "Sales", "Account Executive", 78000),
    ("Dev", "Kulkarni", "EMPLOYEE", "Engineering", "QA Engineer", 70000),
    ("Riya", "Bose", "EMPLOYEE", "Human Resources", "Recruiter", 68000),
]


class Command(BaseCommand):
    help = "Populate the database with demo HRMS data"

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true", help="Delete existing data first")
        parser.add_argument("--days", type=int, default=45, help="Days of attendance history")

    def handle(self, *args, **options):
        random.seed(42)

        if options["flush"]:
            self.stdout.write("Flushing existing HRMS data...")
            PayrollRun.objects.all().delete()
            LeaveRequest.objects.all().delete()
            Attendance.objects.all().delete()
            JobApplication.objects.all().delete()
            JobPosting.objects.all().delete()
            Employee.objects.all().delete()
            User.objects.all().delete()
            Department.objects.all().delete()

        departments = {}
        for name, code, description in DEPARTMENTS:
            dept, _ = Department.objects.update_or_create(
                code=code, defaults={"name": name, "description": description}
            )
            departments[name] = dept

        designations = {}
        for name, code, _ in DEPARTMENTS:
            for title in ["Manager", "Senior", "Associate"]:
                designation, _ = Designation.objects.update_or_create(
                    department=departments[name],
                    title=f"{title} - {name}",
                    defaults={
                        "level": title,
                        "min_salary": Decimal("50000"),
                        "max_salary": Decimal("200000"),
                    },
                )
                designations[(name, title)] = designation

        users = []
        for index, (first, last, role, dept, title, salary) in enumerate(PEOPLE):
            email = f"{first.lower()}.{last.lower()}@acme.test"
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "username": email.split("@")[0],
                    "first_name": first,
                    "last_name": last,
                    "role": role,
                    "phone": f"98765{index:05d}",
                    "city": "Pune",
                    "state": "Maharashtra",
                    "country": "India",
                },
            )
            if created:
                password = "Admin@12345" if role == "ADMIN" else "Employee@12345"
                user.set_password(password)
                user.save()
            users.append(user)

            employee = getattr(user, "employee", None)
            if employee is None:
                employee = Employee.objects.create(
                    user=user, employee_id=Employee._next_employee_id()
                )
            employee.department = departments[dept]
            level = "Manager" if role in {"ADMIN", "HR", "MANAGER"} else "Associate"
            employee.designation = designations[(dept, level)]
            employee.base_salary = Decimal(salary)
            employee.date_of_joining = timezone.localdate() - timedelta(days=random.randint(90, 1200))
            employee.date_of_birth = date(
                random.randint(1985, 2000), random.randint(1, 12), random.randint(1, 28)
            )
            employee.status = Employee.Status.ACTIVE
            employee.work_location = random.choice(["Pune", "Remote", "Bengaluru", "Mumbai"])
            employee.bank_name = "HDFC Bank"
            employee.bank_account = f"50100{random.randint(100000, 999999)}"
            employee.ifsc = "HDFC0001234"
            employee.emergency_contact_name = f"{first} Sr."
            employee.emergency_contact_phone = f"99887{index:05d}"
            employee.save()

        # Reporting lines
        admin_user = User.objects.get(email="aarav.sharma@acme.test")
        hr_user = User.objects.get(email="priya.nair@acme.test")
        engineering_lead = User.objects.get(email="rohan.mehta@acme.test")
        sales_lead = User.objects.get(email="isha.verma@acme.test")

        for employee in Employee.objects.all():
            if employee.user in {admin_user, hr_user}:
                employee.manager = None
            elif employee.department and employee.department.name == "Engineering":
                employee.manager = getattr(engineering_lead, "employee", None)
            elif employee.department and employee.department.name == "Sales":
                employee.manager = getattr(sales_lead, "employee", None)
            else:
                employee.manager = getattr(hr_user, "employee", None)
            employee.save()

        departments["Engineering"].head = getattr(engineering_lead, "employee", None)
        departments["Engineering"].save()
        departments["Human Resources"].head = getattr(hr_user, "employee", None)
        departments["Human Resources"].save()

        # Salary structures
        for employee in Employee.objects.all():
            gross = employee.base_salary
            SalaryStructure.objects.update_or_create(
                employee=employee,
                defaults={
                    "basic": round(gross * Decimal("0.50"), 2),
                    "hra": round(gross * Decimal("0.20"), 2),
                    "conveyance": round(gross * Decimal("0.10"), 2),
                    "medical": round(gross * Decimal("0.05"), 2),
                    "special_allowance": round(gross * Decimal("0.15"), 2),
                },
            )

        # Attendance history
        days = options["days"]
        today = timezone.localdate()
        created_attendance = 0
        for employee in Employee.objects.all():
            for offset in range(days):
                day = today - timedelta(days=offset)
                if day.weekday() >= 5:
                    continue
                roll = random.random()
                if roll < 0.05:
                    status = Attendance.Status.ABSENT
                    check_in = check_out = None
                elif roll < 0.10:
                    status = Attendance.Status.LEAVE
                    check_in = check_out = None
                else:
                    status = Attendance.Status.PRESENT
                    start_hour = random.choice([9, 9, 9, 10, 10, 11])
                    check_in = timezone.make_aware(
                        datetime.combine(day, time(hour=start_hour, minute=random.randint(0, 59)))
                    )
                    hours = random.choice([8, 8.5, 9, 9.5, 10])
                    check_out = check_in + timedelta(hours=hours)

                record = Attendance.objects.create(
                    employee=employee,
                    date=day,
                    check_in=check_in,
                    check_out=check_out,
                    status=status,
                )
                if check_in:
                    record.recalculate()
                created_attendance += 1
        self.stdout.write(f"Attendance rows: {created_attendance}")

        # Leave requests
        for employee in Employee.objects.all()[:6]:
            start = today + timedelta(days=random.randint(2, 20))
            LeaveRequest.objects.get_or_create(
                employee=employee,
                start_date=start,
                defaults={
                    "end_date": start + timedelta(days=random.randint(0, 3)),
                    "leave_type": random.choice(
                        [
                            LeaveRequest.LeaveType.CASUAL,
                            LeaveRequest.LeaveType.SICK,
                            LeaveRequest.LeaveType.EARNED,
                        ]
                    ),
                    "reason": "Personal / family commitment",
                },
            )

        # A processed payroll for last month
        last_month = today.replace(day=1) - timedelta(days=1)
        run, _ = PayrollRun.objects.get_or_create(
            month=last_month.month, year=last_month.year
        )
        if run.status == PayrollRun.Status.DRAFT:
            generate_payroll_run(run)
            run.processed_by = admin_user
            run.status = PayrollRun.Status.PUBLISHED
            run.save()
            run.payslips.update(status="PAID")

        # Recruitment pipeline
        jobs_data = [
            ("Senior Backend Engineer", "Engineering", 2, "Pune"),
            ("Product Designer", "Design", 1, "Remote"),
            ("Sales Development Rep", "Sales", 3, "Mumbai"),
        ]
        for title, dept, openings, location in jobs_data:
            job, _ = JobPosting.objects.get_or_create(
                title=title,
                defaults={
                    "department": departments[dept],
                    "description": f"We are hiring a {title} to join the {dept} team.",
                    "requirements": "3+ years of relevant experience. Strong communication.",
                    "location": location,
                    "openings": openings,
                    "salary_min": Decimal("60000"),
                    "salary_max": Decimal("160000"),
                    "experience_min": 2,
                    "experience_max": 8,
                    "posted_by": hr_user,
                    "status": JobPosting.Status.OPEN,
                },
            )
            for index in range(random.randint(3, 6)):
                JobApplication.objects.get_or_create(
                    job=job,
                    email=f"candidate{index}@example.com",
                    defaults={
                        "candidate_name": f"Candidate {index + 1}",
                        "phone": f"90000{index:05d}",
                        "stage": random.choice(
                            [
                                JobApplication.Stage.APPLIED,
                                JobApplication.Stage.SCREENING,
                                JobApplication.Stage.INTERVIEW,
                                JobApplication.Stage.OFFER,
                            ]
                        ),
                        "rating": random.randint(2, 5),
                        "source": random.choice(["Website", "Referral", "LinkedIn"]),
                    },
                )

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write("  Admin    : aarav.sharma@acme.test / Admin@12345")
        self.stdout.write("  HR       : priya.nair@acme.test / Employee@12345")
        self.stdout.write("  Manager  : rohan.mehta@acme.test / Employee@12345")
        self.stdout.write("  Employee : kabir.singh@acme.test / Employee@12345")
