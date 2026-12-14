#!/usr/bin/env python3
"""Build data/course-requirements.js from HKU's Enrollment Requirement Summary.

Run it again whenever HKU publishes a new summary (paths are relative to the repository root):

    python3 -I tools/build_course_data.py                 # writes data/course-requirements.js
    python3 -I tools/build_course_data.py --show COMP3314 MATH2014   # print parsed records only
    python3 -I tools/build_course_data.py --low           # list low-confidence courses and why
    python3 -I tools/build_course_data.py --selftest      # grammar checks on fixed sample strings

Input : data/Enrollment_Requirement_Summary.xlsx, one sheet with the columns
        COURSE CODE, COURSE TITLE, DESCRIPTION (HKU's official enrollment requirement text).
Output: data/course-requirements.js, a classic script that defines window.COURSE_DATA:

    window.COURSE_DATA = { source, generated, count, courses: { CODE: {
        t: title,
        r: official text (only encoding, stray markup and whitespace repaired),
        pre: expression or null    leaf = "COMP2119", node = {"op": "and"|"or", "args": [expr, ...]}
        preConcurrent: bool        true when the text lets a prerequisite be taken in the same semester
        ex: [codes]                "Mutually exclusive with ..." / "Not for students who have passed ..."
        notes: [strings]           every other condition, as short plain text. When only some prerequisites
                                   may share the semester, one note reads exactly
                                   "Can be taken in the same semester: A, B" (the planner relies on this wording)
        conf: "high" | "low" } } }

The DESCRIPTION column is written by many departments in many styles, so the parser is
conservative. When any part of a course's logic cannot be read cleanly it sets conf "low",
keeps its best reading of pre (or null), and the planner shows the official text instead of
enforcing it. It never invents course codes: every code is copied from the text (shorthand such
as "STAT3600/3907" is read as STAT3600 / STAT3907). Typos such as "COMOP2118" are left out of
pre/ex and make the course low confidence.
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_XLSX = ROOT / "data" / "Enrollment_Requirement_Summary.xlsx"
DEFAULT_OUT = ROOT / "data" / "course-requirements.js"
SOURCE_LABEL = "HKU Enrollment Requirement Summary (data/Enrollment_Requirement_Summary.xlsx)"

CODE = r"(?!XXXX)[A-Z]{4}\d{4}"          # XXXX2002 is a placeholder ("one XXXX2002 language course")
CODE_RE = re.compile(r"\b" + CODE + r"\b")
CODES = CODE + r"(?:\s*(?:or|/|,)\s*" + CODE + r")*"


# =============================================================================================
# 1. Text repair. Only encoding, markup and whitespace artefacts are fixed; wording is verbatim.
# =============================================================================================

def _as_byte(ch):
    """The byte that became `ch` when UTF-8 was wrongly decoded as Windows-1252, or None."""
    if ord(ch) < 0x80:
        return None
    try:
        b = ch.encode("cp1252")
        return b[0] if len(b) == 1 else None
    except UnicodeEncodeError:
        o = ord(ch)                      # bytes cp1252 leaves undefined (0x81, 0x8D, 0x9D ...)
        return o if o <= 0xFF else None  # arrive as the matching control character


def fix_mojibake(s):
    """Re-decode UTF-8 sequences that were read as Windows-1252 ("â‰¥" -> "≥", "Â\\xa0" -> nbsp)."""
    out, i = [], 0
    while i < len(s):
        b0 = _as_byte(s[i])
        if b0 is not None and 0xC2 <= b0 <= 0xF4:
            need = 2 if b0 < 0xE0 else 3 if b0 < 0xF0 else 4
            seq = [b0]
            for ch in s[i + 1:i + need]:
                b = _as_byte(ch)
                if b is None or not 0x80 <= b <= 0xBF:
                    break
                seq.append(b)
            if len(seq) == need:
                try:
                    out.append(bytes(seq).decode("utf-8"))
                    i += need
                    continue
                except UnicodeDecodeError:
                    pass
        out.append(s[i])
        i += 1
    return "".join(out)


# Words that start a clause. Where the export glued them to the previous word
# ("COMP2123Mutually", "andNot for", "MajorsThis capstone") the space is put back.
_GLUED_LONG = (r"(?:Mutually exclusive|Not for|Not to be|Non-permissible|Pre/Co-requisite|"
               r"Co-requisite|Prerequisite|Pre-requisite)\b")
_GLUED_WORD = r"(?:This|Only|For|Pass|Passed|Recommended|Students?|Knowledge|CGPA|Places|Please|Year|Yr)\b"

SPACE_FIXES = [
    (re.compile(r"\b([A-Z]{4}) (\d{4})\b"), r"\1\2"),                       # "SDST 3612"
    (re.compile(r"\b([A-Z]{4}\d{4})(?!FY\b)(?=[A-Za-z])"), r"\1 "),          # "COMP2123Mutually"
    (re.compile(r"(?<=[a-z])(?=" + CODE + r"\b)"), " "),                     # "calculusMATH3301"
    (re.compile(r"\b(and|or)(?=[A-Z])"), r"\1 "),                           # "andNot", "orPass"
    (re.compile(r"\band(?=only\b)"), "and "),                                # "andonly for"
    (re.compile(r"\b(AND|OR)(?=[A-Z][a-z]|\[|\()"), r"\1 "),                # "ANDPass", "OR["
    (re.compile(r"(?<=[a-z0-9)\]])\.(?=[A-Z][a-z]|\d\)\s*[A-Z]|[≥≧])"), ". "),   # "only.Only", "majors.2) Non", "year.≥yr3"
    (re.compile(r"(?<=[A-Za-z0-9)\].])(?=" + _GLUED_LONG + ")"), " "),        # "HKDSENon-permissible"
    (re.compile(r"(?<=[a-z0-9)\]])(?=" + _GLUED_WORD + ")"), " "),            # "studentsOnly for"
    (re.compile(r"[;:](?=[A-Za-z(\[&])"), r"\g<0> "),                         # "prog;BASc", "with:STAT"
]


def clean_text(s):
    s = fix_mojibake(str(s or ""))
    s = s.replace("​", "").replace("﻿", "")
    s = re.sub(r"[  -  　]", " ", s)
    # Some rows carry a raw, broken <a href=...> tag from the export: keep the words, drop the markup.
    if re.search(r"</?[A-Za-z][^>]*>", s):
        s = re.sub(r"</?[A-Za-z][^>]*>", "", s)
        if s.count('"') % 2 == 1 and s.rstrip().endswith('"'):
            s = s.rstrip()[:-1]
    s = re.sub(r"\s+", " ", s).strip()
    for pat, rep in SPACE_FIXES:
        s = pat.sub(rep, s)
    return re.sub(r"\s+", " ", s).strip()


# =============================================================================================
# 2. Clause splitting.
# =============================================================================================

ENUM_RE = re.compile(r"\((?:[a-h]|i{1,3}|iv|vi?)\)\s*|(?:^|(?<=[.;])\s*)[1-9]\)\s+")   # "(a) ...", "1) ...", ". 2) ..."
ABBREV = {"e.g", "i.e", "etc", "adv", "lv", "mol", "dec", "incl", "prog", "sci", "manage",
          "equi", "approx", "no", "vs", "cf", "dept", "esp", "univ", "comp", "lit"}

PRE_START = re.compile(
    r"(?:eligible\s+for\s+students\s+(?:who\s+have\s+)?|who\s+have\s+|students?\s+who\s+have\s+)?"
    r"(?:pre-?requisites?\b|pre/co-?requisite|(?:a\s+)?pass(?:ed|ing)?\b|(?:has\s+|have\s+)?"
    r"(?:successfully\s+)?completed\b|completions?\s+of\b|(?:has\s+|have\s+)?taken\b|must\s+have\b|"
    r"already\s+enrolled\s+in\b)", re.I)
EX_START = re.compile(
    r"(?:this\s+course\s+is\s+|is\s+)?(?:mutually\s+exclusive|exclusive\s+with|non[- ]?permissible\s+combination|"
    r"not\s+to\s+be\s+taken\s+with)|(?:have\s+)?not\s+(?:co-?)?taken\b|not\s+open\s+to\b", re.I)
NOTFOR_START = re.compile(r"not\s+for\b", re.I)
NOT_ALLOWED = re.compile(r"\bnot\s+(?:allow(?:ed)?|eligible|permitted)\s+to\s+(?:take|enrol)", re.I)
COREQ_START = re.compile(r"co-?requisites?\b", re.I)
LABEL_ONLY = re.compile(r"^(?:pre-?requisites?|pre/co-?requisites?|pre-?requisite\s*&\s*co-?requisite|"
                        r"co-?requisites?|recommended|note|remarks?|important|not\s+for)\s*:?\s*$", re.I)

# Markers that start a new clause in the middle of a sentence. Each entry: (regex, rule)
#   "any"  split wherever it occurs at the top level
#   "conn" split only after start / punctuation / a connector word
#   "pos"  like "any", but not inside a negative clause ("Not for students who have passed ...")
MARKERS = [
    (re.compile(r"(?<!is )\b[Mm]utually exclusive"), "any"),
    (re.compile(r"(?<!course )\bis (?:mutually )?exclusive with\b"), "any"),
    (re.compile(r"\b(?:[Nn]ot|NOT) for\b"), "any"),
    (re.compile(r"\b[Nn]ot (?:to be taken|open to)\b"), "any"),
    (re.compile(r"\b[Nn]on[- ]permissible combination"), "any"),
    (re.compile(r"(?<!mutually )(?<!Mutually )(?<!is )\bexclusive with\b"), "any"),
    (re.compile(r"\b(?:have )?not (?:co-?)?taken\b"), "conn"),
    (re.compile(r"\bPre/Co-requisite"), "any"),
    (re.compile(r"(?<!Pre/)(?<!& )\bCo-requisite"), "any"),
    (re.compile(r"\bPre-?requisites?\b"), "any"),
    (re.compile(r"\b(?:Pass(?:ed)?|PASS)\b"), "any"),
    (re.compile(r"\b(?:a )?pass(?:ed)?\b"), "conn"),
    (re.compile(r"\b(?:Have|Has|Successfully) (?:completed|taken)\b"), "any"),
    (re.compile(r"\bwho have (?:successfully )?(?:completed|passed)\b"), "pos"),
    (re.compile(r"\bThis (?:course|capstone|intern|is)\b"), "any"),
    (re.compile(r"\bOnly (?:for|open)\b"), "any"),
    (re.compile(r"(?<!is )\bonly (?:for|open)\b"), "any"),
    (re.compile(r"\bFor\b"), "any"),
    (re.compile(r"\b(?:Recommended|Knowledge|Priority|Subject to|Places|Please|Capstone)\b"), "any"),
    (re.compile(r"\bStudents? (?:are|is|must|should|who|taking|having|intending|with|may|can|will)\b"), "any"),
    (re.compile(r"(?<![,&/] )\b[A-Z][A-Za-z]+(?:\([^()]*\))? students? (?:can|may)\b"), "any"),  # "BPharm students can ..."
    (re.compile(r"\b(?:knowledge|students?|priority)\b"), "conn"),
    (re.compile(r"\b(?:[Yy]ear|Yr) \d(?: students?| or above| or below|/above)"), "conn"),
    (re.compile(r"\b(?:CGPA|Cumulative GPA)\b"), "conn"),
    (re.compile(r"\b(?:Level \d|HKDSE)\b"), "conn"),
    (re.compile(r"\b" + CODE + r"\b(?= (?:is |are )?(?:strongly )?recommended)"), "any"),
]
LEAD_IN_ONLY = re.compile(r"(?i)(?:pre-?requisites?\s*(?:&\s*co-?requisites?)?\s*:\s*)?(?:have\s+|has\s+)?"
                          r"(?:taken|pass(?:ed)?|completed)")
CONNECTOR_TAIL = re.compile(r"(?:^|[;,.:(&\x1e]|\b(?:and|or|AND|OR|but))\s*$")
LEAD_CONN = re.compile(r"^(?:(?:and|or|AND|OR|And|Or|but|But)\b\s*|[&+,;]\s*)+")
TRAIL_CONN = re.compile(r"(?:\s*(?:\b(?:and|or|AND|OR|but)\b|&|\+|,|;))+\s*$")


def _depths(s):
    # A bracket that is never closed ("including (Pass in A or B; and only for ...") does not count, or
    # everything after it would be read as one bracketed clause.
    stack = []
    for i, ch in enumerate(s):
        if ch in "([":
            stack.append(i)
        elif ch in ")]" and stack:
            stack.pop()
    unclosed = set(stack)
    d, out = 0, []
    for i, ch in enumerate(s):
        if ch in "([" and i not in unclosed:
            d += 1
        out.append(d)
        if ch in ")]" and d > 0:
            d -= 1
    return out


def _match_close(s, i):
    """Index of the bracket closing the one at s[i], or -1."""
    d = 0
    for j in range(i, len(s)):
        if s[j] in "([":
            d += 1
        elif s[j] in ")]":
            d -= 1
            if d == 0:
                return j
    return -1


def _starts_clause(inner):
    t = LEAD_CONN.sub("", inner.strip())
    if t[:1] in "([":
        j = _match_close(t, 0)
        return j > 0 and _starts_clause(t[1:j])
    return bool(PRE_START.match(t) or NOTFOR_START.match(t) or EX_START.match(t)
                or re.match(r"(?:This course|Only|For [A-Z]|Important|Students?|Note)\b", t))


def _spread_negations(p):
    """"Not for [a; b; c]" -> "Not for a; Not for b; Not for c", and
    "Not for the following students: (a) ...; (b) ..." -> one "Not for" clause per item."""
    m = re.search(r"\bnot for\s*\[", p, re.I)
    if m:
        i = m.end() - 1
        j = _match_close(p, i)
        if j > 0:
            inner = re.sub(r"\s*;\s*&?\s*", "; Not for ", p[i + 1:j].strip())
            p = p[:i] + inner + p[j + 1:]
    m = re.search(r"\bNot for (?:the following )?students:\s*(?=\([a-h]\))", p)
    if m:
        tail = re.sub(r"\(([a-h])\)\s*", "; Not for students: ", p[m.end():])
        p = p[:m.start()] + tail.lstrip("; ")
    return re.sub(r"\s+", " ", p).strip()


def split_clauses(p):
    """Split text into [(connector, clause_text, is_group)].

    connector: "and" / "or" when a connector word joins the clause to the one before it,
    "sent" after a sentence break with no connector word. is_group marks a bracketed clause such
    as "(Pass in X or already enrolled in this course)", which is parsed recursively.
    """
    p = ENUM_RE.sub(" \x1e ", p)
    depth = _depths(p)
    cuts = []                                    # (position, characters to drop, kind)
    for i, ch in enumerate(p):
        if depth[i] != 0 or ch in "()[]":
            continue
        if ch == "\x1e":
            cuts.append((i, 1, "sent"))
        elif ch == ";":
            sentence = re.split(r"[.\x1e]", p[:i])[-1]
            if re.match(r"\s*" + CODE, p[i + 1:]) and re.search(r"\b(?:one|any)\s+of\b", sentence, re.I):
                continue                         # "any ONE of the following courses: A; B; C"
            cuts.append((i, 1, "semi"))
        elif ch == ".":
            prev = re.search(r"([A-Za-z.]+)$", p[:i])
            if prev and prev.group(1).lower().rstrip(".") in ABBREV:
                continue
            if i + 1 == len(p) or re.match(r" [A-Z0-9(\[\x1e≥≧]", p[i + 1:i + 3]):
                cuts.append((i, 1, "sent"))
    for i, ch in enumerate(p):                   # bracketed clauses become their own pieces
        if ch in "([" and depth[i] == 1 and (i == 0 or p[i - 1] != ch):
            j = _match_close(p, i)
            if j > 0 and _starts_clause(p[i + 1:j]):
                cuts.append((i, 0, "group"))
                cuts.append((j + 1, 0, "group"))
    for pat, rule in MARKERS:
        for m in pat.finditer(p):
            i = m.start()
            if depth[i] != 0 or i == 0:
                continue
            before = p[:i]
            sentence = re.split(r"[.;\x1e]", before)[-1]
            whole = sentence + re.split(r"[.;\x1e]", p[i:])[0]
            if re.search(r":\s*$", before) and LABEL_ONLY.match(sentence.strip()):
                continue                         # "Prerequisite: Pass in ..." stays one clause
            if rule == "conn" and not CONNECTOR_TAIL.search(before):
                continue
            if re.search(r"[(\[]\s*$", before):
                continue                         # "including (Pass in ...": the bracket opens this clause
            if rule == "pos" and (re.search(r"\b(?:not|non)\b", whole, re.I)
                                  or re.fullmatch(r"(?i)\s*(?:eligible\s+for\s+)?students?\s*", sentence)):
                continue
            cuts.append((i, 0, "mark"))
    cuts.sort()
    pieces, last = [], 0
    prev_kind = None
    for pos, drop, kind in cuts:
        if pos < last or pos > len(p):
            continue
        pieces.append((p[last:pos], prev_kind))
        last = pos + drop
        prev_kind = kind
    pieces.append((p[last:], prev_kind))

    out, carry, pending_sent = [], None, False
    for raw, cut_kind in pieces:
        t = raw.strip()
        lead = LEAD_CONN.match(t)
        conn = None
        if lead:
            conn = "or" if re.search(r"\bor\b", lead.group(0), re.I) else "and"
            t = t[lead.end():]
        trail = TRAIL_CONN.search(t)
        next_carry = None
        if trail:
            next_carry = "or" if re.search(r"\bor\b", trail.group(0), re.I) else "and"
            t = t[:trail.start()]
        t = t.strip().rstrip(".").strip()
        if cut_kind == "sent":
            pending_sent = True
        if not t or t == "\x1e":                   # a bare connector between two clauses
            carry = conn or next_carry or carry
            continue
        if conn is None:
            conn = carry or ("sent" if pending_sent else "and")
        elif conn == "and" and pending_sent:
            conn = "sent"                        # "... courses. And your enrollment ...": still a new sentence
        carry = next_carry
        pending_sent = False
        is_group = False
        if t[0] in "([" and _match_close(t, 0) == len(t) - 1 and _starts_clause(t[1:-1]):
            is_group, t = True, t[1:-1].strip()
        # a lone lead-in such as "Taken" or "Pre-requisite: Have taken" belongs to the next clause
        if out and not out[-1][2] and LEAD_IN_ONLY.fullmatch(out[-1][1]):
            prev = out.pop()
            t = prev[1] + " " + conn.replace("sent", "and") + " " + t
            conn = prev[0]
        out.append((conn, t, is_group))
    return out


# =============================================================================================
# 3. Course-code expressions inside one clause.
# =============================================================================================

TOKEN_RE = re.compile(r"""
    (?P<code>\b""" + CODE + r"""\b)
   |(?P<bad>\b[A-Z]{2,6}\d{3,5}\b)
   |(?P<num>\b\d{4}\b(?!-))
   |(?P<lp>[(\[])
   |(?P<rp>[)\]])
   |(?P<andor>\band/or\b)
   |(?P<and>\b(?:and|AND)\b|&|\+)
   |(?P<or>\b(?:or|OR)\b|/)
   |(?P<comma>[,;])
   |(?P<word>[^\s()\[\],;/&+]+)
""", re.X)

FILLER = set("""
pass passed passing in the a an of following these this those that course courses students student
who whom which have has had already enrolled enrol enroll enrolling enrols enrolment enrollment
taken take taking completed complete completion completions successfully either both before be4
prerequisite prerequisites pre-requisite pre-requisites co-requisite pre/co-requisite with mutually
exclusive to not for non-permissible non permissible combination is are be been from concurrently
concurrent currently registration registered co-taking cotaken co-taken cotaking any one same as
prior such eligible open must allow allowed permitted if he she having previously exclusively
""".split())

MODAL_RE = re.compile(r"\b(?:can|should|must|will|may|cannot)\b", re.I)   # a sentence, not a course title
ALT_OK = re.compile(r"equivalent|approval|consent|permission|instructor|coordinator|discretion", re.I)
N_OF_RE = re.compile(r"\b(?:any|at ?least|including)\s+(?:a\s+)?([2-9]|two|three|four|five)\s+(?:of|from)\b", re.I)
# The list after "any two of": "the following courses: A, B, C", "A/B/C", "A, 3351 and B"
N_OF_LIST = re.compile(r"(?:\s*(?:the\s+)?(?:following|these)(?:\s+courses?)?)?\s*:?"
                       r"(?:\s*(?:,|/|&|\bor\b|\band\b)?\s*(?:" + CODE + r"|\d{4})\b)+", re.I)
ANY_ONE_RE = re.compile(r"\b(?:(?:any|at\s?least)\s+(?:one|1)\s+(?:of|from)|one\s+of|any\s+of)\b"
                        r"(?:\s+(?:the\s+)?(?:following|these|them|those)(?:\s+courses?)?)?\s*:?", re.I)
ANY_ONE_NAMED = re.compile(ANY_ONE_RE.pattern + r"(?=\s*(?:\(\s*)?" + CODE + r")", re.I)
EQUIV_EG_RE = re.compile(r"\bor equivalent\s*\(e\.g\.?,?\s*(" + CODE + r")\)", re.I)
CREDIT_RE = re.compile(r"\d+\s*(?:cr|crs|credits?)\b|[≥≧]\s*\d+", re.I)

FULL_CONCURRENT = re.compile(
    r"pass(?:ed)?\s*(?:or|/)\s*(?:have\s+|are\s+)?(?:already\s+)?enrol|pass(?:ed)?\s+in\s+or\s+concurrent|"
    r"pre-?requisite\s*&\s*co-?requisite|"
    r"(?:taken|pass(?:ed)?)\s*(?:\(\s*)?(?:or|&)\s+concurrent(?:ly)?\s+tak|"
    r"or\s+(?:have\s+|are\s+)?(?:already\s+|concurrently\s+)?enrol\w*(?:\s+in)?\s+(?:th(?:is|ese)\s+courses?|either\s+course)|"
    r"pre/co-?requisite|co-?requisite\s*:\s*taken|^already\s+enrolled|completed\s+or\s+(?:are\s+|currently\s+)?enrol", re.I)
PARTIAL_CONCURRENT = re.compile(
    r"\bor\s+(?:(?:are|is|currently|already|concurrently|concurrent)\s+)*"
    r"(?:enrol(?:led|l|s)?|registered|registration|co-?taking|taking)\s+(?:in\s+)?(" + CODES + r")", re.I)
SAME_YEAR = re.compile(r"\bthis\s+(?:academic\s+)?(?:yr|year)\b|concurrently\s+enrolled|same\s+academic\s+year", re.I)
# "..., or take MATH1011 and MATH1853 concurrently in the same semester": the named course may share a semester
TAKE_TOGETHER = re.compile(r",?\s*\bor\s+(?:take|taking)\s+(" + CODES + r")\s+(?:and\s+(" + CODE + r")\s+)?"
                           r"(?:concurrently|at\s+the\s+same\s+time)(?:\s+in\s+the\s+same\s+semester)?", re.I)
# Courses named inside a credit requirement: "24 credits of ... courses including CHEM3241, CHEM3341 & CHEM3541"
INCLUDING = re.compile(r"\b(?:including|incl\.?|include)\s+(?:a\s+pass\s+in\s+)?(.+?)"
                       r"(?=;|\.\s|\b(?:only|exclusive|not|this)\b|$)", re.I)
# A description that is nothing but course codes and connectors: "MATH1853 or MATH2014; and COMP2119 or COMP2118"
ONLY_CODES = re.compile(r"(?:\s*(?:[;,/&]|\b(?:and|or)\b))*(?:\s*" + CODE + r"\b(?:\s*(?:[;,/&]|\b(?:and|or)\b))*)+\s*\.?\s*", re.I)
NOTE_CODES_OK = re.compile(r"recommend|advantage|advised|not required|not mandatory|should take|can be taken|"
                           r"co-?requisite|concurrently|along with|knowledge of|cross-listed|core course|"
                           r"please enrol", re.I)


class Clause:
    """Result of reading the course codes in one clause."""

    def __init__(self):
        self.expr = None
        self.low = []          # reasons the reading is uncertain
        self.extra = False     # clause has wording besides codes that should be kept as a note
        self.bad = []          # code-like tokens that are not valid codes (typos)
        self.caps_strong = False


def _tokens(text):
    toks = []
    for m in TOKEN_RE.finditer(text):
        kind, val = m.lastgroup, m.group(0)
        if kind == "word":
            val = val.strip(":'\"‘’“”.–—-")
            if not val:
                continue
        toks.append([kind, val])
    # shorthand: "STAT3600/3907", "MATH1009, 1013, 1821" reuse the letters of the code before
    for i, (kind, val) in enumerate(toks):
        if kind == "num" and i >= 2 and toks[i - 1][0] in ("or", "and", "comma") and toks[i - 2][0] == "code":
            toks[i] = ["code", toks[i - 2][1][:4] + val]
        elif kind == "num":
            toks[i][0] = "word"
    return toks


def _build_level(toks, i, depth=0):
    """Read tokens into nested lists of items until the matching ')' (or the end)."""
    items = []
    while i < len(toks):
        kind, val = toks[i]
        if kind == "lp":
            sub, i = _build_level(toks, i + 1, depth + 1)
            items.append(("group", sub))
            continue
        if kind == "rp":
            if depth > 0:
                return items, i + 1
            i += 1
            continue
        if kind == "word":
            items.append(("word", val))
        elif kind in ("and", "or", "andor", "comma"):
            op = {"andor": "or", "and": "and", "or": "or", "comma": ","}[kind]
            items.append(("sep", op, val))
        else:
            items.append((kind, val))
        i += 1
    return items, i


def _has_code(items):
    return any(it[0] == "code" or (it[0] == "group" and _has_code(it[1])) for it in items)


def _flatten(expr):
    if expr is None or isinstance(expr, str):
        return expr
    args = []
    for a in (_flatten(x) for x in expr["args"]):
        if a is None:
            continue
        if isinstance(a, dict) and a["op"] == expr["op"]:
            args.extend(a["args"])
        else:
            args.append(a)
    uniq = []
    for a in args:
        if a not in uniq:
            uniq.append(a)
    if not uniq:
        return None
    if len(uniq) == 1:
        return uniq[0]
    return {"op": expr["op"], "args": uniq}


def _leaves(expr):
    if expr is None:
        return []
    if isinstance(expr, str):
        return [expr]
    out = []
    for a in expr["args"]:
        for x in _leaves(a):
            if x not in out:
                out.append(x)
    return out


def _drop_leaf(expr, leaf):
    if isinstance(expr, str):
        return None if expr == leaf else expr
    return {"op": expr["op"], "args": [a for a in (_drop_leaf(x, leaf) for x in expr["args"]) if a is not None]}


def expr_text(expr, top=True):
    if isinstance(expr, str):
        return expr
    s = (" %s " % expr["op"]).join(expr_text(a, False) for a in expr["args"])
    return s if top else "(" + s + ")"


def _parse_level(items, res, comma_op, depth):
    """Turn one bracket level into an expression; record uncertainty on `res`."""
    # (a) words: drop filler; keep other words as text runs. A connector between two words is
    #     part of the text ("Grade B or above", "Anatomy and Physiology").
    seq = []
    for it in items:
        if it[0] == "word":
            if it[1].lower() in FILLER:
                continue
            if seq and seq[-1][0] == "text":
                seq[-1] = ("text", seq[-1][1] + " " + it[1])
            elif len(seq) >= 2 and seq[-1][0] == "sep" and seq[-2][0] == "text" and seq[-1][1] != ",":
                sep = seq.pop()
                seq[-1] = ("text", seq[-1][1] + " " + sep[2] + " " + it[1])
            else:
                seq.append(("text", it[1]))
        elif it[0] == "group" and not _has_code(it[1]):
            words = " ".join(x[1] if x[0] != "sep" else x[2] for x in it[1] if x[0] in ("word", "sep"))
            seq.append(("qual", words))
        elif it[0] == "bad":
            res.bad.append(it[1])
            seq.append(("text", it[1]))
        else:
            seq.append(it)

    # (b) text right after a code: a course title (capitalised, may continue after a comma in
    #     lower case: "Linear algebra, probability and statistics") is dropped; a bracketed
    #     qualifier "(Grade B or above)" is kept as a note.
    out, in_title, k = [], False, 0
    while k < len(seq):
        it = seq[k]
        prev = out[-1] if out else None
        if not in_title and it[0] == "text" and prev and prev[0] == "code" and re.match(r"[A-Z0-9–(]", it[1]) \
                and not MODAL_RE.search(it[1]):
            in_title = True
            if ALT_OK.search(it[1]):
                res.extra = True                 # "... Numerical methods in AI or equivalent"
        elif in_title and it[0] in ("text", "qual"):
            if ALT_OK.search(it[1]):
                res.extra = True
        elif in_title and it[0] == "sep" and it[1] == "," and k + 1 < len(seq) \
                and seq[k + 1][0] == "text" and re.match(r"[a-z]", seq[k + 1][1]):
            k += 1                                   # skip the comma; the next text is title
        elif it[0] == "qual" and prev and prev[0] in ("code", "group"):
            res.extra = True
        else:
            in_title = False
            out.append(it)
        k += 1
    seq = out

    # (c) remaining text. "A or equivalent" / "A or special approval" are accepted alternatives
    #     and "A and approval of the coordinator" / "A and CGPA 3.0" are extra conditions, both kept
    #     as notes. Wording mixed with codes in any other way makes the clause uncertain.
    out = []
    for it in seq:
        if it[0] in ("text", "qual"):
            res.extra = True
            sep_before = out[-1][1] if out and out[-1][0] == "sep" else None
            code_before = any(x[0] in ("code", "group") for x in out)
            if code_before and sep_before == "or":
                if not ALT_OK.search(it[1]):
                    res.low.append("non-course alternative: " + it[1])
            elif code_before and sep_before == "and" and depth == 0:
                pass
            elif _has_code([x for x in seq if x[0] in ("code", "group")]):
                res.low.append("unexplained words: " + it[1])
            if out and out[-1][0] == "sep":
                out.pop()
            continue
        out.append(it)
    seq = out

    # (d) tidy separators: drop leading/trailing ones, merge runs (", or" -> a strong "or")
    tidy = []
    for it in seq:
        if it[0] == "sep":
            strong = it[2] in ("AND", "OR") and res.caps_strong   # capitals mark the top-level split
            if not tidy:
                continue
            if tidy[-1][0] == "sep":
                if tidy[-1][1] == ",":
                    tidy[-1] = ("sep", it[1], it[2], True)
                continue
            tidy.append(("sep", it[1], it[2], strong))
        else:
            if tidy and tidy[-1][0] != "sep":
                tidy.append(("sep", ",", ",", False))     # "SHSC2031 SHSC2033": missing comma
            tidy.append(it)
    while tidy and tidy[-1][0] == "sep":
        tidy.pop()

    ops = []
    for it in tidy:
        if it[0] == "group":
            ops.append(_parse_level(it[1], res, comma_op, depth + 1))
        elif it[0] == "code":
            ops.append(it[1])
        else:
            ops.append(it)
    return _combine(ops, res, comma_op)


def _combine(ops, res, comma_op):
    """ops alternates operand, separator, operand ... Precedence: '/' binds tightest, then
    and / or / comma, then strong separators (", and", ", or", capitalised AND / OR)."""
    if not ops:
        return None
    vals, seps = ops[0::2], ops[1::2]
    if any(s[3] for s in seps):
        chunks, cur, kinds = [], [vals[0]], []
        for s, v in zip(seps, vals[1:]):
            if s[3]:
                chunks.append(cur)
                kinds.append(s[1] if s[1] != "," else "and")
                cur = [v]
            else:
                cur.extend([s, v])
        chunks.append(cur)
        parts = [_combine(c, res, comma_op) for c in chunks]
        if len(set(kinds)) > 1:
            res.low.append("mixed and/or")
        return _flatten({"op": kinds[0], "args": parts})

    vals2, seps2 = [vals[0]], []
    for s, v in zip(seps, vals[1:]):
        if s[2] == "/":
            vals2.append(_flatten({"op": "or", "args": [vals2.pop(), v]}))
        else:
            seps2.append(s)
            vals2.append(v)
    if not seps2:
        return _flatten(vals2[0])
    words = {s[1] for s in seps2} - {","}
    if not words:
        if not comma_op:
            res.low.append("comma list without and/or")
        return _flatten({"op": comma_op or "and", "args": vals2})
    if len(words) == 1:
        return _flatten({"op": words.pop(), "args": vals2})
    # "A and B or C" is ambiguous. Best reading: "or" binds tighter, i.e. A and (B or C).
    res.low.append("mixed and/or")
    groups, cur = [], [vals2[0]]
    for s, v in zip(seps2, vals2[1:]):
        if s[1] == "and" or (s[1] == "," and comma_op != "or"):
            groups.append(cur)
            cur = [v]
        else:
            cur.append(v)
    groups.append(cur)
    return _flatten({"op": "and", "args": [{"op": "or", "args": g} for g in groups]})


def parse_clause(text, ctx):
    """Read the course codes in one prerequisite ("pre") or exclusion ("ex") clause."""
    res = Clause()
    t = re.sub(r"['\"‘’“”]", " ", text)          # "taken ('BSTC7600')"
    comma_op = "or" if ctx == "ex" else None
    n_of = N_OF_RE.search(t)
    if n_of:
        # "any two of A, B, C, D" cannot be written with and / or: the list is left out of the expression
        # (reading it as "A and B and C and D" would demand all four) and the clause is kept as a note.
        res.low.append("needs several of a list")
        res.extra = True
        lst = N_OF_LIST.match(t, n_of.end())
        t = t[:n_of.start()] + " " + t[lst.end() if lst else n_of.end():]
    elif ANY_ONE_RE.search(t) and not ANY_ONE_NAMED.search(t):
        res.low.append("needs a course from a group it does not list")
    elif ANY_ONE_NAMED.search(t) or re.search(r"\beither\b", t, re.I):
        comma_op = "or"
        # "PSYC1004 and one of the following courses: PSYC2019, PSYC2020": the list after
        # "one of" is its own group, up to the next "and" ("..., and any one of these: ...")
        parts = ANY_ONE_NAMED.split(t)
        t = parts[0]
        for rest in parts[1:]:
            if ctx == "ex":                      # exclusion lists are flat: every code counts
                t += " " + rest
                continue
            m = re.search(r",?\s*\band\b", rest)
            scope, tail = (rest[:m.start()], rest[m.start():]) if m else (rest, "")
            t += " ( " + scope + " ) " + tail
    t = EQUIV_EG_RE.sub(lambda m: " or " + m.group(1) + " or equivalent", t)
    # "GCIN2040 (or GLAS2001)": the bracketed alternative belongs to the code before it
    t = re.sub(r"\b(" + CODE + r")\s*\(\s*(?:or|/)\s+([^()]*" + CODE + r"[^()]*)\)", r"(\1 or \2)", t)
    t = re.sub(r"^(?:pre-?requisites?\s*(?:&\s*co-?requisites?)?|pre/co-?requisites?|co-?requisites?)\s*:?\s*",
               "", t, flags=re.I)
    t = re.sub(r"\(\s*(or\s+concurrently\s+taking)\s*\)", r" \1 ", t, flags=re.I)
    t = PARTIAL_CONCURRENT.sub(lambda m: " or " + m.group(1), t)
    t = re.sub(r"\bor\s+(?:have\s+|are\s+)?(?:already\s+|concurrently\s+)?enrol\w*(?:\s+in)?\s+"
               r"(?:th(?:is|ese)\s+courses?|either\s+course)\b", " ", t, flags=re.I)
    t = re.sub(r"\b(?:taken|pass(?:ed)?(?:\s+in)?)\s+(?:or|&|and)\s+(?:concurrent(?:ly)?\s+tak(?:ing|en)|passed|pass)\b",
               " ", t, flags=re.I)
    t = re.sub(r"\bpass(?:ed)?\s*(?:or|/)\s*(?:have\s+|are\s+)?(?:already\s+)?enrol\w*(?:\s+in)?\s*:?", " ", t, flags=re.I)
    t = re.sub(r"\bcompleted\s+or\s+(?:are\s+|currently\s+)?enrol\w*(?:\s+in)?", " completed ", t, flags=re.I)
    # Capital AND / OR mark the main split ("A or B AND C or D") only when the writer used one
    # of them; "A and B OR (C AND D)" uses capitals for both and says nothing about grouping.
    res.caps_strong = len(set(re.findall(r"\b(AND|OR)\b", t))) == 1
    items, _ = _build_level(_tokens(t), 0)
    res.expr = _flatten(_parse_level(items, res, comma_op, 0))
    return res


# =============================================================================================
# 4. Whole description -> record.
# =============================================================================================

def _ex_split(e, top):
    """Exclusion expression -> (single codes, groups). Every code in an "or" list (or in the
    top-level list) excludes on its own; a nested "and" group such as "(MATH1851 and MATH1853)"
    only excludes as a combination, so it is kept as text."""
    if isinstance(e, str):
        return [e], []
    if e["op"] == "and" and not top:
        return [], [e]
    codes, groups = [], []
    for a in e["args"]:
        c, g = _ex_split(a, False)
        codes += c
        groups += g
    return codes, groups


def _note(text):
    t = re.sub(r"^\(?[a-h]\)\s*", "", text.strip()).replace("\x1e", " ")
    t = re.sub(r"\s+", " ", t).strip(" ;,.&:")
    return t[0].upper() + t[1:] if t else ""


def classify(text):
    t = text.strip()
    if EX_START.match(t):
        return "ex"
    if NOTFOR_START.match(t):
        return "ex" if CODE_RE.search(t) else "note"
    if NOT_ALLOWED.search(t) and CODE_RE.search(t):
        return "ex"
    if COREQ_START.match(t):
        return "pre" if re.search(r"\btaken\b|\bpass", t, re.I) else "coreq"
    rec = re.search(r"recommend|advantageous|advised", t, re.I)
    if rec and not (PRE_START.match(t) and CODE_RE.search(t[:rec.start()])
                    and not re.search(CODE + r"\s+(?:is\s+|are\s+)?(?:strongly\s+)?recommend", t)):
        return "note"
    if PRE_START.match(t):
        return "pre"
    if re.match(r"(?:either\s+)?\(?\s*" + CODE, t):
        return "note" if re.search(r"\bcan\s+be\s+taken\b", t, re.I) else "cont"
    return "note"


class Body:
    def __init__(self):
        self.parts = []       # (connector, expr, concurrent leaves)
        self.kinds = []       # (connector, kind) of every clause, for the alternative check
        self.ex = []
        self.notes = []
        self.why = []


def _parse_body(text, code, depth=0):
    b = Body()
    last_kind = None
    last_note_raw = ""
    sent_since_pre = False
    last_pre_full = False      # the last prerequisite clause let all of its courses share the semester
    # "For UG student: Pass in A; and Pass in B. For RPG student: ..." -> one note "For UG student: Pass in A;
    # and Pass in B". scope = [start of the label in text, index of its note or None, label text]
    scope = None

    def scoped(ctext, is_req, conn):
        """Extend the open label's note over this clause. True when the clause is covered by the note."""
        nonlocal scope
        if scope is None:
            return False
        first = scope[1] is None
        if not first and (not is_req or conn == "sent"):
            scope = None
            return False
        end = text.find(ctext, scope[0])
        if end < 0:
            if first:
                b.notes.append(_note(scope[2]))
            scope = None
            return False
        end += len(ctext)
        while end < len(text) and text[end] in ")]" and \
                len(re.findall(r"[(\[]", text[scope[0]:end])) > len(re.findall(r"[)\]]", text[scope[0]:end])):
            end += 1                                 # a bracketed group: keep its closing bracket
        note = _note(text[scope[0]:end])
        if first:
            b.notes.append(note)
            scope[1] = len(b.notes) - 1
        else:
            b.notes[scope[1]] = note
        if not is_req:
            scope = None
        return True

    for conn, ctext, is_group in split_clauses(_spread_negations(text) if depth == 0 else text):
        if conn == "sent":
            sent_since_pre = True
        if is_group:
            scoped(ctext, True, conn)
            sub = _parse_body(ctext, code, depth + 1)
            b.ex += sub.ex
            b.notes += sub.notes
            b.why += sub.why
            if sub.parts:
                expr, conc = _fold(sub)
                b.parts.append(("sent" if sent_since_pre and conn != "or" else conn, expr, conc))
                b.kinds.append((conn, "pre"))
                last_kind, sent_since_pre = "pre", False
            else:
                b.kinds.append((conn, "note"))
                last_kind = "note"
            continue

        # The course's own code used as a label: "SDST3609, not cotaken FINA2320",
        # "CARC9001 for Year 1 Students ONLY", "JMSC1011 is for BJ year 1 students only".
        own = re.match(re.escape(code) + r"\b\s*([,;:.])?\s*", ctext)
        own_label = False
        if own and own.end() == len(ctext):
            continue
        if own and own.group(1):
            ctext = ctext[own.end():]
            if not ctext:
                continue
        elif own and len(ctext) > own.end() and not CODE_RE.match(ctext[own.end():]):
            own_label = True

        kind = "note" if own_label else classify(ctext)
        if kind == "note" and ctext.endswith(":") and text.find(ctext.rstrip(" :")) >= 0:
            if scope and scope[1] is None:
                b.notes.append(_note(scope[2]))
            scope = [text.find(ctext.rstrip(" :")), None, ctext.rstrip(" :")]
            b.kinds.append((conn, "note"))
            last_kind = "note"
            continue
        in_scope = scoped(ctext, kind != "note", conn)
        cont = kind == "cont"
        if kind == "cont":
            if last_kind in ("pre", "ex"):
                kind = last_kind
            else:
                kind = "pre"
                if not ONLY_CODES.fullmatch(text):     # a bare list of codes can only be a prerequisite list
                    b.why.append("course list without a lead-in")
        codes_here = [c for c in CODE_RE.findall(ctext) if c != code]
        if kind == "ex" and SAME_YEAR.search(ctext):
            kind = "note"
            if codes_here:
                b.why.append("same-year restriction")
        if kind in ("pre", "ex") and CREDIT_RE.search(ctext) and re.search(r"(?:\d|\b)(?:cr|crs|credits?)\b", ctext, re.I):
            kind = "credit"

        if kind == "pre":
            together = TAKE_TOGETHER.search(ctext)
            if together and together.group(2) not in (None, code):
                together = None
            c = parse_clause(ctext[:together.start()] + ctext[together.end():] if together else ctext, "pre")
            b.why.extend(c.low)
            if c.bad:
                b.why.append("unreadable code: " + ", ".join(c.bad))
            if c.expr is None:
                if re.fullmatch(r"(?i)(?:pass(?:ed)?|taken|completed)(?:\s+in)?", ctext.strip()):
                    b.why.append("incomplete text")              # the summary row ends after "Pass in"
                    continue
                b.notes.append(_note(ctext))
                b.kinds.append((conn, "note"))
                last_kind = "note"
                continue
            if c.extra and not in_scope:
                b.notes.append(_note(ctext))
            full = FULL_CONCURRENT.search(ctext)
            if full and re.search(r"enrol\w*(?:\s+in)?\s+this\s+course", full.group(0)) \
                    and isinstance(c.expr, dict) and c.expr["op"] == "and":
                conc = set(_leaves(c.expr["args"][-1]))
            elif full:
                conc = set(_leaves(c.expr))
            elif cont and last_kind == "pre" and last_pre_full:
                conc = set(_leaves(c.expr))        # "Taken or concurrently taking A & B; or C & D": C and D too
            else:
                conc = set(CODE_RE.findall(" ".join(PARTIAL_CONCURRENT.findall(ctext))))
            if together:
                conc |= set(CODE_RE.findall(together.group(1)))
            last_pre_full = bool(full) or (cont and last_kind == "pre" and last_pre_full)
            b.parts.append(("sent" if sent_since_pre and conn != "or" else conn, c.expr, conc))
            b.kinds.append((conn, "pre"))
            last_kind, sent_since_pre = "pre", False
        elif kind == "ex":
            c = parse_clause(ctext, "ex")
            if c.bad:
                b.why.append("unreadable code: " + ", ".join(c.bad))
            b.why.extend(x for x in c.low if x.startswith("needs several"))
            e = c.expr
            if e is None:
                b.notes.append(_note(ctext))
                b.kinds.append((conn, "note"))
                last_kind = "note"
                continue
            # "Not for students who have passed A and B": both, or either? Kept as text.
            listed = re.search(CODE + r"\s*[,&/]\s*(?:" + CODE + r"|\d{4}\b)", ctext)
            both = (isinstance(e, dict) and e["op"] == "and" and not EX_START.match(ctext)
                    and not listed and len(re.findall(r"\bnot\b", ctext, re.I)) < 2)
            if both:
                b.notes.append("Not for students who have taken " + expr_text(e))
                b.why.append("exclusion 'A and B' is ambiguous")
            else:
                codes, groups = _ex_split(e, True)
                b.ex.extend(codes)
                b.notes.extend("Not for students who have taken " + expr_text(g) for g in groups)
            if c.extra and not in_scope:
                b.notes.append(_note(ctext))
            b.kinds.append((conn, "ex"))
            last_kind = "ex"
        else:
            if kind == "credit" and codes_here:
                b.why.append("credit requirement with named courses")
                # Best reading (the course stays low confidence): the courses the credits must include
                inc = INCLUDING.search(ctext)
                if inc and not N_OF_RE.search(ctext[inc.start():]):
                    ci = parse_clause(inc.group(1), "pre")
                    if ci.expr is not None and not ci.bad:
                        b.parts.append(("sent" if sent_since_pre and conn != "or" else conn, ci.expr, set()))
                        sent_since_pre = False
            elif kind == "note" and codes_here:
                neg = re.search(r"\bwho\s+have\s+not\s+(?:enrolled|taken|passed)(?:\s+in)?\s+([^;]*)", ctext)
                if neg:
                    b.ex.extend(_leaves(parse_clause(neg.group(1), "ex").expr))
                elif not (NOTE_CODES_OK.search(ctext) or SAME_YEAR.search(ctext) or own_label):
                    b.why.append("course codes in an unrecognised clause")
            if in_scope:                             # already part of its label's note
                b.kinds.append((conn, "note"))
                last_kind, last_note_raw = "note", ""
                continue
            n = _note(ctext)
            if not n or re.match(r"contact\b", n, re.I):
                continue
            # A note that continues the previous one ("Level 4 ... Module 1, or Level 4 ... Module 2",
            # "...; and major in CompSci/ DA") is joined back to it with the separator the text used.
            if kind == "note" and last_kind == "note" and b.notes and last_note_raw and (
                    conn == "or" or (re.match(r"[a-z]", ctext) and not PRE_START.match(ctext) and conn != "sent")):
                for sep in (", or ", " or ", " and ", " & ", "; and ", ", and ", "; ", ", ", " "):
                    if last_note_raw + sep + ctext in text:
                        break
                else:
                    sep = ", or " if conn == "or" else "; "
                last_note_raw = last_note_raw + sep + ctext
                b.notes[-1] = _note(last_note_raw)
            else:
                b.notes.append(n)
                last_note_raw = ctext
            b.kinds.append((conn, "note"))
            last_kind = "note"

    if scope and scope[1] is None:
        b.notes.append(_note(scope[2]))
    for k in range(1, len(b.kinds)):
        if b.kinds[k][0] == "or" and {b.kinds[k][1], b.kinds[k - 1][1]} == {"pre", "note"}:
            b.why.append("prerequisite has a non-course alternative")
    return b


def _fold(b):
    """Combine the prerequisite clauses of one body. Sentence breaks join with "and";
    inside a sentence "; and" / "; or" join as written."""
    sentences, cur = [], []
    for conn, expr, conc in b.parts:
        if cur and conn == "sent":
            sentences.append(cur)
            cur = []
        cur.append((conn, expr))
    sentences.append(cur)
    folded = []
    for s in sentences:
        conns = [c for c, _ in s[1:]]
        exprs = [e for _, e in s]
        if not conns or all(c in ("and", "sent") for c in conns):
            folded.append({"op": "and", "args": exprs})
        elif all(c == "or" for c in conns):
            folded.append({"op": "or", "args": exprs})
        else:
            if len(s) > 2:
                b.why.append("mixed and/or between clauses")
            groups, g = [], [exprs[0]]
            for c, e in zip(conns, exprs[1:]):
                if c == "or":
                    g.append(e)
                else:
                    groups.append(g)
                    g = [e]
            groups.append(g)
            folded.append({"op": "and", "args": [{"op": "or", "args": x} for x in groups]})
    expr = _flatten({"op": "and", "args": folded})
    conc = set()
    for _, _, c in b.parts:
        conc |= c
    return expr, conc


def parse_description(code, title, r):
    rec = {"pre": None, "preConcurrent": False, "ex": [], "notes": [], "conf": "high"}
    rest = re.sub(r"\s+", " ", r.replace(code, "")).strip(" .")
    if r.upper() in ("NIL", "N/A", "NA", "NONE", "") or not rest or rest.lower() == (title or "").strip().lower():
        return rec, []                    # empty, or only repeats the course's own code / title

    b = _parse_body(r, code)
    notes, why = b.notes, b.why
    if b.parts:
        pre, conc = _fold(b)
        if code in _leaves(pre):
            why.append("course lists itself as a prerequisite")
            pre = _flatten(_drop_leaf(pre, code))
        leaves = _leaves(pre)
        rec["pre"] = pre
        conc &= set(leaves)
        if conc:
            rec["preConcurrent"] = True
            if len(conc) < len(leaves):
                notes.append("Can be taken in the same semester: " + ", ".join(x for x in leaves if x in conc))

    ex = [x for i, x in enumerate(b.ex) if x != code and x not in b.ex[:i]]
    both = [x for x in ex if x in _leaves(rec["pre"])]
    if both:
        why.append("required and excluded: " + ", ".join(both))
        ex = [x for x in ex if x not in both]
    rec["ex"] = ex
    notes = [n for n in notes if n and not re.fullmatch(r"(?i)nil|n/?a|none", n)]
    rec["notes"] = [n for i, n in enumerate(notes) if n not in notes[:i]]
    rec["conf"] = "low" if why else "high"
    return rec, why


# =============================================================================================
# 5. Reading the workbook, writing the script, reporting.
# =============================================================================================

def read_rows(xlsx):
    try:
        import openpyxl
    except ImportError:
        sys.exit("openpyxl is needed: python3 -m pip install openpyxl")
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    header = [str(h or "").strip().upper() for h in next(rows)]
    try:
        ci, ti, di = header.index("COURSE CODE"), header.index("COURSE TITLE"), header.index("DESCRIPTION")
    except ValueError:
        sys.exit("Unexpected columns %r: need COURSE CODE, COURSE TITLE, DESCRIPTION" % header)
    out = []
    for row in rows:
        if not row or row[ci] is None or not str(row[ci]).strip():
            continue
        out.append((str(row[ci]).strip().upper(), clean_text(row[ti]), row[di]))
    return out


def build(xlsx):
    courses, reasons = {}, {}
    rows = read_rows(xlsx)
    titles = {t.lower() for _, t, _ in rows if t}
    for code, title, desc in rows:
        r = clean_text(desc)
        rec, why = parse_description(code, title, r)
        rec["notes"] = [n for n in rec["notes"] if n.lower() not in titles]
        courses[code] = {"t": title, "r": r, "pre": rec["pre"], "preConcurrent": rec["preConcurrent"],
                         "ex": rec["ex"], "notes": rec["notes"], "conf": rec["conf"]}
        reasons[code] = why
    return courses, reasons


def write_js(courses, out, generated):
    def js(v):
        return json.dumps(v, ensure_ascii=True, separators=(",", ":"))
    lines = [
        "// Generated by tools/build_course_data.py from data/Enrollment_Requirement_Summary.xlsx.",
        "// Do not edit by hand: update the workbook or the parser and run it again.",
        "window.COURSE_DATA = {",
        "  source: " + js(SOURCE_LABEL) + ",",
        "  generated: " + js(generated) + ",",
        "  count: %d," % len(courses),
        "  courses: {",
    ]
    codes = sorted(courses)
    for i, c in enumerate(codes):
        lines.append("    " + js(c) + ":" + js(courses[c]) + ("," if i < len(codes) - 1 else ""))
    lines += ["  }", "};", ""]
    Path(out).write_text("\n".join(lines), encoding="utf-8")


def report(courses, reasons):
    vals = list(courses.values())
    n = len(vals)
    high = sum(1 for c in vals if c["conf"] == "high")
    print("courses              %5d" % n)
    print("  conf high          %5d" % high)
    print("  conf low           %5d" % (n - high))
    print("  pre present        %5d" % sum(1 for c in vals if c["pre"] is not None))
    print("  preConcurrent      %5d" % sum(1 for c in vals if c["preConcurrent"]))
    print("  ex present         %5d" % sum(1 for c in vals if c["ex"]))
    print("  notes present      %5d" % sum(1 for c in vals if c["notes"]))
    tally = {}
    for why in reasons.values():
        for w in set(x.split(":")[0] for x in why):
            tally[w] = tally.get(w, 0) + 1
    if tally:
        print("low-confidence reasons (number of courses):")
        for w, k in sorted(tally.items(), key=lambda x: -x[1]):
            print("  %5d  %s" % (k, w))


def _or(*a):
    return {"op": "or", "args": list(a)}


def _and(*a):
    return {"op": "and", "args": list(a)}


# Fixed sample strings in the styles the summary uses: (text, pre, preConcurrent, ex, conf[, notes]).
# pre is compared exactly (None = no prerequisite); "{own}" stands for the course's own code.
SELFTEST = [
    ("Pass in COMP2119 or COMP2118; and MATH1853 or MATH2014 or MATH1013",
     _and(_or("COMP2119", "COMP2118"), _or("MATH1853", "MATH2014", "MATH1013")), False, [], "high"),
    ("Pass in (MATH2101 and MATH2211) or MATH2014", _or(_and("MATH2101", "MATH2211"), "MATH2014"), False, [], "high"),
    ("Pass in ENGG1340 or COMP2113 or COMP2123Mutually exclusive with: COMP2118",
     _or("ENGG1340", "COMP2113", "COMP2123"), False, ["COMP2118"], "high"),
    ("Pass in COMP1117 or ENGG1330, or already enrolled in these courses; Mutually exclusive with: ELEC2441",
     _or("COMP1117", "ENGG1330"), True, ["ELEC2441"], "high"),
    ("Pass in MATH1013 or (MATH1851 and MATH1853)Not for students who have passed MATH2822 or "
     "((MATH2101 or MATH2102) and MATH2211), or have already enrolled in these courses.",
     _or("MATH1013", _and("MATH1851", "MATH1853")), False, ["MATH2822"], "high"),
    ("Pass/already enrolled STAT3600/3907&Pass COMP1117/ENGG1330",
     _and(_or("STAT3600", "STAT3907"), _or("COMP1117", "ENGG1330")), True, [], "high"),
    ("(Passed in STAT2601) and (Pass or already enrolled in MATH3904)For BASc(AppliedAI) students only.",
     _and("STAT2601", "MATH3904"), True, [], "high"),
    ("Pass in ECON1210. Pass in MATH1009 or concurrent registration in MATH1009 or Pass in MATH1011",
     _and("ECON1210", _or("MATH1009", "MATH1011")), True, [], "high"),
    ("Pass in (MATH2101 Linear Algebra I and MATH2211 Multivariable Calculus) or (MATH2014 Multivariable "
     "Calculus and Linear Algebra)", _or(_and("MATH2101", "MATH2211"), "MATH2014"), False, [], "high"),
    ("Level 2 or above in Module 1 of HKDSE Mathematics or equivalent, or Pass in MATH1011",
     "MATH1011", False, [], "low"),
    ("Pass in ABCD1234 and EFGH5678 or IJKL9012", _and("ABCD1234", _or("EFGH5678", "IJKL9012")), False, [], "low"),
    ("Pass in ABCD1234 or ABCDE1234", "ABCD1234", False, [], "low"),
    # "any two of" cannot be written with and / or: no expression, the clause stays a note
    ("Pass in any two of the following courses: PHYS3350, PHYS3351, PHYS3450, PHYS3550", None, False, [], "low",
     ["Pass in any two of the following courses: PHYS3350, PHYS3351, PHYS3450, PHYS3550"]),
    ("Pass in (MATH1013 and any 1 of Level 2 MATH courses) or (MATH2014)", _or("MATH1013", "MATH2014"), False, [], "low"),
    ("Pass/enrolled in at least one of them: SDST3911, SDST4602, SDST4904",
     _or("SDST3911", "SDST4602", "SDST4904"), True, [], "high", []),
    ("Level 2 or above in Module 1 of HKDSE Mathematics or equivalent, or Pass in MATH1011, or take MATH1011 and "
     "{own} concurrently in the same semester.", "MATH1011", True, [], "low",
     ["Level 2 or above in Module 1 of HKDSE Mathematics or equivalent"]),
    ("Taken or concurrently taking LLAW2003 & LLAW2004 Criminal Law I&II; or LLAW2014 & LLAW2015",
     _or(_and("LLAW2003", "LLAW2004"), _and("LLAW2014", "LLAW2015")), True, [], "high", []),
    ("For UG student: Pass in MATH2401 For RPG student: No pre-requisite required.", "MATH2401", False, [], "high",
     ["For UG student: Pass in MATH2401", "For RPG student: No pre-requisite required"]),
    ("Passed in BBMS2005 Not for students who have already passed in BBMS4005 BPharm students can enroll without "
     "any requisites", "BBMS2005", False, ["BBMS4005"], "high", ["BPharm students can enroll without any requisites"]),
    ("You may add up to two fully online Common Core (CC) courses. And your enrollment must comply with the "
     "requirements of CC and your programme.", None, False, [], "high",
     ["You may add up to two fully online Common Core (CC) courses",
      "Your enrollment must comply with the requirements of CC and your programme"]),
    ("MATH1853 or MATH2014 or MATH1013; and COMP2119 or COMP2118 or COMP2502",
     _and(_or("MATH1853", "MATH2014", "MATH1013"), _or("COMP2119", "COMP2118", "COMP2502")), False, [], "high"),
    ("Pass in at least 24 crs of adv core/elective courses in BSc(ActuarSc) including (Pass in SDST3901 or "
     "SDST3909, or enrolled in either course; and only for Y3 or above students, and is exclusive with SDST4767 "
     "and SDST4798.", _or("SDST3901", "SDST3909"), False, ["SDST4767", "SDST4798"], "low"),
    ("Pass at least 24 cr in the programme; Not for enrolled in APAI3799 this academic year.≥yr3 students", None,
     False, [], "low", ["Pass at least 24 cr in the programme", "Not for enrolled in APAI3799 this academic year",
                        "≥yr3 students"]),
]


def selftest():
    failed = 0
    for i, (text, pre, conc, ex, conf, *notes) in enumerate(SELFTEST):
        own = "TEST%04d" % i
        rec, why = parse_description(own, "", clean_text(text.replace("{own}", own)))
        ok = rec["pre"] == pre and rec["preConcurrent"] == conc and rec["ex"] == ex and rec["conf"] == conf \
            and (not notes or rec["notes"] == notes[0])
        if not ok:
            failed += 1
            print("FAIL:", text, "\n  got:", json.dumps(rec), why)
    print("selftest: %d/%d passed" % (len(SELFTEST) - failed, len(SELFTEST)))
    return failed == 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xlsx", default=str(DEFAULT_XLSX), help="input workbook")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="output script")
    ap.add_argument("--date", default=datetime.date.today().isoformat(), help="value for 'generated'")
    ap.add_argument("--show", nargs="+", metavar="CODE", help="print parsed records; write nothing")
    ap.add_argument("--low", action="store_true", help="list low-confidence courses and why; write nothing")
    ap.add_argument("--selftest", action="store_true", help="run the grammar checks; write nothing")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    courses, reasons = build(a.xlsx)
    if a.show:
        for c in (x.upper() for x in a.show):
            if c not in courses:
                print(c, "is not in the summary")
                continue
            print(c, json.dumps(courses[c], ensure_ascii=False, indent=1))
            if reasons[c]:
                print("  low because:", "; ".join(reasons[c]))
        return 0
    if a.low:
        for c in sorted(courses):
            if courses[c]["conf"] == "low":
                print(c, "|", "; ".join(reasons[c]), "|", courses[c]["r"])
        return 0
    write_js(courses, a.out, a.date)
    report(courses, reasons)
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
