"""Render the same rolling calendar and activity levels visible on the public profile."""
from collections import Counter, defaultdict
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


FLOWERS = (0, 1, 2, 3, 5)
# Keep the deep-purple sweet violet (10) in the meadow palette.
SEED_KINDS = (*range(9), 10)
MEADOW_KINDS = (*range(8), 10)
ARTWORK = {g.get("id"): g for g in ET.parse(ART).getroot()}
EXTRA_ART = ET.parse(ART.parent/"meadow-specimens.svg").getroot()
EXTRA_FORMS = {g.get("id"):g for g in EXTRA_ART.findall(SVG+"g")}
# Swap a small share of the neighbouring hues. Keep the established palette.
COMPANION_SPECIES = {0:13, 1:14, 2:13, 3:14, 4:13, 5:12, 6:12}

def specimen_bank():
    # grow() already draws the matching stem, leaves and petals of each specimen.
    # Find one seed for each shape and pose, independently of the calendar.
    bank = {}
    d = date(2000, 1, 1)
    while len(bank) < len(MEADOW_KINDS)*6:
        rng = random.Random(d.toordinal()+61834)
        variant, pose = rng.randrange(3), rng.randrange(6)
        for family in range(4):
            key = (family*3+variant, pose)
            if key[0] in MEADOW_KINDS and key not in bank:
                bank[key] = grow(d, family+1, 1, (70,275,0), ARTWORK)
        d += timedelta(days=1)
    return bank



# The eight flowers selected for the daily clusters.
DAILY_KINDS = {
    "Leucanthemum vulgare": 0, "Linum perenne": 3, "Centaurea cyanus": 6,
    "Trifolium pratense": 7, "Viola odorata": 10, "Galium verum": 13,
    "Myosotis alpestris": 14, "Paeonia lactiflora": 16,
}


def group_by_day(plants, previous, shape):
    groups = defaultdict(list)
    poses = defaultdict(list)
    for plant in plants:
        species = plant.get("data-species")
        groups[plant.get("data-day")].append(plant)
        ref = plant.find(SVG+"use").get("href")
        wind = plant.find(".//"+SVG+"animateTransform")
        pivot = wind.get("values").split(";")[0].split()[1:]
        if (ref, pivot) not in poses[species]:
            poses[species].append((ref, pivot))

    primary = {}
    for day, cluster in groups.items():
        counts = Counter(p.get("data-species") for p in cluster)
        primary[day] = previous.get(day, counts.most_common(1)[0][0])
    usage = Counter(species for species in primary.values() if species in DAILY_KINDS)
    for day in sorted(groups):
        species = primary[day]
        if species not in DAILY_KINDS:
            least_used = min(usage[s] for s in DAILY_KINDS)
            choices = sorted(s for s in DAILY_KINDS if usage[s] == least_used)
            species = random.Random(f"{day}/replacement").choice(choices)
            usage[species] += 1
        if not poses[species]:
            for pose in range(6):
                gid, motion, _ = shape((DAILY_KINDS[species], pose))
                pivot = motion.get("values").split(";")[0].split()[1:]
                poses[species].append(("#"+gid, pivot))
        for i, plant in enumerate(groups[day]):
            ref, pivot = random.Random(f"{day}/pose/{i}").choice(poses[species])
            plant.set("data-species", species)
            title = plant.find(SVG+"title")
            title.text = title.text.rsplit(" · ", 1)[0]+" · "+species
            for use in plant.findall(".//"+SVG+"use"):
                use.set("href", ref)
            wind = plant.find(".//"+SVG+"animateTransform")
            wind.set("values", ";".join(" ".join([v.split()[0], *pivot])
                                        for v in wind.get("values").split(";")))


def share_flower_shapes(library):
    """Reuse identical paths and groups across the day's flower specimens."""
    for node in library.iter():
        if node.tail and not node.tail.strip():
            node.tail = None
        if node.text and not node.text.strip():
            node.text = None

    shared = ET.Element(SVG + "defs")
    library.insert(0, shared)
    while True:
        duplicates = defaultdict(list)
        for parent in library.iter():
            for child in parent:
                if child.tag in (SVG + "g", SVG + "path") and "id" not in child.attrib:
                    shape = ET.tostring(child)
                    if len(shape) > 140:
                        duplicates[shape].append((parent, child))

        initial_count = len(shared)
        # Share large groups first, then check which smaller paths still exist.
        for shape in sorted(duplicates, key=len, reverse=True):
            matches = duplicates[shape]
            if len(matches) < 2:
                continue
            reachable = set(library.iter())
            copies = [(p, c) for p, c in matches if p in reachable and c in p]
            if len(copies) < 2:
                continue
            shape_id = f"petal{len(shared)}"
            definition = ET.fromstring(shape)
            definition.set("id", shape_id)
            shared.append(definition)
            for parent, child in copies:
                parent[list(parent).index(child)] = ET.Element(SVG + "use", href="#" + shape_id)
        if len(shared) == initial_count:
            break


def refresh(days, output=OUTPUT):
    """Update the rolling-year artwork while preserving the unchanged landscape."""
    root = ET.parse(output).getroot()
    start = days[0][0] - timedelta(days=(days[0][0].weekday()+1)%7)
    anchors, positions = coordinates(start,(days[-1][0]-start).days//7+1)
    rows = {day.isoformat(): (level,count) for day,level,count in days}
    coords = {day.isoformat(): tuple(round(v,2) for v in positions[day][:2])
              for day,_,_ in days}
    previous = {}
    if root.get("data-layout") == "daily-clusters":
        previous = {p.get("data-day"):p.get("data-species")
                    for p in root.findall(SVG+"g[@class='bloom']")}
    root.set("data-layout", "daily-clusters")
    for item in list(root):
        if item.get("class") in ("plant","bloom") or item.get("id")=="meadow-library":
            root.remove(item)
    library = ET.Element(SVG+"defs", {"id": "meadow-library"})
    library.extend(deepcopy(list(EXTRA_ART.find(SVG+"defs"))))
    root.insert(2,library)
    bank = specimen_bank()
    shapes = {}
    def shape(key):
        if key not in shapes:
            kind, pose = key
            template = {12:3, 13:1, 14:3, 15:2, 16:3}.get(kind,kind)
            src = bank[template,pose]
            glyph=deepcopy(src.find(SVG+"defs/"+SVG+"g"))
            species = src.get("data-species")
            if template != kind:
                head = EXTRA_FORMS[f"heads-{kind}"]
                species = head.get("data-species")
                # grow() wraps the head and two leaves separately. Keep their
                # stem attachments and use a different viewing angle for each pose.
                head_group, *leaves = glyph.findall(SVG+"g")
                del head_group[:]
                tilt = (-19,9,23,-6,14,-12)[pose]
                facing = (-1 if pose%2 else 1)*(1-.035*(pose%3))
                face = ET.SubElement(head_group,SVG+"g",transform=f"rotate({tilt}) scale({facing} {1-.05*(pose%4)})")
                face.extend(deepcopy(list(head)))
                for leaf in leaves:
                    del leaf[:]
                    leaf.extend(deepcopy(list(EXTRA_FORMS[f"leaves-{kind}"])))
            gid="bloom-%d-%d"%key
            glyph.set("id",gid)
            library.append(glyph)
            shapes[key]=(gid,src.find(".//"+SVG+"animateTransform"),species)
        return shapes[key]

    stems = []
    # Inactive dates reserve their patch of open grass without rendering a sprout.
    occupied = [(*coords[day], 2.3) for day,(level,_) in rows.items() if not level]
    # Reserve the centre of each active patch, then distribute extra blooms into
    # open ground. Every head remains closest to its own date's landscape anchor.
    for day,(level,_) in rows.items():
        if level:
            occupied.append((*coords[day],3.8))
    for j in range(max(FLOWERS)):
        for day,(level,count) in rows.items():
            if j>=FLOWERS[level]:
                continue
            x,y=coords[day]
            rng=random.Random(f"patch/{day}/{j}")
            neighbours=[p for other,p in coords.items() if other!=day and math.dist((x,y),p)<40]
            nearby = [(xx, yy, radius) for xx, yy, radius in occupied
                      if abs(xx-x)<40 and abs(yy-y)<40]
            positions=[]
            for _ in range(180):
                angle=rng.uniform(0,math.tau)
                rad=rng.uniform(.2,2.0) if j==0 else rng.uniform(4,13)
                pos=(x+rad*math.cos(angle),y+rad*math.sin(angle))
                if any(math.dist(pos,p)<rad for p in neighbours):
                    continue
                clearance=min((math.hypot(pos[0]-px,pos[1]-py)-pr for px,py,pr in nearby
                              if j or (px,py)!=(x,y)), default=8)
                positions.append((min(clearance,8)-.24*abs(rad-(1 if not j else 8)),pos))
            px,py=max(positions)[1] if positions else (x,y)
            kind=rng.randrange(12)
            if kind not in SEED_KINDS:
                # Reassign only retired flowers, without changing the placement RNG.
                kind = random.Random(f"palette/{day}/{j}").choice(SEED_KINDS)
            pose=rng.randrange(6)
            if kind in COMPANION_SPECIES and random.Random(f"meadow-form/{day}/{j}").random()<.32:
                kind = COMPANION_SPECIES[kind]
            if kind in (1, 2, 7) and random.Random(f"cornel/{day}/{j}").random()<.28:
                kind = 15
            if kind in (5, 8) and random.Random(f"peony/{day}/{j}").random()<.24:
                kind = 16
            if kind == 8:
                kind = random.Random(f"replacement/{day}/{j}").choice((0, 3, 4, 12, 14, 16))
            gid,motion,species=shape((kind,pose))
            scale=rng.uniform(.62,.83)
            occupied.append((px,py,4.6*scale))
            g=ET.Element(SVG+"g",{"class":"bloom","data-day":day,"data-species":species,
                "transform":f"translate({px:.3f} {py:.3f}) scale({scale:.3f})"})
            ET.SubElement(g,SVG+"title").text=f"{day} · {count} contribution{'s' if count!=1 else ''} · {species}"
            wind=ET.SubElement(g,SVG+"g",{"class":"wind"})
            ET.SubElement(wind,SVG+"animateTransform",dict(motion.attrib,begin=f"{-((px/115+py/490+rng.uniform(-.45,.45))%11.4):.2f}s"))
            ET.SubElement(wind,SVG+"use",href="#"+gid)
            ET.SubElement(g,SVG+"use",{"class":"still-plant","href":"#"+gid})
            stems.append((py+scale*float(motion.get("values").split(";")[0].split()[2]),g))

    months = root.findall(SVG+"text[@y='377']")
    insert = list(root).index(months[0])
    month_style = months[0].attrib.copy()
    for month in months:
        root.remove(month)
    labels = []
    for day,_,_ in days:
        if day.day==1:
            label = ET.Element(SVG+"text",month_style.copy())
            label.set("x",f"{anchors[(day-start).days//7]:.2f}")
            label.text = calendar.month_abbr[day.month]
            labels.append(label)
    plants = [p for _,p in sorted(stems,key=lambda item:item[0])]
    group_by_day(plants, previous, shape)
    root[insert:insert] = plants + labels
    footer = root[-1]
    texts = footer.findall(SVG+"text")
    texts[0].text = f"{sum(count for _,_,count in days)} contributions"
    texts[1].text = f"{days[0][0]:%d %b %Y} – {days[-1][0]:%d %b %Y}"
    zero = footer.findall(SVG+"g")[0]
    del zero[:]
    ET.SubElement(zero,SVG+"text",{"text-anchor":"middle","y":"5","font-size":"13"}).text = "0"
    # Use the same species across the legend so its only changing cue is density.
    for group,n in zip(footer.findall(SVG+"g")[1:],FLOWERS[1:]):
        for child in list(group):
            group.remove(child)
        offsets={1:[(0,-1)],2:[(-5,0),(5,-2)],3:[(-6,1),(0,-5),(6,2)],
                 5:[(-8,-1),(-4,4),(0,-6),(5,3),(8,-2)]}[n]
        for x,y in offsets:
            ET.SubElement(group,SVG+"use",href="#"+shape((6,2))[0],transform=f"translate({x} {y}) scale(.39)")
    root.find(SVG+"desc").text = ("Open grass marks quiet days. One, two, three or five flowers mark "
                                 "increasing daily activity. Each day has one species from a palette of eight.")
    # Export only the daily specimens, legend glyphs and petal motifs they reference.
    keep = {u.get("href") for node in [*plants, footer] for u in node.iter(SVG+"use")}
    for glyph in list(library):
        if "#"+glyph.get("id") in keep:
            keep.update(u.get("href") for u in glyph.iter(SVG+"use"))
    for glyph in list(library):
        if "#"+glyph.get("id") not in keep:
            library.remove(glyph)
    share_flower_shapes(library)
    data = ET.tostring(root, encoding="utf-8")
    if data != output.read_bytes():
        tmp = output.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(output)


if __name__=="__main__":
    refresh(read_public_calendar())
