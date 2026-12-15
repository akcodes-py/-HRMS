"""Generate the v4 brag scene HTML files (1920x1080) from fresh screenshots."""

BASE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ width:1920px; height:1080px; overflow:hidden; font-family: Inter, "Segoe UI", Arial, sans-serif; background:#09090b; position:relative; }}
  img.shot {{ position:absolute; inset:0; width:1920px; height:1080px; object-fit:cover; object-position:top left; }}
  .bar {{ position:absolute; left:0; right:0; bottom:0; height:220px;
    background:linear-gradient(to top, rgba(9,9,11,.94) 0%, rgba(9,9,11,.55) 60%, transparent 100%);
    display:flex; flex-direction:column; justify-content:flex-end; padding:0 84px 42px; }}
  .kicker {{ font-size:22px; font-weight:700; letter-spacing:5px; text-transform:uppercase; color:#a5b4fc; margin-bottom:12px; }}
  .cap {{ font-size:54px; font-weight:800; letter-spacing:-1px; color:#fff; }}
  .cap .hl {{ color:#c4b5fd; }}
</style></head><body>
  <img class="shot" src="{image}">
  <div class="bar"><div class="kicker">{kicker}</div><div class="cap">{caption}</div></div>
</body></html>
"""

SLIDES = [
    ("s2.html", "shot-dashboard.png", "PeopleOS v4", "Role-aware dashboards &mdash; <span class=\"hl\">company KPIs for HR, personal cards for employees.</span>"),
    ("s3.html", "shot-nattai.png", "Natt AI", "Policy answers, <span class=\"hl\">grounded, cited and role-checked.</span>"),
    ("s4.html", "shot-meetings.png", "CredMeet", "Meetings for everyone &mdash; <span class=\"hl\">book a slot, cancel, reopen automatically.</span>"),
    ("s5.html", "shot-recruiting.png", "Recruiting Copilot", "Resumes scored against the JD &mdash; <span class=\"hl\">matched skills, scorecards, interview questions.</span>"),
    ("s6.html", "shot-interview.png", "Interview Suite", "AI voice and technical screens &mdash; <span class=\"hl\">avatar, transcript and rubric scorecards.</span>"),
    ("s7.html", "shot-analytics.png", "People Analytics", "Funnel, grounded rate, RBAC blocks &mdash; <span class=\"hl\">webhooks and email delivery in one hub.</span>"),
    ("s8.html", "shot-audit.png", "Audit Trail", "Every action attributed. <span class=\"hl\">Every block logged.</span>"),
]

for filename, image, kicker, caption in SLIDES:
    with open(filename, "w", encoding="utf-8") as handle:
        handle.write(BASE.format(image=image, kicker=kicker, caption=caption))
    print("wrote", filename)
