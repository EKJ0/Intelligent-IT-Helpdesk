"""Run with Python 3 to regenerate 01_use_case.svg."""
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

RX, RY = 140, 25          # half width and half height of a use case
LEFT, MID, RIGHT = 390, 730, 1070
TOP, STEP = 185, 64

# id: (name, column, row, smart)
cases = {
    "17": ("Sign in", MID, -.9, False),
    "04": ("Track own tickets", LEFT, 0, False),
    "12": ("Confirm or reject solution", LEFT, 1, False),
    "01": ("Submit support request", LEFT, 2.5, False),
    "20": ("Get article recommendation", LEFT, 4.4, True),
    "26": ("Export own data", LEFT, 9.3, False),
    "02": ("Correct request form", MID, 1.9, False),
    "03": ("Receive ticket confirmation", MID, 3.1, False),
    "18": ("Get category suggestion", MID, 4.4, True),
    "05": ("Filter tickets", RIGHT, 0, False),
    "07": ("Prioritise ticket", RIGHT, 1, False),
    "08": ("Assign ticket", RIGHT, 2, False),
    "06": ("Classify ticket", RIGHT, 3.4, False),
    "19": ("Review AI suggestion", RIGHT, 4.8, True),
    "09": ("Work on ticket", RIGHT, 6, False),
    "11": ("Resolve ticket", RIGHT, 7, False),
    "10": ("Request more information", RIGHT, 8, False),
    "13": ("Maintain categories and priority rules", RIGHT, 9.3, False),
    "14": ("Maintain technician records", RIGHT, 10.2, False),
    "15": ("View ticket volume report", RIGHT, 11.1, False),
    "16": ("View service quality report", RIGHT, 12, False),
    "21": ("View monitoring dashboard", RIGHT, 12.9, True),
    "22": ("Receive AI alarm", RIGHT, 13.8, True),
    "23": ("Approve AI recovery", RIGHT, 14.7, True),
    "24": ("Decide on learning update", RIGHT, 15.6, True),
    "25": ("Approve high-stakes action", RIGHT, 16.5, True),
    "27": ("Maintain knowledge base", RIGHT, 17.4, True),
    "28": ("Verify audit log", RIGHT, 18.3, True),
}
# name: (x, y, label lines, use cases joined by a straight line)
actors = {
    "R": (120, TOP+2*STEP, ["University", "student / staff"], "04 12 01 20"),
    "AI": (130, TOP+6.4*STEP, ["AI model", "(all-MiniLM-L6-v2)"], "20 18"),
    "A": (1370, TOP+2.2*STEP, ["Helpdesk agent"], "05 07 08 06 19"),
    "T": (1370, TOP+7*STEP, ["Support technician"], "09 11 10"),
    "IT": (1550, TOP+4.6*STEP, ["IT technician"], ""),
    "M": (1370, TOP+15.7*STEP, ["Administrator"], "13 14 15 16 21 22 23 24 25 27 28"),
}
relations = [("01", "03", "include"), ("02", "01", "extend"), ("20", "01", "extend"),
             ("18", "06", "extend"), ("19", "18", "extend")]


def centre(key):
    _, x, row, _ = cases[key]
    return x, TOP+row*STEP


def edge(key, tx, ty):
    """Point where the line towards (tx, ty) leaves the use case ellipse."""
    x, y = centre(key)
    dx, dy = tx-x, ty-y
    k = 1/((dx/RX)**2+(dy/RY)**2)**.5
    return x+dx*k, y+dy*k


def build():
    out = []

    def path(d, extra=""):
        out.append(f'<path d="{d}" fill="none" stroke="#35637b" stroke-width="1.5" {extra}/>')

    def text(x, y, value, size=15, weight=400, extra=""):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" {extra}>'
                   f'{escape(value)}</text>')

    bottom = TOP+19.1*STEP
    text(800, 36, "HelpWise AI: use case diagram", 24, 700)
    out.append(f'<rect x="235" y="60" width="990" height="{bottom-60}" rx="6" '
               'fill="#ffffff" stroke="#19334a" stroke-width="2"/>')
    text(250, 86, "HelpWise AI", 17, 700, 'text-anchor="start"')

    for name, (ax, ay, _, joined) in actors.items():
        side = 1 if ax < 700 else -1
        for key in joined.split():
            x, y = centre(key)
            x -= side*RX
            path(f"M{ax+side*24} {ay} L{x:.1f} {y:.1f}")
    # Lines that would cross other use cases are routed around them.
    rx, ry = actors["R"][:2]
    sx, sy = centre("17")
    path(f"M{rx} {ry-42} V{sy} H{sx-RX}")
    path(f"M{rx-50} {ry} H40 V{centre('10')[1]} H{RIGHT-RX}")
    path(f"M{rx-50} {ry} H40 V{centre('26')[1]} H{LEFT-RX}")
    path(f"M{rx-50} {ry} H{rx-24}")
    ix, iy = actors["IT"][:2]
    path(f"M{ix} {iy-42} V{sy+7} H{sx+RX-5}")
    mx, my = actors["M"][:2]
    path(f"M{mx+24} {my} H1610 V{sy-7} H{sx+RX-5}")
    for name in "AT":
        x, y = actors[name][:2]
        path(f"M{x+24} {y} L{ix-(34 if y < iy else 58)} {iy+(-14 if y < iy else 48)}", 'marker-end="url(#parent)"')

    for a, b, kind in relations:
        x1, y1 = edge(a, *centre(b))
        x2, y2 = edge(b, *centre(a))
        path(f"M{x1:.1f} {y1:.1f} L{x2:.1f} {y2:.1f}",
             'stroke-dasharray="7 5" marker-end="url(#open)"')
        vertical = abs(x1-x2) < 5
        text((x1+x2)/2+(42 if vertical else 0), (y1+y2)/2+(4 if vertical else -9),
             f"«{kind}»", 13)

    # UC-19 also extends UC-20. The line runs below UC-18.
    x1, y1 = edge("19", MID, centre("19")[1]+60)
    x2, y2 = edge("20", MID, centre("19")[1]+60)
    path(f"M{x1:.1f} {y1:.1f} L{MID} {centre('19')[1]+45} L{x2:.1f} {y2:.1f}",
         'stroke-dasharray="7 5" marker-end="url(#open)"')
    text(MID, centre("19")[1]+64, "«extend»", 13)

    for key, (name, _, _, smart) in cases.items():
        x, y = centre(key)
        fill, line = ("#d1fae5", "#2e8b57") if smart else ("#dbeafe", "#2563a8")
        out.append(f'<ellipse cx="{x}" cy="{y}" rx="{RX}" ry="{RY}" fill="{fill}" stroke="{line}" '
                   'stroke-width="1.5"/>')
        text(x, y-3, f"UC-{key}", 12, 700)
        text(x, y+13, name, 13)

    for ax, ay, lines, _ in actors.values():
        out.append(f'<circle cx="{ax}" cy="{ay-28}" r="10" fill="#ffffff" stroke="#19334a" stroke-width="2"/>')
        out.append(f'<path d="M{ax} {ay-18} V{ay+6} M{ax-18} {ay-8} H{ax+18} M{ax} {ay+6} l-14 20 '
                   f'M{ax} {ay+6} l14 20" fill="none" stroke="#19334a" stroke-width="2"/>')
        for i, line in enumerate(lines):
            text(ax, ay+45+18*i, line, 15, 700)

    ky = bottom+32
    out.append(f'<ellipse cx="270" cy="{ky-5}" rx="22" ry="10" fill="#dbeafe" stroke="#2563a8"/>')
    text(300, ky, "conventional system", 14, 400, 'text-anchor="start"')
    out.append(f'<ellipse cx="490" cy="{ky-5}" rx="22" ry="10" fill="#d1fae5" stroke="#2e8b57"/>')
    text(520, ky, "added by the smart system", 14, 400, 'text-anchor="start"')
    text(740, ky, "Hollow arrow: generalisation (both staff roles are IT technicians)", 14, 400,
         'text-anchor="start"')
    height = ky+25
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1640" height="{height}" viewBox="0 0 1640 {height}"
 font-family="Arial, sans-serif" fill="#19334a" text-anchor="middle">
<title>HelpWise AI use case diagram</title>
<defs>
<marker id="open" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto">
<path d="M1 1 L10 6 L1 11" fill="none" stroke="#35637b" stroke-width="1.5"/></marker>
<marker id="parent" markerWidth="16" markerHeight="16" refX="13" refY="7" orient="auto">
<path d="M1 1 L13 7 L1 13 Z" fill="#ffffff" stroke="#35637b" stroke-width="1.2"/></marker>
</defs>
<rect width="100%" height="100%" fill="#f8fbfd"/>
""" + "\n".join(out) + "\n</svg>\n"


if __name__ == "__main__":
    svg = build()
    ET.fromstring(svg)
    Path(__file__).with_name("01_use_case.svg").write_text(svg, encoding="utf-8")
    print(f"Wrote 01_use_case.svg with {len(cases)} use cases.")
