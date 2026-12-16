#!/usr/bin/env python3
"""Build data/review-courses.js, the course list of the course review form (src/course-review.html).

Run it from the repository root whenever the lists below change, or once a year for new titles:

    python3 -I tools/build_review_courses.py                       # fetch titles from RIC HKU, write the file
    python3 -I tools/build_review_courses.py --cache /some/dir     # keep the RIC pages there and reuse them next time

Titles come from RIC HKU (richku.com), the review site every course code in the guide links to. RIC's public
course list (api.richku.com/v1/courses, 100 courses a page) is read once. A course with two codes, such as
ASAI1001 / APAI1001 or SDST2601 / STAT2601, takes the title of the code with the most RIC reviews. A course RIC
does not list falls back to its title in data/course-requirements.js (HKU's Enrollment Requirement Summary).

Output: data/review-courses.js, a classic script that defines window.REVIEW_COURSES:

    window.REVIEW_COURSES = { generated, source,
        groups: [ { id, label, note, items: [key, ...] }, ... ],   # the lists shown on the form, in this order
        courses: { key: title, ... } }                             # every course the search can find

    key: the course's codes joined by one space, newest code first ("ASAI1001 APAI1001", "COMP2119").

The search covers every course in HKU's Enrollment Requirement Summary (the undergraduate courses HKU offers),
so a senior can review any free elective, not only the ones listed.
"""

import argparse
import datetime
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HKU_DATA = ROOT / "data" / "course-requirements.js"
OUT = ROOT / "data" / "review-courses.js"
RIC_API = "https://api.richku.com/v1/courses?sort=code&order=asc&page_size=100&current={page}"

# ---------------------------------------------------------------------------------------------
# The lists on the form. "A B" = one course with two codes (new code first).
# ---------------------------------------------------------------------------------------------

# The courses AISoc is collecting reviews for first. The form shows this list open.
REQUESTED = """
ASAI1001 APAI1001 | ASAI3010 APAI3010 | ASAI4011 APAI4011 | ASAI4012 APAI4012 | ASAI4022 APAI4022 |
BASC9001 | CAES9821 |
CCCH9007 | CCCH9025 | CCGL9040 | CCGL9054 | CCHU9074 | CCST9016 | CCST9049 |
COMP1117 | COMP2113 | COMP2119 | COMP2120 | COMP2121 | COMP2396 | COMP3230 | COMP3270 | COMP3271 | COMP3340 | COMP3516 |
ECON1210 | ECON1220 |
MATH1013 | MATH2014 | MATH2101 | MATH3901 | MATH3904 |
SDST1016 STAT1016 | SDST2601 STAT2601 | SDST2602 STAT2602 | SDST3600 STAT3600 | SDST3612 STAT3612
"""

# Every other course in the BASc (Applied AI) syllabi (2025-26 and 2027-28 intakes, src/courses.html)
# and the course planner (src/course helper.html): UG5, core, concentrations, capstone.
SYLLABUS = """
AILT1001 | AILT9019 |
ASAI3021 APAI3021 | ASAI3799 APAI3799 | ASAI4013 APAI4013 | ASAI4023 APAI4023 | ASAI4099 APAI4099 |
ASAI4766 APAI4766 | ASAI4798 APAI4798 |
BASC9002 | CAES1000 | CAES1001 | CSCI9001 | CUND9002 | CUND9003 |
COMP3250 | COMP3251 | COMP3252 | COMP3278 | COMP3314 | COMP3317 | COMP3320 | COMP3356 | COMP3361 |
MATH3600 | MATH3601 | MATH3900 | MATH3906 | MATH3911 | MATH3943 |
SDST3613 STAT3613 | SDST3622 STAT3622 | SDST3655 STAT3655 | SDST4601 STAT4601 | SDST4602 STAT4602 | SDST4610 STAT4610 |
GEOG2090 | GEOG2147 | GEOG2156 | GEOG3202 | GEOG3420 | GEOG3430 |
PSYC1001 | PSYC2007 | PSYC2051 | PSYC2066 | PSYC2067 |
URBS1003 | URBS1005
"""

# Free electives AI students often take: the most-reviewed courses on RIC in each subject (December 2026).
ELECTIVES = """
COMP2501 | COMP3234 | COMP3258 | COMP3297 | COMP3316 | COMP3322 | COMP3329 | COMP3330 | COMP3353 | COMP3354 |
COMP3355 | COMP3357 | COMP3358 | COMP3366 | COMP3523 |
MATH2102 | MATH2211 | MATH2241 | MATH3401 | MATH3603 |
SDST2604 STAT2604 | SDST3603 STAT3603 | SDST3907 STAT3907 |
ECON1280 | ECON2210 | ECON2220 | FINA1310 | FINA2320 | FINA2322 | ACCT1101 | MKTG2501 | MGMT2401 | IIMT2601 | IIMT2641 |
PHIL1068 | JAPN1088 | KORE1001 | FREN1001 | SPAN1001 | GRMN1001
"""

# Common Core: the N offered CC courses with the most RIC reviews, besides those already in REQUESTED.
COMMON_CORE_COUNT = 24

GROUPS = [
    ("requested", "Courses we need reviews for", "Start here: the guide has no tips on most of these yet."),
    ("syllabus", "More Applied AI syllabus courses", "Core, concentration and capstone courses of the 2025–26 and 2027–28 syllabi."),
    ("electives", "Popular free electives", "The most-reviewed electives on RIC in COMP, MATH, STAT, business and languages."),
    ("cc", "Popular Common Core courses", "The offered Common Core courses with the most reviews on RIC."),
]

# Two codes for one course: the newer School of Computing and Data Science code and the older one
TWINS = [("ASAI", "APAI"), ("SDST", "STAT")]

CODE_RE = re.compile(r"^[A-Z]{4}\d{4}$")


def parse_list(text):
    keys = []
    for part in text.split("|"):
        codes = part.split()
        if not codes:
            continue
        for c in codes:
            if not CODE_RE.match(c):
                sys.exit(f"bad course code {c!r} in a list")
        keys.append(" ".join(codes))
    return keys


def fetch_ric(cache):
    """Every course on RIC: {code: record}. Pages are kept in `cache` (a directory) when given."""
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    courses, page, total = {}, 1, None
    while total is None or (page - 1) * 100 < total:
        path = cache / f"ric-page-{page}.json" if cache else None
        if path and path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            req = urllib.request.Request(RIC_API.format(page=page), headers={"User-Agent": "aisoc-course-guide-builder"})
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(req, timeout=40) as r:
                        data = json.loads(r.read().decode("utf-8"))
                    break
                except OSError:
                    if attempt == 3:
                        raise
                    time.sleep(2 * (attempt + 1))
            if path:
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            time.sleep(0.3)
        if not data.get("success"):
            sys.exit(f"RIC page {page}: {data.get('message')}")
        total = data["data"]["total"]
        for c in data["data"]["list"]:
            courses[c["code"]] = c
        page += 1
    return courses


def hku_titles():
    js = HKU_DATA.read_text(encoding="utf-8")
    return {code: json.loads('"' + t + '"') for code, t in re.findall(r'"([A-Z]{4}\d{4})":\{"t":"((?:[^"\\]|\\.)*)"', js)}


def tidy(title):
    return re.sub(r"\s+", " ", title or "").strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", type=Path, help="directory to keep and reuse RIC course pages")
    args = ap.parse_args()

    ric = fetch_ric(args.cache)
    hku = hku_titles()
    print(f"RIC: {len(ric)} courses; HKU summary: {len(hku)} courses")

    def title_of(key):
        codes = key.split()
        on_ric = [ric[c] for c in codes if c in ric and tidy(ric[c].get("title"))]
        if on_ric:
            return tidy(max(on_ric, key=lambda c: c.get("reviewed_count") or 0)["title"])
        for c in codes:
            if c in hku and tidy(hku[c]):
                return tidy(hku[c])
        return ""

    lists = {"requested": parse_list(REQUESTED), "syllabus": parse_list(SYLLABUS), "electives": parse_list(ELECTIVES)}

    # Every offered course, with twin codes joined into one key
    keys = set()
    for gid in lists:
        keys.update(lists[gid])
    listed_codes = {c for k in keys for c in k.split()}
    for code in sorted(hku):
        if code in listed_codes:
            continue
        key = code
        for new, old in TWINS:
            if code.startswith(new) and old + code[4:] in hku:
                key = f"{code} {old}{code[4:]}"
            elif code.startswith(old) and new + code[4:] in hku:
                key = f"{new}{code[4:]} {code}"
        keys.add(key)
        listed_codes.update(key.split())

    # Common Core: most-reviewed offered CC courses not already requested
    requested_codes = {c for k in lists["requested"] for c in k.split()}
    cc = [c for c in hku if c.startswith("CC") and c not in requested_codes and c in ric]
    cc.sort(key=lambda c: (-(ric[c].get("reviewed_count") or 0), c))
    lists["cc"] = sorted(cc[:COMMON_CORE_COUNT])

    courses = {}
    missing = []
    for key in sorted(keys | set(lists["cc"])):
        t = title_of(key)
        if not t:
            missing.append(key)
        courses[key] = t
    for gid, items in lists.items():
        for k in items:
            if not courses.get(k):
                sys.exit(f"no title for {k} (group {gid}): check the code")
    if missing:
        print(f"{len(missing)} searchable courses have no title (kept with an empty title): {' '.join(missing[:12])} ...")

    groups = [{"id": gid, "label": label, "note": note, "items": lists[gid]} for gid, label, note in GROUPS]
    out = (
        "// Generated by tools/build_review_courses.py: course titles from RIC HKU (richku.com), the search list from\n"
        "// data/course-requirements.js. Do not edit by hand: change the lists in the script and run it again.\n"
        "window.REVIEW_COURSES = {\n"
        f'  generated: "{datetime.date.today().isoformat()}",\n'
        '  source: "Titles: RIC HKU (richku.com). Courses: the BASc (Applied AI) syllabi, popular electives on RIC, HKU Enrollment Requirement Summary",\n'
        "  groups: [\n"
        + ",\n".join("    " + json.dumps(g, ensure_ascii=False) for g in groups)
        + "\n  ],\n  courses: {\n"
        + ",\n".join(f"    {json.dumps(k)}:{json.dumps(v, ensure_ascii=False)}" for k, v in courses.items())
        + "\n  }\n};\n"
    )
    OUT.write_text(out, encoding="utf-8")
    sizes = ", ".join(f"{g['id']} {len(g['items'])}" for g in groups)
    print(f"wrote {OUT.relative_to(ROOT)}: {len(courses)} courses ({sizes}), {len(out.encode()) // 1024} KB")


if __name__ == "__main__":
    main()
