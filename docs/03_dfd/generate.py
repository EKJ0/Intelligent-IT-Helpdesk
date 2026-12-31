"""Run with Python 3 to check the flow model and regenerate all SVGs."""
from pathlib import Path
from textwrap import wrap
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

nodes = {
    "R": "Requester", "A": "Helpdesk agent", "T": "Support technician",
    "M": "Administrator", "U": "Any account holder",
    "D6": "Signals and feedback", "D7": "Reviews and actions", "D8": "Article catalogue",
    "D9": "Monitoring records", "D10": "Settings", "D11": "Decision audit",
    "D12": "Accounts and exports", "D1": "Tickets", "D2": "Requesters",
    "D3": "Category and priority rules", "D4": "Technicians", "D5": "History and outbox",
}
titles = {
    "4": "Recommend and review articles",
    "5": "Monitor and govern service",
    "0": "HelpWise IT helpdesk",
    "1": "Authenticate and register tickets",
    "2": "Classify, assign and handle tickets",
    "3": "Resolve, collect feedback and report",
}
# Each row gives process name, inputs by source and outputs by destination.
rows = {
    "1.1": ("Manage local sessions",
            {"U": "Credentials or sign-out", "D12": "Account and session version"},
            {"U": "Session, token or error", "D12": "Failure count or session version"}),
    "1.2": ("Validate request and match contact",
            {"R": "Support form", "D2": "Contact by email"},
            {"R": "Privacy notice and field errors", "D2": "New or updated contact"}),
    "1.3": ("Register and confirm ticket",
            {"D8": "Approved articles", "D6": "Owner incident exclusions"},
            {"D1": "Open ticket and queue", "R": "Ticket ID and optional rule article",
             "D5": "Creation and confirmation notice", "D6": "Submission signal and optional recommendation"}),
    "1.4": ("Show own tickets",
            {"R": "Session and ticket filter", "D1": "Ticket and owner records",
             "D5": "Requester-visible comments", "D7": "Review status or question"},
            {"R": "Own tickets or access error"}),
    "2.1": ("Filter and classify tickets",
            {"A": "Filters and category choice", "D1": "Ticket queue and details",
             "D3": "Category list"},
            {"A": "Matches, oldest case, categories or error"}),
    "2.2": ("Set priority and due time",
            {"A": "Urgency and impact", "D3": "Priority and response rules"},
            {"D1": "Category, priority and due time", "A": "Priority result or error", "D5": "Classification event"}),
    "2.3": ("Rank candidates and assign",
            {"D1": "Classified queue and workloads", "D4": "Skills and availability",
             "A": "Technician choice"},
            {"D5": "Assignment and notice", "A": "Ranked cases and candidates", "D1": "Timed assignment and status",
             "T": "Assignment notice"}),
    "2.4": ("Check assignment and record work",
            {"D1": "Assigned cases and owners", "D5": "Work history and replies", "T": "Case selection and work note"},
            {"T": "Case details or access error", "D1": "In progress status",
             "D5": "Timed note and status change"}),
    "2.5": ("Exchange questions and replies",
            {"T": "Question", "D1": "Assignment and requester contact",
             "R": "Reply and optional attachment"},
            {"R": "Question notice", "T": "Reply and attachment",
             "D1": "Waiting for reply status", "D5": "Question, reply, file and notices"}),
    "2.6": ("Maintain reference data",
            {"M": "Category, rule and staff edits", "D3": "Current categories and rules",
             "D4": "Technician records"},
            {"M": "Change receipt or error", "D3": "Validated categories and rules",
             "D4": "Validated technician details"}),
    "3.1": ("Validate and record resolution",
            {"T": "Cause and solution steps", "D1": "Assigned case and contact"},
            {"D1": "Timed resolution and status", "D5": "Resolution and notice", "T": "Resolution result",
             "R": "Solution and confirmation request"}),
    "3.2": ("Check feedback and close or reopen",
            {"R": "Outcome and comment", "D1": "Owner, status and technician"},
            {"D1": "Closed or open status", "D5": "Transition and notice", "D6": "Resolution outcome signal",
             "R": "Closure receipt or feedback error", "T": "Reopen notice and comment"}),
    "3.3": ("Calculate service reports",
            {"M": "Period and optional filters", "D1": "Cases, categories, staff and times",
             "D5": "Reopening events"},
            {"M": "Volume and quality reports or date error"}),
    "4.1": ("Record demo request",
            {"R": "Description and optional earlier ID", "D1": "Earlier owner ticket", "D6": "Incident key"},
            {"D1": "Escalated demo ticket", "D7": "Pending review", "D6": "Demo submission signal", "R": "Input error"}),
    "4.2": ("Assess and release or hold",
            {"D6": "Failures and human requests", "D8": "Approved versions", "D10": "Pause flag",
             "D3": "Category by name", "D1": "Current ticket", "D7": "Pending state"},
            {"R": "Ticket ID and article or hold notice", "D1": "Suggestion status and category link",
             "D6": "Issued recommendation", "D7": "Reasons or review removal",
             "D9": "Prediction and timing", "D11": "Decision event"}),
    "4.3": ("Review or hand over",
            {"A": "Review choice and reason", "R": "Answer", "D7": "Review and question",
             "D3": "Category by name", "D1": "Ticket details", "D8": "Current approved versions", "D6": "Excluded articles"},
            {"A": "Proposal and result", "R": "Question, article or handoff", "D1": "Suggestion or desk ticket",
             "D2": "Handoff contact", "D5": "Handoff history", "D7": "Decision and review state",
             "D6": "Human recommendation", "D11": "Review event"}),
    "4.4": ("Record article feedback",
            {"R": "Article outcome or human request", "D8": "Article title", "D1": "Owner and ticket state",
             "D6": "Recommendation and prior answer", "D7": "Review state"},
            {"R": "Next action or error", "D1": "Updated ticket", "D2": "Handoff contact",
             "D5": "Feedback or handoff history", "D6": "Answer and signal", "D7": "Review withdrawal", "D11": "Contest event"}),
    "5.1": ("Measure and handle alarms",
            {"M": "Cycle choice or alert action", "D9": "Predictions, labels and alerts", "D6": "Signals and outcomes",
             "D1": "Ticket counts and queues", "D7": "Pending work counts", "D10": "Current mode"},
            {"M": "Measures, balance and inbox", "D9": "Cycle, alerts and actions", "D10": "Pause flag", "D11": "Mode and alert events"}),
    "5.2": ("Check recovery",
            {"M": "Recovery reason", "D9": "Alert acknowledgements", "D8": "Approved versions", "D10": "Pause flag"},
            {"M": "Recovery result", "D9": "Check cycle, attempt and alert state", "D10": "Checked mode", "D11": "Recovery evidence"}),
    "5.3": ("Decide protected action",
            {"A": "Action and reason", "T": "Assigned action and reason", "M": "Decision and reason",
             "D7": "Pending request", "D1": "Ticket and owner", "D12": "Lock state"},
            {"M": "Requests and result", "A": "Request status", "T": "Request status", "D7": "Request and decision",
             "D6": "Cleared comment and incident key", "D1": "Erased text", "D5": "Action event and redactions", "D12": "Unlocked account"}),
    "5.4": ("Export own data",
            {"U": "Export request", "D12": "Account and limit history", "D1": "Own tickets", "D5": "Visible history",
             "D6": "Own feedback", "D9": "Decision data", "D7": "Review state and decisions", "D8": "Article titles",
             "D2": "Contact", "D3": "Category names", "D4": "Technician profile and skills"},
            {"U": "Own JSON or refusal", "D12": "Export log", "D11": "Completed export event"}),
    "5.5": ("Maintain articles",
            {"M": "Article edits or rebuild request", "D8": "Version and approval"},
            {"M": "Catalogue or change result", "D8": "Versioned article", "D11": "Edit event"}),
    "5.6": ("Verify audit chain",
            {"M": "Optional checkpoint", "D11": "Ordered records", "D7": "Linked decisions"},
            {"M": "Verification result and checkpoint"}),
}
# Internal flows connect adjacent processes in a child only.
links = {"4.1": "Ticket ID and redacted text", "1.2": "Validated form and contact",
         "2.1": "Selected case, creation time and category"}

def aggregate(keys, external_only=False):
    sides = ({}, {})
    for key in keys:
        for side, flows in zip(sides, rows[key][1:]):
            for node, label in flows.items():
                if not (external_only and node.startswith("D")):
                    side.setdefault(node, []).append(label)
    return tuple({n: " / ".join(values) for n, values in side.items()} for side in sides)


groups = {p: [k for k in rows if k.startswith(p + ".")] for p in "12345"}
parents = {p: (titles[p], *aggregate(keys)) for p, keys in groups.items()}
context = {"0": (titles["0"], *aggregate(rows, True))}


def boundary(model, external_only=False):
    return sorted((i, n, part) for _, *sides in model.values()
                  for i, side in enumerate(sides) for n, label in side.items()
                  if not (external_only and n.startswith("D"))
                  for part in label.split(" / "))


def check():
    assert set(rows) == {key for keys in groups.values() for key in keys}
    for p, keys in groups.items():
        assert keys == [f"{p}.{i}" for i in range(1, len(keys) + 1)]
    assert boundary(context) == boundary(parents, True)
    for p, keys in groups.items():
        assert boundary({p: parents[p]}) == boundary({k: rows[k] for k in keys})
    for key, (_, ins, outs) in rows.items():
        assert ins and outs and set(ins) | set(outs) <= nodes.keys()
        assert all(x.strip() for x in [*ins.values(), *outs.values()])
    for store in nodes:
        assert all(any(n == store and i == side for i, n, _ in boundary(rows))
                   for side in (0, 1))
    for key, flow in links.items():
        assert flow.strip()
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
                lines = wrap(value, 37)
                side.append((n, lines, max(92, 20*len(lines)+70)))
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
    print("Balanced boundaries, paired reads and writes, named flows and seven valid SVGs.")
