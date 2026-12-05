"""Render the same rolling calendar and activity levels visible on the public profile."""
from copy import deepcopy
import math
import random
import xml.etree.ElementTree as ET
import calendar
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "scripts/wildflower-specimens.svg"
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
        if not 365 <= len(days) <= 373 or (days[-1][0] - days[0][0]).days + 1 != len(days):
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


SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", SVG[1:-1])
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def coordinates(start, columns):
    rng = random.Random(4412)
    anchors = [64 + 1080 * i / (columns - 1) + 8 * math.sin(i*.72)
               + 5 * math.sin(i*.31 + 1.3) for i in range(columns)]
    ridge = [rng.uniform(-16, 16) for _ in range(columns//3 + 4)]
    spread = [rng.uniform(.73, 1.13) for _ in range(columns//3 + 4)]
    lean = [rng.uniform(-4, 7) for _ in range(columns//2 + 5)]

    def interpolate(values, t):
        i = int(t)
        u = t-i
        u = u*u*(3-2*u)
        return values[i]*(1-u) + values[i+1]*u

    recent = []
    positions = {}
    for week, anchor in enumerate(anchors):
        offsets = [0]
        for _ in range(6):
            offsets.append(offsets[-1] + rng.uniform(7, 23))
        for weekday, offset in enumerate(offsets):
            day = start + timedelta(days=week*7+weekday)
            y = (282 + interpolate(ridge, week/3) + interpolate(spread, week/3)
                 * (offset/offsets[-1]-.5) * rng.uniform(118, 142))
            x = anchor + rng.uniform(-12, 12) + 5*math.sin(weekday*.81+week*.53)
            candidates = [(x,y)] + [(x+rng.uniform(-10,10), y+rng.uniform(-2,2)) for _ in range(20)]
            def clearance(point):
                return min((math.dist(point, other) for other in recent[-35:]), default=100)
            x,y = next((p for p in candidates if clearance(p)>10.5), max(candidates, key=clearance))
            recent.append((x,y))
            positions[day] = (x,y,interpolate(lean,week/2))
    return anchors, positions


def element(parent, tag, **attributes):
    return ET.SubElement(parent, SVG+tag, attributes)


def specimen(parent, source, transform):
    group = element(parent, "g", transform=transform)
    group.extend(deepcopy(list(source)))


def grow(day, level, count, position, art):
    x,y,breeze = position
    rng = random.Random(day.toordinal()+1337)
    depth = min(1,max(0,(y-195)/170))
    h = (rng.uniform(14,23) if level else rng.uniform(5,14.5))*(.8+.4*depth)
    dx = breeze+rng.uniform(-5,5)
    rotation = rng.uniform(-38,38)
    size = .67+.32*depth+rng.uniform(-.08,.08)
    slant = rng.uniform(.72,.98)
    green = rng.choice(("#758044","#80874f","#74854a","#89934e","#7e8948"))
    label = f"{day} · {count} contribution" + ("" if count==1 else "s")
    plant = ET.Element(SVG+"g", {"class":"plant", "data-label":label,
                                 "transform":f"translate({x:.2f} {y:.2f})"})
    title = element(plant,"title")
    title.text = label
    glyph_id = f"day-{day}"
    glyph = element(element(plant,"defs"), "g", id=glyph_id)
    element(glyph,"path", d=f"M{-dx:.2f},{h:.2f} Q{-dx*1.12-1:.2f},{h*.49:.2f} 0,0",
            fill="none",stroke=green,**{"stroke-width":f"{.75+.35*depth:.2f}","stroke-linecap":"round"})
    if level:
        choice = random.Random(day.toordinal()+61834)
        kind = (level-1)*3+choice.randrange(3)
        pose = choice.randrange(6)
        head = art[f"heads-{kind}-{pose}"]
        species = head.get("data-species")
        plant.attrib.update({"data-species":species, "data-pose":str(pose),"data-level":str(level)})
        title.text += f" · {species} · Level {level}"
        specimen(glyph,head,f"scale({1.33*size:.2f} {1.33*size*slant:.2f})")
        for i,t in enumerate((.85,.96) if kind in (4,10,11) else (.45,.74)):
            lx = 2*t*(1-t)*(-dx*1.12-1) - t*t*dx
            ly = 2*t*(1-t)*h*.49 + t*t*h
            specimen(glyph,art[f"leaves-{kind}-{pose}"],
                     f"translate({lx:.2f} {ly:.2f}) rotate({choice.uniform(-14,12):.2f}) scale({(-1)**i*.83} .83)")
    else:
        blades = ("M0 1Q-4.8-.5-4.7-5.2Q-1.1-3 0 1ZM0 1Q1.3-2 4.4-3.6Q3.5-.4 0 1Z",
                  "M0 1Q-2.2-4.3 .7-7Q1.7-2.6 0 1ZM-.4 2Q-2 .9-3.6.3Q-2.9 2.1-.4 2Z",
                  "M0 1Q-3.5-1.8-1.1-4.7Q2-3.5 1.8-.8L0 1Z")
        blade = rng.choice(blades)
        side = rng.choice((-1,1))
        element(glyph,"path",d=blade,fill=green,
                transform=f"rotate({rotation:.1f}) scale({side*size:.2f} {slant*size:.2f})")
        side = rng.choice((-1,1))
        element(glyph,"path",d=f"M{-dx*.71:.2f} {.62*h:.2f} q{side*2.5} -5 {side*6} -5.8 q{-side*1.3} 4.8 {-side*6} 5.8Z",fill=green,opacity=".82")
    element(glyph,"circle",r="6",fill="transparent")
    wind = element(plant,"g",**{"class":"wind"})
    phase = x/126 + min(1,max(0,(y-192)/156))*.84
    amplitude = (10+8*depth)*1.5
    values = []
    for i in range(37):
        t = math.tau*(i%36)/36
        angle = amplitude*(.70*math.sin(2*t-phase)+.25*math.sin(t-phase*.54)+.08*math.sin(4*t-2*phase+.3))
        values.append(f"{angle:.3f} {-dx:.2f} {h:.2f}")
    element(wind,"animateTransform",attributeName="transform",type="rotate",dur="11.4s",
            repeatCount="indefinite",values=";".join(values))
    element(wind,"use",href="#"+glyph_id)
    element(plant,"use",href="#"+glyph_id,**{"class":"still-plant"})
    return plant


def refresh(days, output=OUTPUT):
    root = ET.parse(output).getroot()
    existing = root.findall(SVG+"g[@class='plant']")
    by_date = {date.fromisoformat(p.get("data-label")[:10]):p for p in existing}
    def matches(p,level,count):
        return int(p.get("data-level","0"))==level and int(p.get("data-label").split(" · ")[1].split()[0])==count
    if len(by_date)==len(days) and all(d in by_date and matches(by_date[d],level,n) for d,level,n in days):
        return
    start = days[0][0] - timedelta(days=(days[0][0].weekday()+1)%7)
    anchors,positions = coordinates(start,(days[-1][0]-start).days//7+1)
    art = {item.get("id"):item for item in ET.parse(ART).getroot()}
    insert = list(root).index(existing[0])
    months = root.findall(SVG+"text[@y='377']")
    month_style = months[0].attrib.copy()
    for item in existing+months:
        root.remove(item)
    plants = []
    for day,level,n in days:
        position = positions[day]
        plant = by_date.get(day)
        if (plant is None or not matches(plant,level,n)
                or plant.get("transform")!=f"translate({position[0]:.2f} {position[1]:.2f})"):
            plant = grow(day,level,n,position,art)
        root_y = float(re.match(r"M[^,]+,([-\d.]+)",plant.find(".//"+SVG+"path").get("d"))[1])
        plants.append((position[1]+root_y,plant))
    for _,plant in sorted(plants,key=lambda item:item[0]):
        root.insert(insert,plant)
        insert+=1
    for day,_,_ in days:
        if day.day==1:
            label=ET.Element(SVG+"text",month_style.copy())
            label.set("x",f"{anchors[(day-start).days//7]:.2f}")
            label.text=calendar.month_abbr[day.month]
            root.insert(insert,label)
            insert+=1
    footer=root.findall(SVG+"g")[-1].findall(SVG+"text")
    footer[0].text=f"{sum(n for _,_,n in days)} contributions"
    footer[1].text=f"{days[0][0]:%d %b %Y} – {days[-1][0]:%d %b %Y}"
    temporary=output.with_suffix(".tmp")
    ET.ElementTree(root).write(temporary,encoding="utf-8")
    temporary.replace(output)


if __name__=="__main__":
    refresh(read_public_calendar())
