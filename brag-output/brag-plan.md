# /brag plan — PeopleOS v4

**Angle:** The AI HR Operating System with production-readiness hardening: role-aware dashboards, tenant isolation, grounded Natt AI, CredMeet, and governance analytics.
**Hook:** "HR that answers back." (PeopleOS branding)
**Tone:** default. Landscape 1920×1080, 30fps, 25.2s. Static slides + smooth fade-through-black transitions (no zoom).
**Music:** 120 BPM synthesized loop; cuts on beats.

## Storyboard (9 slides, 0.6s fade-through-black transitions)
| # | Slide | Caption |
|---|-------|---------|
| 1 | Hook card | "HR that answers back." |
| 2 | Dashboard (dark mode, real screenshot) | Role-aware dashboards — company KPIs for HR, personal cards for employees |
| 3 | Natt AI (real screenshot) | Policy answers, grounded, cited and role-checked |
| 4 | CredMeet (real screenshot) | Meetings for everyone — book a slot, cancel, reopen automatically |
| 5 | Recruiting Copilot (real screenshot) | Resumes scored against the JD — matched skills, scorecards, interview questions |
| 6 | Interview Suite (real screenshot) | AI voice and technical screens — avatar, transcript and rubric scorecards |
| 7 | People Analytics (real screenshot) | Funnel, grounded rate, RBAC blocks — webhooks and email delivery in one hub |
| 8 | Audit Trail (real screenshot) | Every action attributed. Every block logged |
| 9 | Outro card | Role-locked. Audit-logged. + github.com/akcodes-py/-HRMS |

## Data note
Fictional demo-seed records only (@snapdeal.demo, @unicommerce.demo, @stellaro.demo). No secrets.

## Reproducing the cut
Published artefacts: `brag-output/brag.mp4` (25.2 s, 1920×1080, 30 fps, h264 + aac) and
`brag-output/brag.jpg` (poster, 1920×1080). The pipeline lives in
`brag-output-2026-12-14-195428/work/`; the generated stills, the title/outro renders and the
intermediate mp4s are gitignored because they are rebuildable:

1. `python compose_scenes.py` — Pillow composite of `shot-*.png` screenshots + gradient caption
   bar into `s2.png … s8.png` (exact 1920×1080; Chromium cannot be pinned to that CSS
   viewport on this machine).
2. `python assemble_v4.py` — fade-through-black transitions across `s1…s9.png` at 1920×1080, 30 fps.
3. `python bake_poster.py` — extract the 1.5 s frame as `brag.jpg`, then bake it in as frame 0
   so the poster matches the first painted frame.

The screenshots and the title/outro cards (`s1`, `s9`) are captured, not generated; re-capture
them with the readiness gate in `WORKFLOWS.md` (no `.animate-spin`, no skeleton, API resource
count stable) at a native 1920×1080 CSS viewport with device pixel ratio 1. The audio bed is
embedded in `brag.mp4`; extract it with
`ffmpeg -i brag-output/brag.mp4 -vn music.wav` if you need to re-assemble.

