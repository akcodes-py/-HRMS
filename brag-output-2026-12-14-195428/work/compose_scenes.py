"""Compose the 1920x1080 brag scene stills from fresh screenshots.

The caption bar is drawn with Pillow instead of rendering `make_scenes.py`'s
HTML, so the cut stays reproducible even when the browser's zoom changes. The
screenshots themselves are captured with viewport emulation at 1920x1080 CSS and
device pixel ratio 1, using a "css"-scaled screenshot; the output here is
byte-for-byte 1920x1080, which is what `assemble_v4.py` expects.

Run from this directory:  python compose_scenes.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1920
HEIGHT = 1080
BAR_HEIGHT = 360
PAD_X = 84
PAD_BOTTOM = 42
KICKER_SIZE = 22
KICKER_TRACKING = 5
CAPTION_SIZE = 46
LINE_GAP = 16

KICKER_COLOR = (165, 180, 252)
CAPTION_COLOR = (255, 255, 255)
HIGHLIGHT_COLOR = (196, 181, 253)

FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_REGULAR = r"C:\Windows\Fonts\segoeui.ttf"

SLIDES = [
    (
        "s2.png",
        "shot-dashboard.png",
        "PeopleOS v4",
        [("Role-aware dashboards \u2014 ", False), ("company KPIs for HR, personal cards for employees.", True)],
    ),
    (
        "s3.png",
        "shot-nattai.png",
        "Natt AI",
        [("Policy answers, ", False), ("grounded, cited and role-checked.", True)],
    ),
    (
        "s4.png",
        "shot-meetings.png",
        "CredMeet",
        [("Meetings for everyone \u2014 ", False), ("book a slot, cancel, reopen automatically.", True)],
    ),
    (
        "s5.png",
        "shot-recruiting.png",
        "Recruiting Copilot",
        [("Resumes scored against the JD \u2014 ", False), ("matched skills, scorecards, interview questions.", True)],
    ),
    (
        "s6.png",
        "shot-interview.png",
        "Interview Suite",
        [("AI voice and technical screens \u2014 ", False), ("avatar, transcript and rubric scorecards.", True)],
    ),
    (
        "s7.png",
        "shot-analytics.png",
        "People Analytics",
        [("Funnel, grounded rate, RBAC blocks \u2014 ", False), ("webhooks and email delivery in one hub.", True)],
    ),
    (
        "s8.png",
        "shot-audit.png",
        "Audit Trail",
        [("Every action attributed. ", False), ("Every block logged.", True)],
    ),
]


def load_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default(size)


def add_gradient(image):
    overlay = Image.new("RGBA", (WIDTH, BAR_HEIGHT), (0, 0, 0, 0))
    pixels = overlay.load()
    for row in range(BAR_HEIGHT):
        ratio = row / (BAR_HEIGHT - 1)
        ramp = min(1.0, max(0.0, (ratio - 0.02) / 0.55))
        alpha = int(round(255 * 0.99 * ramp))
        for col in range(WIDTH):
            pixels[col, row] = (9, 9, 11, alpha)
    base = image.convert("RGBA")
    base.alpha_composite(overlay, (0, HEIGHT - BAR_HEIGHT))
    return base.convert("RGB")


def draw_kicker(draw, text, top, font):
    cursor = PAD_X
    for char in text.upper():
        draw.text((cursor, top), char, font = font, fill = KICKER_COLOR)
        cursor += draw.textlength(char, font = font) + KICKER_TRACKING


def wrap_runs(draw, runs, font, max_width):
    lines = []
    current = []
    current_width = 0.0
    space_width = draw.textlength(" ", font = font)
    for text, highlight in runs:
        parts = text.split(" ")
        for index, part in enumerate(parts):
            if index > 0:
                current.append((" ", highlight, space_width))
                current_width += space_width
            if not part:
                continue
            width = draw.textlength(part, font = font)
            if current_width + width > max_width and any(not item[0].isspace() for item in current):
                lines.append(current)
                current = []
                current_width = 0.0
            current.append((part, highlight, width))
            current_width += width
    if any(not item[0].isspace() for item in current):
        lines.append(current)
    return lines


def draw_caption(draw, runs, font):
    max_width = WIDTH - 2 * PAD_X
    lines = wrap_runs(draw, runs, font, max_width)
    ascent, descent = font.getmetrics()
    line_height = ascent + descent + LINE_GAP
    total_height = line_height * len(lines) - LINE_GAP
    top = HEIGHT - PAD_BOTTOM - total_height
    for line_index, line in enumerate(lines):
        x = float(PAD_X)
        y = top + line_index * line_height
        for text, highlight, width in line:
            draw.text((x, y), text, font = font, fill = HIGHLIGHT_COLOR if highlight else CAPTION_COLOR)
            x += width
    return top


def compose(target, shot, kicker, runs):
    image = Image.open(shot).convert("RGB")
    if image.size != (WIDTH, HEIGHT):
        image = image.resize((WIDTH, HEIGHT), Image.LANCZOS)
    image = add_gradient(image)
    draw = ImageDraw.Draw(image)
    caption_font = load_font(FONT_BOLD, CAPTION_SIZE)
    kicker_font = load_font(FONT_REGULAR, KICKER_SIZE)
    caption_top = draw_caption(draw, runs, caption_font)
    draw_kicker(draw, kicker, caption_top - KICKER_SIZE - 26, kicker_font)
    image.save(target, "PNG", optimize = True)
    print("wrote", target, image.size)


def main():
    here = Path(__file__).parent
    for target, shot, kicker, runs in SLIDES:
        compose(here / target, here / shot, kicker, runs)


if __name__ == "__main__":
    main()
