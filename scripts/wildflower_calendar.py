"""Render the same rolling calendar and activity levels visible on the public profile."""
import base64
import calendar
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "assets/wildflower-landscape.webp"
OUTPUT = ROOT / "assets/wildflower-calendar.svg"
PUBLIC_CALENDAR = "https://github.com/users/Tibefox/contributions"


class ContributionCalendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tips = {}
        self.tip_id = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs and "data-level" in attrs:
            day = date.fromisoformat(attrs["data-date"])
            self.cells[day] = (attrs["id"], int(attrs["data-level"]))
        elif tag == "tool-tip":
            self.tip_id = attrs.get("for")

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tip_id = None

    def handle_data(self, text):
        if self.tip_id:
            self.tips[self.tip_id] = self.tips.get(self.tip_id, "") + text

    def days(self):
        days = []
        for day, (cell, level) in sorted(self.cells.items()):
            match = re.match(r"\s*(No|[\d,]+) contributions? on\b", self.tips.get(cell, ""))
            if not match or level not in range(5):
                raise ValueError(f"Incomplete GitHub calendar cell: {day}")
            count = 0 if match[1] == "No" else int(match[1].replace(",", ""))
            if (level == 0) != (count == 0):
                raise ValueError(f"Inconsistent GitHub calendar cell: {day}")
            days.append((day, level, count))
        if not 365 <= len(days) <= 371 or (days[-1][0] - days[0][0]).days + 1 != len(days):
            raise ValueError("Incomplete rolling-year calendar. Keeping the last successful image.")
        return days


def read_public_calendar():
    response = subprocess.check_output([
        "curl", "--fail", "--silent", "--show-error", "--location", "--compressed",
        "--retry", "3", "--max-time", "45", "-H", "Accept-Language: en", PUBLIC_CALENDAR,
    ])
    parser = ContributionCalendar()
    parser.feed(response.decode("utf-8"))
    parser.close()
    return parser.days()


def make_symbols():
    flowers = ['<g id="f0"><path fill="#a1ae91" d="M-.5 2Q-4 2-4-1Q-1.3-1.5-.5 2ZM0 2Q0-2 3.5-3Q4 0 0 2Z"/></g>']
    # Both the silhouette and the pigment change with GitHub's activity level.
    for level, (petals, radius, color) in enumerate([
        (3, 2.3, "#d7a88d"), (4, 2.8, "#c87b75"),
        (5, 3.4, "#a16186"), (6, 3.9, "#695a99"),
    ], 1):
        shapes = "".join(
            f'<ellipse cy="{-radius*.72:.2f}" rx="{radius*.49:.2f}" ry="{radius*.80:.2f}" '
            f'transform="rotate({i*360/petals:.1f})"/>'
            for i in range(petals)
        )
        flowers.append(f'<g id="f{level}"><path d="M0 5Q1 2 0 0" fill="none" stroke="#738565"/>'
                       f'<g fill="{color}">{shapes}</g><circle r="1.35" fill="#f2cf7d"/></g>')
    return "".join(flowers)


def render(days):
    first, last = days[0][0], days[-1][0]
    start = first - timedelta(days=(first.weekday()+1) % 7)
    columns = (last-start).days // 7 + 1
    pitch = 875 / (columns - 1)
    image_data = base64.b64encode(ART.read_bytes()).decode("ascii")
    total = sum(n for _, _, n in days)
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="960" height="528" viewBox="0 0 960 528" role="img" aria-labelledby="title desc">',
        '<title id="title">Wildflower contribution calendar</title>',
        f'<desc id="desc">A Tibetan fox bends toward a yellow poppy in a meadow beside a stream. '
        f'{total} public-profile contributions from {first} through {last}. One plant per day; '
        'larger flowers mark higher activity.</desc>',
        '<style>text{font-family:system-ui,sans-serif;fill:#344a3f}.note{fill:#536658;font-size:11px}'
        '.flower{animation:sway 6s ease-in-out infinite}@keyframes sway{0%,100%{transform:rotate(-5deg)}'
        '50%{transform:rotate(6deg)}}@media(prefers-reduced-motion:reduce){.flower{animation:none}}</style>',
        '<defs>'+make_symbols()+'</defs>',
        '<rect width="960" height="528" fill="#f3f2e7"/>',
        f'<image width="960" height="320" xlink:href="data:image/webp;base64,{image_data}"/>',
        '<text x="22" y="350" style="font-family:Georgia,serif;font-size:23px">Wildflower calendar</text>',
        f'<text x="938" y="349" text-anchor="end" style="font-size:14px">{total:,} contributions · past year</text>',
    ]
    previous_label = -5
    for day, level, count in days:
        column, row = divmod((day-start).days, 7)
        x, y = 62+column*pitch, 387+row*16.4
        if day.day == 1 and column - previous_label >= 3 and column < columns-1:
            lines.append(f'<text class="note" x="{x-3:.2f}" y="372">{calendar.month_abbr[day.month]}</text>')
            previous_label = column
        label = f'{day}: {count} contribution' + ('' if count == 1 else 's')
        plant = f'<use xlink:href="#f{level}"/>'
        if level:
            plant = f'<g class="flower" style="animation-delay:-{(column%19)*.12:.2f}s">{plant}</g>'
        lines.append(f'<g transform="translate({x:.2f} {y:.1f})"><title>{label}</title>{plant}</g>')
    for row, name in ((1,"Mon"),(3,"Wed"),(5,"Fri")):
        lines.append(f'<text class="note" x="21" y="{391+row*16.4:.1f}">{name}</text>')
    lines.append('<text class="note" x="22" y="514">One plant per day</text>'
                 '<text class="note" x="800" y="514">Less</text>')
    for level in range(5):
        lines.append(f'<use x="{839+level*15}" y="510" xlink:href="#f{level}"/>')
    lines.append('<text class="note" x="914" y="514">More</text></svg>')
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    days = read_public_calendar()
    image = render(days)
    if not OUTPUT.exists() or OUTPUT.read_text() != image:
        tmp = OUTPUT.with_suffix(".tmp")
        tmp.write_text(image)
        tmp.replace(OUTPUT)
    print(f"{len(days)} days through {days[-1][0]}, {sum(n for _, _, n in days)} contributions")
