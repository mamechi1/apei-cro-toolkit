#!/usr/bin/env python3
"""Build live-tests/data.json from a raw Asana get_tasks dump of the 2026 CRO APEI Board.

Usage: python3 build.py <asana_get_tasks.json> <out data.json> "<checked label>"
live-tests/index.html is static and loads data.json; only data.json changes on a refresh.

The JSON is the unmodified response of Asana get_tasks for project 1214706069876945 with
opt_fields name,completed,memberships.section.name,memberships.project.gid,
custom_fields.name,custom_fields.display_value,permalink_url
Every value on the page comes from Asana. Nothing is calculated or inferred except the
school / LP or PW / RH number, which are parsed from the task name when the field is blank.
"""
import json, re, sys, html

BOARD_GID = "1214706069876945"
# Board order, exact Asana section names. Backlog, Research, Done and Rejected are left off.
LANES = [
    ("Planning", "#64748b", "Scoped and scheduled, not built yet"),
    ("Production-CRO/UX", "#0ea5e9", "CRO / UX building the variation"),
    ("Production-Dev", "#6366f1", "Dev building the variation"),
    ("QA", "#a855f7", "Built, in QA or waiting on approval"),
    ("Ready To Go Live", "#14b8a6", "Approved, waiting to launch"),
    ("Live", "#2563eb", "Running now. Check with CRO before touching these pages"),
    ("Recommend Ending", "#d97706", "Recommended to end, awaiting the decision to stop"),
    ("Showcase", "#7c3aed", "Ended, results being written up"),
    ("Personalization", "#0891b2", "Running as an Optimizely personalization"),
    ("Winner (Needs Dev Cleanup)", "#16a34a", "Won. Dev hardcodes the winner and removes test code"),
    ("Losers (Dev Cleanup)", "#dc2626", "Did not win. Dev removes the variation code"),
]
LANE_NAMES = [l[0] for l in LANES]
SCHOOL_MAP = {"AMU": "AMU", "APU": "APU", "RAS": "RAS", "Hondros": "HON", "HON": "HON"}

def parse_name(name):
    parts = [p.strip() for p in name.split("|")]
    if parts and parts[0].upper() == "CRO":
        parts = parts[1:]
    school = SCHOOL_MAP.get(parts[0], None) if parts else None
    chan = parts[1] if len(parts) > 1 and parts[1] in ("LP", "PW") else None
    rh = None
    m = re.search(r"\(([^()]*)\)\s*$", name)
    if m:
        rh = m.group(1).strip()
    title = parts[2] if len(parts) > 2 else name
    where = parts[3] if len(parts) > 3 else ""
    where = re.sub(r"\s*\([^()]*\)\s*$", "", where).strip()
    return school, chan, rh, title, where

def fmt_date(v):
    if not v:
        return None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", v)
    if not m:
        return v
    mon = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][int(m.group(2)) - 1]
    return f"{mon} {int(m.group(3))}, {m.group(1)}"

def first_url(text):
    if not text:
        return None
    m = re.search(r"https?://\S+", text)
    return m.group(0).rstrip(").,;") if m else None

def build(tasks):
    tests = []
    for t in tasks:
        if t.get("completed"):
            continue
        sec = [m["section"]["name"] for m in t.get("memberships", [])
               if m.get("project", {}).get("gid") == BOARD_GID and m.get("section")]
        if not sec or sec[0] not in LANE_NAMES:
            continue
        cf = {c["name"]: c.get("display_value") for c in t.get("custom_fields", [])}
        school_n, chan, rh, title, where = parse_name(t["name"])
        school = SCHOOL_MAP.get(cf.get("School") or "", None) or school_n
        pres = cf.get("Post-Test Presentation")
        pres_url = first_url(pres)
        pres_label = "Post-Test Presentation"
        if pres and "HISTORICAL" in pres.upper():
            pres_label = "Presentation (historical, interim only)"
        links = []
        if cf.get("Optimizely Test Link"):
            links.append({"label": "Optimizely", "url": first_url(cf["Optimizely Test Link"])})
        if cf.get("Data Studio Report"):
            links.append({"label": "Data Studio Report", "url": first_url(cf["Data Studio Report"])})
        if pres_url:
            links.append({"label": pres_label, "url": pres_url})
        url = first_url(cf.get("Control Page URL"))
        tests.append({
            "gid": t["gid"],
            "lane": sec[0],
            "school": school or "",
            "channel": chan or "",
            "rh": rh or "",
            "title": title,
            "where": where,
            "taskName": t["name"],
            "live": fmt_date(cf.get("Live Date")),
            "end": fmt_date(cf.get("End Date")),
            "status": cf.get("Status") or "",
            "winner": cf.get("Winning Variation") or "",
            "device": cf.get("Device") or "",
            "metric": cf.get("Primary Metric") or "",
            "build": cf.get("Build Location") or "",
            "hypothesis": cf.get("Hypothesis") or "",
            "urls": [url] if url else [],
            "asana": t["permalink_url"],
            "links": [l for l in links if l["url"]],
        })
    order = {n: i for i, n in enumerate(LANE_NAMES)}
    tests.sort(key=lambda x: (order[x["lane"]], x["school"], x["title"]))
    return tests

def main():
    src, out, checked = sys.argv[1], sys.argv[2], sys.argv[3]
    raw = json.load(open(src))
    tasks = raw["data"] if isinstance(raw, dict) else raw
    if isinstance(raw, dict) and raw.get("next_page"):
        sys.exit("Asana returned more than one page; fetch every page and merge before building.")
    tests = build(tasks)
    lanes = [{"key": k, "color": c, "hint": h} for k, c, h in LANES]
    payload = {"checked": checked, "source": "Asana project " + BOARD_GID, "lanes": lanes, "tests": tests}
    open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(tests)} tests written to {out}")
    for n in LANE_NAMES:
        c = sum(1 for t in tests if t["lane"] == n)
        print(f"  {n}: {c}")

if __name__ == "__main__":
    main()
