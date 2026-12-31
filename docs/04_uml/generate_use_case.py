"""Render actor associations grouped by primary role. Run with Python 3."""
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

cases = {
    1: "Submit support request",
    2: "Correct request form",
    3: "Receive ticket confirmation",
    4: "Track own tickets",
    5: "Filter tickets",
    6: "Classify ticket",
    7: "Prioritise ticket",
    8: "Assign ticket",
    9: "Work on ticket",
    10: "Request more information",
    11: "Resolve ticket",
    12: "Confirm or reject solution",
    13: "Maintain categories and priority rules",
    14: "Maintain technician records",
    15: "View ticket volume report",
    16: "View service quality report",
    17: "Sign in",
    18: "Derive article category",
    19: "Review AI suggestion",
    20: "Get article recommendation",
    21: "View monitoring dashboard",
    22: "Receive AI alarm",
    23: "Approve AI recovery",
    24: "Apply incident feedback",
    25: "Approve high-stakes action",
    26: "Export own data",
    27: "Maintain knowledge base",
    28: "Verify audit log",
}
# A right-side actor joins a shared use case.
groups = [
    ("Any account holder", [17, 26], {}),
    ("Form submitter", [1, 2, 3], {}),
    ("Requester", [4, 12, 20, 18, 24], {}),
    ("Helpdesk agent", [5, 6, 7, 8, 19], {19: "Requester"}),
    ("Support technician", [9, 10, 11], {10: "Requester"}),
    ("Administrator", [13, 14, 15, 16, 21, 22, 23, 25, 27, 28],
     {25: "Agent or assigned technician"}),
]


def render():
    assert sorted(i for _, ids, _ in groups for i in ids) == list(range(1, 29))
    height = 28 * 62 + len(groups) * 50 + 100
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="{height}" '
             f'viewBox="0 0 1060 {height}" font-family="Arial,sans-serif" text-anchor="middle" fill="#183550">',
             '<title>HelpWise use cases by actor</title>',
             '<rect width="100%" height="100%" fill="#fafcfe"/>',
             f'<rect x="292" y="15" width="476" height="{height-30}" fill="white" stroke="#345570"/>',
             '<text x="530" y="48" font-weight="bold" font-size="22">HelpWise</text>',
             '<text x="530" y="76" font-size="15">Blue · desk and access     Green · assistance and controls</text>']

    def actor(x, y, name):
        parts.append(f'<circle cx="{x}" cy="{y-26}" r="10" fill="white" stroke="#183550"/>')
        parts.append(f'<path d="M{x} {y-16}v27 l-15 18 m15 -18 l15 18 M{x-20} {y-5}h40" '
                     'fill="none" stroke="#183550" stroke-width="2"/>')
        parts.append(f'<text x="{x}" y="{y+49}" font-size="16">{escape(name)}</text>')

    y = 120
    for role, ids, others in groups:
        mid = y + (len(ids)-1)*31
        actor(140, mid, role)
        for i in ids:
            parts.append(f'<path d="M160 {mid-5} L320 {y}" stroke="#587589"/>')
            color = "#dceefd" if i <= 17 or i == 26 else "#cff6e8"
            parts.append(f'<ellipse cx="530" cy="{y}" rx="210" ry="27" fill="{color}" stroke="#356575"/>')
            parts.append(f'<text x="530" y="{y+5}" font-size="16">UC-{i:02}   {escape(cases[i])}</text>')
            if i in others:
                actor(910, y, others[i])
                parts.append(f'<path d="M740 {y} H890" stroke="#587589"/>')
            y += 62
        y += 50
    svg = "\n".join(parts + ["</svg>"]) + "\n"
    ET.fromstring(svg)
    Path(__file__).with_name("01_use_case.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    render()
