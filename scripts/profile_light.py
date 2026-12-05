"""Publish the two README images in Changchun's current solar light."""
import calendar
import json
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
OUTPUT = ASSETS / "local-light"
ZONE = ZoneInfo("Asia/Shanghai")
LAT = math.radians(43.82)
LON = 125.32
HALF_WINDOW = timedelta(minutes=6)
PHASES = ("dawn", "day", "evening", "dusk", "night")
SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", SVG[1:-1])
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def elevation(instant):
    """NOAA fractional-year approximation. Longitude east is positive."""
    utc = instant.astimezone(timezone.utc)
    minutes = utc.hour * 60 + utc.minute + (utc.second + utc.microsecond / 1e6) / 60
    gamma = math.tau * (utc.timetuple().tm_yday - 1 + minutes / 1440 - .5) / (365 + calendar.isleap(utc.year))
    c, s = math.cos, math.sin
    eq = 229.18 * (.000075 + .001868*c(gamma) - .032077*s(gamma) - .014615*c(2*gamma) - .040849*s(2*gamma))
    decl = (.006918 - .399912*c(gamma) + .070257*s(gamma) - .006758*c(2*gamma)
            + .000907*s(2*gamma) - .002697*c(3*gamma) + .00148*s(3*gamma))
    hour = math.radians(((minutes + eq + 4*LON) % 1440) / 4 - 180)
    return math.degrees(math.asin(s(LAT)*s(decl) + c(LAT)*c(decl)*c(hour)))


@dataclass(frozen=True)
class Light:
    source: str
    target: str
    elapsed: int = 0


def local_light(now):
    midnight = datetime.combine(now.astimezone(ZONE).date(), time.min, ZONE)
    previous = "night"
    for phase, height, rising in zip(PHASES, (-6, -.833, 6, -.833, -6), (True, True, False, False, False)):
        lo = midnight if rising else midnight + timedelta(hours=12)
        hi = lo + timedelta(hours=12)
        while hi - lo > timedelta(seconds=.25):
            mid = lo + (hi-lo)/2
            if (elevation(mid) < height) == rising:
                lo = mid
            else:
                hi = mid
        start, end = hi - HALF_WINDOW, hi + HALF_WINDOW
        if now < start:
            return Light(previous, previous)
        if now < end:
            return Light(previous, phase, int((now-start).total_seconds()))
        previous = phase
    return Light(previous, previous)


def interpolated(a, b, fraction):
    color = a.startswith("rgb(")
    a_values = [float(n) for n in re.findall(r"[\d.]+", a)]
    b_values = [float(n) for n in re.findall(r"[\d.]+", b)]
    values = [x + (y-x)*fraction for x,y in zip(a_values,b_values)]
    if color:
        return "rgb(" + ",".join(str(round(n)) for n in values) + ")"
    return " ".join(f"{n:.5f}" for n in values)


def render(path, light, palettes):
    root = ET.parse(path).getroot()
    overlay = ET.parse(HERE / f"{path.stem}-light.svg").getroot()
    before, after = palettes[light.source], palettes[light.target]
    root.set("data-light", light.target if light.source == light.target else f"{light.source}-to-{light.target}")
    duration = int(2 * HALF_WINDOW.total_seconds())

    def set_light(node, attr, a, b):
        a,b = str(a),str(b)
        if a == b:
            node.set(attr, a)
            return
        t = light.elapsed / duration
        node.set(attr, interpolated(a, b, t*t*(3-2*t)))
        # Continue the remaining part of the preview's smoothstep in a native
        # SVG image. A fresh load starts at the most recently published sample.
        ET.SubElement(node, SVG+"animate", {
            "attributeName":attr, "values":f"{a};{b}", "dur":f"{duration}s",
            "begin":f"-{light.elapsed}s", "calcMode":"spline", "keyTimes":"0;1",
            "keySplines":".333333 0 .666667 1", "fill":"freeze",
        })

    grade = overlay.find(".//"+SVG+"linearGradient")
    for stop, key in zip(grade, ("top","horizon")):
        set_light(stop, "stop-color", before[key], after[key])
    haze = overlay.find(".//"+SVG+"radialGradient")
    set_light(haze, "cx", before["center"]/.54, after["center"]/.54)
    for stop, scale in zip(list(haze.findall(SVG+"stop")), (1,.41,0)):
        set_light(stop, "stop-color", before["glow"], after["glow"])
        set_light(stop, "stop-opacity", before["strength"]*scale, after["strength"]*scale)
    transfer = overlay.find(".//"+SVG+"feComponentTransfer")
    for i, channel in enumerate(transfer):
        set_light(channel, "tableValues", before["curves"][i], after["curves"][i])
    for i, stars in enumerate(overlay.findall(SVG+"g")):
        set_light(stars, "opacity", before["stars"][i], after["stars"][i])

    # Calendar labels and legend sit above the pigment group, as in the preview.
    pigment = ET.Element(SVG+"g", {"filter":"url(#paint-tone)"})
    for item in list(root):
        if item.tag == SVG+"text" and item.get("y") == "377":
            break
        if item.tag not in (SVG+"defs", SVG+"title", SVG+"desc", SVG+"style"):
            root.remove(item)
            pigment.append(item)
    months = root.findall(SVG+"text[@y='377']")
    index = list(root).index(months[0]) if months else len(root)
    root.insert(index,pigment)
    root.insert(index+1,overlay)
    if months:
        for month in months:
            set_light(month, "fill", before["month"], after["month"])
            set_light(month, "stroke", before["stroke"], after["stroke"])
        set_light(root.find(SVG+"rect[@y='400']"), "fill", before["paper"], after["paper"])
        set_light(root[-1], "fill", before["ink"], after["ink"])
    return ET.tostring(root, encoding="utf-8")


def main():
    palettes = json.loads((HERE/"light-palettes.json").read_text())
    light = local_light(datetime.now(timezone.utc))
    OUTPUT.mkdir(exist_ok=True)
    for name in ("tian-shan.svg", "wildflower-calendar.svg"):
        data = render(ASSETS/name, light, palettes)
        output = OUTPUT/name
        if not output.exists() or data != output.read_bytes():
            tmp = output.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(output)
    print(f"Changchun light: {light.source} → {light.target}")


if __name__ == "__main__":
    main()
