"""Run with Python 3 to check the flow model and regenerate all five SVGs."""
from pathlib import Path
from textwrap import wrap
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

nodes = {
    "R": "Requester", "A": "Helpdesk agent", "T": "Support technician",
    "M": "IT manager", "D1": "Tickets", "D2": "Requesters",
    "D3": "Category and priority rules", "D4": "Technicians", "D5": "History",
}
titles = {
    "0": "HelpWise IT helpdesk",
    "1": "Authenticate and register tickets",
    "2": "Classify, assign and handle tickets",
    "3": "Resolve, collect feedback and report",
}
# Each row gives process name, inputs by source and outputs by destination.
rows = {
    "1.1": ("Verify requester identity",
            {"R": "University sign-in assertion"},
            {"R": "Session or sign-in error"}),
    "1.2": ("Validate request and match contact",
            {"R": "Support form", "D2": "Contact by email"},
            {"R": "Privacy notice and field errors", "D2": "New or updated contact"}),
    "1.3": ("Register and confirm ticket",
            {"D1": "Last ticket ID"},
            {"D1": "New open ticket", "R": "Registration confirmation"}),
    "1.4": ("Show own tickets",
            {"R": "Session and ticket filter", "D1": "Ticket and owner records",
             "D5": "Requester-visible comments"},
            {"R": "Own tickets or access error"}),
    "2.1": ("Filter and classify tickets",
            {"A": "Filters and category choice", "D1": "Ticket queue and details",
             "D3": "Category list"},
            {"A": "Matches, oldest case, categories or error"}),
    "2.2": ("Set priority and due time",
            {"A": "Urgency and impact", "D3": "Priority and response rules"},
            {"D1": "Category, priority and due time", "A": "Rule error"}),
    "2.3": ("Rank candidates and assign",
            {"D1": "Classified queue and workloads", "D4": "Skills and availability",
             "A": "Technician choice"},
            {"A": "Ranked cases and candidates", "D1": "Timed assignment and status",
             "T": "Assignment notice"}),
    "2.4": ("Check assignment and record work",
            {"D1": "Assigned cases and owners", "T": "Case selection and work note"},
            {"T": "Case details or access error", "D1": "In progress status",
             "D5": "Timed note and status change"}),
    "2.5": ("Exchange questions and replies",
            {"T": "Question", "D1": "Assignment and requester contact",
             "R": "Reply and optional attachment"},
            {"R": "Question notice", "T": "Reply and attachment",
             "D1": "Waiting for reply status", "D5": "Question, reply, file and status change"}),
    "2.6": ("Maintain reference data",
            {"M": "Category, rule and staff edits", "D3": "Current categories and rules",
             "D4": "Technician records"},
            {"M": "Change receipt or error", "D3": "Validated categories and rules",
             "D4": "Validated technician details"}),
    "3.1": ("Validate and record resolution",
            {"T": "Cause and solution steps", "D1": "Assigned case and contact"},
            {"D1": "Timed resolution and status", "T": "Resolution error",
             "R": "Solution and confirmation request"}),
    "3.2": ("Check feedback and close or reopen",
            {"R": "Outcome and comment", "D1": "Owner, status and technician"},
            {"D1": "Closed or open status", "D5": "Feedback and timed status transition",
             "R": "Closure receipt or feedback error", "T": "Reopen notice and comment"}),
    "3.3": ("Calculate service reports",
            {"M": "Period and optional filters", "D1": "Cases, categories, staff and times",
             "D5": "Reopening events"},
            {"M": "Volume and quality reports or date error"}),
}
# Internal flows connect adjacent processes in a child only.
links = {"1.1": "Verified identity", "1.2": "Validated form and contact",
         "2.1": "Selected case, creation time and category"}

def aggregate(keys, external_only=False):
    sides = ({}, {})
    for key in keys:
        for side, flows in zip(sides, rows[key][1:]):
            for node, label in flows.items():
                if not (external_only and node.startswith("D")):
                    side.setdefault(node, []).append(label)
    return tuple({n: " / ".join(values) for n, values in side.items()} for side in sides)


groups = {p: [k for k in rows if k.startswith(p + ".")] for p in "123"}
parents = {p: (titles[p], *aggregate(keys)) for p, keys in groups.items()}
context = {"0": (titles["0"], *aggregate(rows, True))}


def boundary(model, external_only=False):
    return sorted((i, n, part) for _, *sides in model.values()
                  for i, side in enumerate(sides) for n, label in side.items()
                  if not (external_only and n.startswith("D"))
                  for part in label.split(" / "))


def check():
    assert boundary(context) == boundary(parents, True)
    for p, keys in groups.items():
        assert boundary({p: parents[p]}) == boundary({k: rows[k] for k in keys})
    for key, (_, ins, outs) in rows.items():
        assert ins and outs and set(ins) | set(outs) <= nodes.keys()
        assert all(x.strip() for x in [*ins.values(), *outs.values()])
    for store in nodes:
        assert all(any(n == store and i == side for i, n, _ in boundary(rows))
                   for side in (0, 1))
    for key in links:
        p, index = key.split(".")
        assert groups[p][int(index)] == f"{p}.{int(index)+1}"


def render(filename, heading, model):
    items = []
    add = items.append

    def label(x, y, lines, size=16, color="#19334a", bold=400):
        for i, line in enumerate(lines):
            cy = y + (i - (len(lines)-1)/2)*20 + size*.34
            add(f'<text x="{x}" y="{cy}" font-size="{size}" fill="{color}" '
                f'font-weight="{bold}">{escape(line)}</text>')

    def arrow(x, y, end):
        add(f'<path d="M{x} {y} H{end}" stroke="#35637b" stroke-width="2" marker-end="url(#tip)"/>')

    label(750, 39, [heading], 26, bold=700)
    for x, title in [(320, "INPUTS"), (750, "PROCESS"), (1180, "OUTPUTS")]:
        label(x, 83, [title], 14, "#236d71", 700)
    y = 105
    for key, (name, ins, outs) in model.items():
        sides = []
        for flows in (ins, outs):
            side = []
            for n, value in flows.items():
                lines = wrap(value, 39)
                side.append((n, lines, max(92, 20*len(lines)+40)))
            sides.append(side)
        height = max(142, *(sum(r[2] for r in s) for s in sides))
        add(f'<rect x="635" y="{y}" width="230" height="{height}" rx="18" fill="#164264"/>')
        mid = y + height/2
        label(750, mid-40, [key + ".0" if key in parents else key], 19, "#8de2d3", 700)
        label(750, mid+12, wrap(name, 20), 18, "white", 700)
        for right, side in enumerate(sides):
            x = 1275 if right else 15
            a, b = (865, 1275) if right else (225, 635)
            top = y + (height-sum(r[2] for r in side))/2
            for n, lines, h in side:
                line_y = top+h/2+10*len(lines)
                cy = top+h/2+max(0, 10*len(lines)-24)
                if n.startswith("D"):
                    add(f'<path d="M{x} {cy-34} h210 v68 h-210 Z" fill="#fff4d9"/>')
                    add(f'<path d="M{x} {cy-34} h210 M{x} {cy+34} h210" stroke="#ae791d" stroke-width="2"/>')
                    label(x+105, cy, wrap(n+" "+nodes[n], 21), 16, "#754b00", 700)
                else:
                    add(f'<rect x="{x}" y="{cy-33}" width="210" height="66" fill="#ddf4ef" stroke="#398578"/>')
                    label(x+105, cy, [nodes[n]], 16, "#12564e", 700)
                arrow(a, line_y, b-4)
                label((a+b)/2, line_y-10*len(lines)-5, lines)
                top += h
        y += height
        if key in links:
            add(f'<path d="M750 {y} v57" stroke="#35637b" stroke-width="2" marker-end="url(#tip)"/>')
            label(956, y+30, [links[key]])
            y += 60
        else:
            y += 24
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="{y}" viewBox="0 0 1500 {y}"
 font-family="Arial, sans-serif" text-anchor="middle">
<title>{escape(heading)}</title>
<defs><marker id="tip" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
<path d="M0 0 L8 4 L0 8 Z" fill="#35637b"/></marker></defs>
<rect width="100%" height="100%" fill="#f8fbfd"/>
""" + "\n".join(items) + "</svg>\n"
    ET.fromstring(svg)
    Path(__file__).with_name(filename+".svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    check()
    render("01_context", "HelpWise  /  System context", context)
    render("02_level_0", "HelpWise  /  Level 0", parents)
    for p, keys in groups.items():
        render(f"0{int(p)+2}_child_{p}", p+".0  /  "+titles[p], {k: rows[k] for k in keys})
    print("Balanced boundaries, paired reads and writes, named flows and five valid SVGs.")
