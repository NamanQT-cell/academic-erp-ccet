"""
app/services/scheme_parser.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Parses PU Chandigarh scheme PDFs — handles 3 different table formats:

Format A (CSE-style):   Code | Name | L-T-P (dash notation e.g. 3-1-0)
Format B (1st year):    Course Code | Course Name | Option | L | T | P | Credits
Format C (Mech-style):  Code | Name | Cat | LTP (compact e.g. 300) | Cr
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Optional
import pdfplumber


@dataclass
class Subject:
    code: str
    name: str
    subject_type: str
    lectures_per_week: int
    tutorials_per_week: int
    practicals_per_week: int
    semester: int
    branch: str
    year: int

    @property
    def is_lab(self) -> bool:
        return self.subject_type == "lab" or self.practicals_per_week > 0

    @property
    def weekly_slots_needed(self) -> int:
        if self.is_lab:
            return self.practicals_per_week
        return self.lectures_per_week + self.tutorials_per_week


@dataclass
class SemesterScheme:
    branch: str
    semester: int
    year: int
    subjects: list = field(default_factory=list)

    @property
    def theory_subjects(self):
        return [s for s in self.subjects if not s.is_lab]

    @property
    def lab_subjects(self):
        return [s for s in self.subjects if s.is_lab]


# ── Helpers ────────────────────────────────────────────────────────────────

def _clean(val) -> str:
    if val is None:
        return ""
    return str(val).replace('\n', ' ').strip()


def _is_valid_code(code: str) -> bool:
    code = code.replace(' ', '').replace('\n', '').strip()
    return bool(re.match(r'^[A-Z]{2,6}\s*X?\d{2,4}[A-Za-z]?$', code))


def _parse_ltp_dash(s: str) -> Optional[tuple[int,int,int]]:
    """Parse '3-1-0' or '3–0–3' notation."""
    m = re.search(r'(\d+)\s*[-–]\s*(\d+)\s*[-–]\s*(\d+)', str(s))
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    return None


def _parse_ltp_compact(s: str) -> Optional[tuple[int,int,int]]:
    """Parse compact '300' or '003' or '310' notation (Mech format)."""
    s = str(s).strip()
    if re.match(r'^\d{3}$', s):
        return int(s[0]), int(s[1]), int(s[2])
    return None


def _detect_semester(text: str) -> Optional[int]:
    word_map = {
        "first": 1, "second": 2, "third": 3, "fourth": 4,
        "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
        "1st": 1, "2nd": 2, "3rd": 3, "4th": 4,
        "5th": 5, "6th": 6, "7th": 7, "8th": 8,
    }
    # "Semester: Third" or "Semester: 3"
    m = re.search(r'Semester[:\s]+(\w+)', text, re.IGNORECASE)
    if m:
        val = m.group(1).lower().strip(':').strip()
        if val in word_map:
            return word_map[val]
        try:
            return int(val)
        except ValueError:
            pass
    # "3rd Semester" or "3rd to 8th Semester"
    m2 = re.search(r'(\d)[a-z]{0,2}\s+Semester', text, re.IGNORECASE)
    if m2:
        return int(m2.group(1))
    # "3rd Semester" heading at start of page
    m3 = re.search(r'^(\d+)[a-z]{0,2}\s+Semester', text.strip(), re.IGNORECASE | re.MULTILINE)
    if m3:
        return int(m3.group(1))
    return None


def _detect_year(text: str) -> Optional[int]:
    word_map = {"first": 1, "second": 2, "third": 3, "fourth": 4}
    m = re.search(r'Year[:\s]+(\w+)', text, re.IGNORECASE)
    if m:
        return word_map.get(m.group(1).lower())
    return None


def _detect_branch(text: str) -> str:
    t = text.upper()
    if "COMPUTER SCIENCE" in t or "B.E. CSE" in t:
        return "CSE"
    if "ELECTRONICS AND COMM" in t or "ELECTRONICS & COMM" in t or "ECE" in t:
        return "ECE"
    if "MECHANICAL" in t:
        return "MECH"
    if "CIVIL" in t:
        return "CIVIL"
    if "INFORMATION TECH" in t:
        return "IT"
    if "ELECTRICAL AND ELEC" in t or "ELECTRICAL & ELEC" in t or "EEE" in t:
        return "EEE"
    if "BIOTECH" in t:
        return "BIOTECH"
    return "COMMON"


def _find_taught_codes(pdf) -> set:
    """Collect course codes that have a real detail/syllabus page."""
    taught = set()
    pat = re.compile(r'Code\s+([A-Z]{2,6}\s*X?\s*\d{2,4}[A-Za-z]?)\s+Semester', re.IGNORECASE)
    for page in pdf.pages:
        text = page.extract_text() or ""
        if "Title" in text[:50] and "L T P" in text[:400]:
            m = pat.search(text)
            if m:
                taught.add(m.group(1).replace(" ", "").upper())
    return taught


# ── Format A: CSE-style (L-T-P dash notation) ─────────────────────────────

def _parse_format_a(table: list, semester: int, branch: str, year: int) -> list[Subject]:
    """Handles: Code | Name | ... | 3-1-0 | ... (CSE/ECE style with dash LTP)"""
    subjects = []
    seen = set()
    pending_code = ""
    pending_name = ""

    skip_words = {'Assessment', 'Scheme', 'Theory', 'Practical', 'Internal',
                  'University', 'Contact', 'Credits', 'Total', 'L-T-P',
                  'hrs/week', 'Examination', 'Teaching', 'Practic'}

    for row in table:
        cells = [_clean(c) for c in row]
        if not any(cells):
            continue

        code = ""
        name = ""
        ltp = None

        # Find course code
        for cell in cells:
            candidate = cell.replace('\n', '').replace(' ', '')
            if _is_valid_code(candidate):
                code = candidate
                break

        # Find LTP (dash format)
        for cell in cells:
            parsed = _parse_ltp_dash(cell)
            if parsed and sum(parsed) <= 15:
                ltp = parsed
                break

        # Find name — look for the longest non-code, non-numeric cell
        best_name = ""
        for cell in cells:
            clean = cell.replace('\n', ' ').strip()
            if (len(clean) > len(best_name)
                    and not _is_valid_code(clean.replace(' ', ''))
                    and not re.match(r'^[\d\s\-–*#\.]+$', clean)
                    and not any(kw in clean for kw in skip_words)
                    and clean.lower() not in ('l-t-p', 'l t p', 'hrs', 'credit')):
                best_name = clean
        if best_name:
            name = best_name

        # Handle multiline: code found but no LTP yet
        if code and not ltp:
            pending_code = code
            if name:
                pending_name = name
            continue

        # Continuation row: LTP found but no code — use pending
        if not code and ltp and pending_code:
            code = pending_code
            if not name and pending_name:
                name = pending_name
            pending_code = ""
            pending_name = ""

        # Continuation row with just extra name text
        if not code and not ltp and pending_code and name:
            pending_name = (pending_name + " " + name).strip()
            continue

        if not code or not ltp:
            continue

        l, t, p = ltp
        if l + t + p == 0 or l + t + p > 20:
            pending_code = ""
            pending_name = ""
            continue

        if not name and pending_name:
            name = pending_name
        if not name:
            name = code

        pending_code = ""
        pending_name = ""

        if any(kw in name.lower() for kw in ['industrial training', 'total']):
            continue

        stype = "lab" if p > 0 and l == 0 else "theory"

        if code not in seen:
            seen.add(code)
            subjects.append(Subject(
                code=code, name=name, subject_type=stype,
                lectures_per_week=l, tutorials_per_week=t, practicals_per_week=p,
                semester=semester, branch=branch, year=year,
            ))

    return subjects


# ── Format B: 1st-year style (separate L, T, P columns) ───────────────────

def _parse_format_b(table: list, semester: int, branch: str, year: int) -> list[Subject]:
    """
    1st-year format:
    _ | Code | _ | _ | Name | _ | _ | Option | _ | _ | L | _ | _ | T | _ | _ | P | ...
    Columns: 1=code, 4=name, 7=option, 10=L, 13=T, 16=P
    """
    subjects = []
    seen = set()

    # Auto-detect column positions from header rows
    code_col = 1
    name_col = 4
    opt_col  = 7
    l_col    = 10
    t_col    = 13
    p_col    = 16

    for row in table[:3]:
        cells = [_clean(c) for c in row]
        for i, cell in enumerate(cells):
            cl = cell.lower()
            if 'course code' in cl:
                code_col = i + 1  # code is usually 1 col after header
            if 'course name' in cl:
                name_col = i + 1
            if cl in ('l',) and i > 8:
                l_col = i
            if cl in ('t',) and i > l_col:
                t_col = i
            if cl in ('p',) and i > t_col:
                p_col = i

    for row in table:
        cells = [_clean(c) for c in row]
        if not any(cells):
            continue

        # Get code — try col 1 first, then scan
        code = ""
        for ci in [1, 0, 2]:
            if ci < len(cells):
                candidate = cells[ci].replace(' ', '').replace('\n', '')
                if _is_valid_code(candidate):
                    code = candidate
                    break
        if not code:
            for cell in cells:
                candidate = cell.replace(' ', '').replace('\n', '')
                if _is_valid_code(candidate):
                    code = candidate
                    break
        if not code:
            continue

        # Skip total rows
        if code.lower() == 'total':
            continue

        # Get name
        name = ""
        for ni in [4, 3, 5]:
            if ni < len(cells) and len(cells[ni]) > 3:
                name = cells[ni]
                break

        # Get option (Theory/Practical)
        opt = ""
        for oi in [7, 6, 8]:
            if oi < len(cells) and cells[oi].lower() in ('theory', 'practical'):
                opt = cells[oi].lower()
                break
        if not opt:
            for cell in cells:
                if cell.lower() in ('theory', 'practical'):
                    opt = cell.lower()
                    break

        # Get L, T, P from their columns
        def safe_int(val: str) -> int:
            try:
                v = int(val)
                return v if 0 <= v <= 10 else 0
            except (ValueError, TypeError):
                return 0

        l = safe_int(cells[l_col]) if l_col < len(cells) else 0
        t = safe_int(cells[t_col]) if t_col < len(cells) else 0
        p = safe_int(cells[p_col]) if p_col < len(cells) else 0

        # Fallback: if opt is known but LTP all zero, derive from option
        if l + t + p == 0 and opt:
            nums = [safe_int(c) for c in cells if re.match(r'^\d+$', c) and safe_int(c) <= 6]
            if opt == 'theory' and len(nums) >= 1:
                l = nums[0]
                t = nums[1] if len(nums) > 1 else 0
            elif opt == 'practical' and nums:
                p = nums[0]

        if l + t + p == 0:
            continue

        stype = "lab" if opt == 'practical' or (p > 0 and l == 0) else "theory"

        if not name:
            name = code

        if any(kw in name.lower() for kw in ['industrial training', 'total']):
            continue

        if code not in seen:
            seen.add(code)
            subjects.append(Subject(
                code=code, name=name, subject_type=stype,
                lectures_per_week=l, tutorials_per_week=t, practicals_per_week=p,
                semester=semester, branch=branch, year=year,
            ))

    return subjects


# ── Format C: Mech-style (compact LTP like 300/003) ───────────────────────

def _parse_format_c(table: list, semester: int, branch: str, year: int) -> list[Subject]:
    """
    Handles Mech format:
    No | Code | Name | Cat | LTP (compact 300/003) | Cr | ...
    """
    subjects = []
    seen = set()

    for row in table:
        cells = [_clean(c) for c in row]
        if not any(cells):
            continue

        code = name = ""
        ltp = None

        # Find code
        for cell in cells:
            if _is_valid_code(cell.replace(' ', '')):
                code = cell.replace(' ', '')
                break

        # Find compact LTP
        for cell in cells:
            parsed = _parse_ltp_compact(cell)
            if parsed and sum(parsed) > 0:
                ltp = parsed
                break

        # Also try dash format as fallback
        if not ltp:
            for cell in cells:
                parsed = _parse_ltp_dash(cell)
                if parsed and sum(parsed) > 0:
                    ltp = parsed
                    break

        if not code or not ltp:
            continue

        l, t, p = ltp
        if l + t + p == 0 or l + t + p > 15:
            continue

        # Find name
        skip = {'DC', 'DE', 'OE', 'LC', 'Cat', 'Category', 'Int', 'Ext', 'Tot',
                'Theory', 'Practical', 'Total', 'Assessment', 'Scheme', 'Teaching',
                'Examination', 'No', 'Cr', 'Credits', 'Subject', 'Name', 'Code'}
        for cell in cells:
            if (len(cell) > 4
                    and not _is_valid_code(cell.replace(' ', ''))
                    and not re.match(r'^[\d\s\-–*#]+$', cell)
                    and cell not in skip
                    and not re.match(r'^\d{3}$', cell)):
                name = cell
                break

        if not name:
            name = code

        if 'project' in name.lower() and p > 4:
            continue
        if 'industrial' in name.lower():
            continue

        stype = "lab" if p > 0 and l == 0 else "theory"

        if code not in seen:
            seen.add(code)
            subjects.append(Subject(
                code=code, name=name, subject_type=stype,
                lectures_per_week=l, tutorials_per_week=t, practicals_per_week=p,
                semester=semester, branch=branch, year=year,
            ))

    return subjects


# ── Detect table format ────────────────────────────────────────────────────

def _parse_format_d(table: list, semester: int, branch: str, year: int) -> list[Subject]:
    """
    Civil format:
    Sr | Code | Course Title | L | T | P | Hrs | Credit | ...
    Fixed columns: 1=code, 2=name, 3=L, 4=T, 5=P
    """
    subjects = []
    seen = set()

    def safe_int(val):
        try:
            v = int(str(val).strip())
            return v if 0 <= v <= 10 else 0
        except (ValueError, TypeError):
            return 0

    for row in table:
        cells = [_clean(c) for c in row]
        if not any(cells):
            continue

        # Need at least 6 columns
        if len(cells) < 6:
            continue

        # Get code from col 1
        code = cells[1].replace(' ', '').replace('\n', '') if len(cells) > 1 else ""
        if not _is_valid_code(code):
            # Try col 0
            code = cells[0].replace(' ', '').replace('\n', '') if cells[0] else ""
            if not _is_valid_code(code):
                continue

        # Skip header/total rows
        if code.lower() in ('total', 'code', 'sr', 'no'):
            continue

        # Get name from col 2
        name = cells[2].replace('\n', ' ').strip() if len(cells) > 2 else ""

        # Get L T P from cols 3, 4, 5
        l = safe_int(cells[3]) if len(cells) > 3 else 0
        t = safe_int(cells[4]) if len(cells) > 4 else 0
        p = safe_int(cells[5]) if len(cells) > 5 else 0

        if l + t + p == 0 or l + t + p > 15:
            continue

        if not name:
            name = code

        if any(kw in name.lower() for kw in ['total', 'industrial']):
            continue

        stype = "lab" if p > 0 and l == 0 else "theory"

        if code not in seen:
            seen.add(code)
            subjects.append(Subject(
                code=code, name=name, subject_type=stype,
                lectures_per_week=l, tutorials_per_week=t, practicals_per_week=p,
                semester=semester, branch=branch, year=year,
            ))

    return subjects


def _detect_format(table: list, page_text: str) -> str:
    """Detect which format a table uses."""
    sample = []
    for row in table[:5]:
        for cell in row:
            if cell:
                sample.append(_clean(cell))
    sample_text = " ".join(sample)

    # Count dash-notation LTP (e.g. 3-1-0) — strong signal for Format A
    dash_count = sum(1 for s in sample if re.search(r'\d[-–]\d[-–]\d', s))
    if dash_count >= 1:
        return "A"

    # Format B: 1st-year style — "Hours per week" in page text
    if 'Hours per week' in page_text:
        return "B"

    # Format C: Mech compact — 3-digit LTP values like 300, 003
    compact_count = sum(1 for s in sample if re.match(r'^\d{3}$', s) and int(s) <= 600)
    if compact_count >= 2:
        return "C"

    # Format D: Civil style — separate L T P columns, no dash
    has_ltp_headers = ('L' in sample and 'T' in sample and 'P' in sample)
    if has_ltp_headers:
        return "D"

    return "A"


# ── Main parser ────────────────────────────────────────────────────────────

def parse_scheme_pdf(
    pdf_path: str,
    target_semester_parity: str = "odd",
    target_branch: Optional[str] = None,
    verify_with_detail_pages: bool = True,
) -> list[SemesterScheme]:
    odd_sems  = {1, 3, 5, 7}
    even_sems = {2, 4, 6, 8}
    target_sems = odd_sems if target_semester_parity == "odd" else even_sems

    schemes: dict[str, SemesterScheme] = {}
    current_branch = target_branch or "COMMON"
    current_semester = None
    current_year = None

    with pdfplumber.open(pdf_path) as pdf:
        taught_codes = _find_taught_codes(pdf) if verify_with_detail_pages else None

        for page in pdf.pages:
            text = page.extract_text() or ""

            # Update branch
            if not target_branch:
                detected = _detect_branch(text)
                if detected != "COMMON":
                    current_branch = detected

            # Update semester
            sem = _detect_semester(text)
            if sem is not None:
                current_semester = sem

            # Update year
            yr = _detect_year(text)
            if yr is not None:
                current_year = yr

            if current_semester is None or current_semester not in target_sems:
                continue

            # Skip pages without scheme content
            scheme_kw = ['L T P', 'L-T-P', 'LTP', 'Hours per week', 'Course Code',
                         'Credits', 'Internal Assessment', 'Teaching Scheme']
            if not any(kw in text for kw in scheme_kw):
                continue

            # Skip elective option pages
            if (re.search(r'Elective[-\s]+(I|II|III|IV|V|VI)\s*\*?\s*$', text[:200], re.MULTILINE)
                    and 'Year:' not in text[:200]):
                continue

            tables = page.extract_tables()
            if not tables:
                continue

            for table in tables:
                if len(table) < 3:
                    continue

                fmt = _detect_format(table, text)
                if fmt == "B":
                    subjects = _parse_format_b(table, current_semester, current_branch, current_year or 1)
                elif fmt == "C":
                    subjects = _parse_format_c(table, current_semester, current_branch, current_year or 1)
                elif fmt == "D":
                    subjects = _parse_format_d(table, current_semester, current_branch, current_year or 1)
                else:
                    subjects = _parse_format_a(table, current_semester, current_branch, current_year or 1)

                if subjects:
                    key = f"{current_branch}-{current_semester}"
                    if key not in schemes:
                        schemes[key] = SemesterScheme(
                            branch=current_branch,
                            semester=current_semester,
                            year=current_year or 1,
                        )
                    existing = {s.code for s in schemes[key].subjects}
                    for s in subjects:
                        if s.code in existing:
                            continue
                        if (verify_with_detail_pages and taught_codes
                                and not s.is_lab and s.code not in taught_codes):
                            continue
                        schemes[key].subjects.append(s)
                        existing.add(s.code)

    result = list(schemes.values())

    # Safety fallback
    if verify_with_detail_pages and result:
        total = sum(len(s.subjects) for s in result)
        if total == 0:
            return parse_scheme_pdf(
                pdf_path, target_semester_parity, target_branch,
                verify_with_detail_pages=False,
            )

    return result


if __name__ == "__main__":
    import sys
    path   = sys.argv[1] if len(sys.argv) > 1 else "test.pdf"
    parity = sys.argv[2] if len(sys.argv) > 2 else "odd"
    schemes = parse_scheme_pdf(path, parity)
    for s in schemes:
        print(f"\n{s.branch} Sem {s.semester} ({len(s.subjects)} subjects):")
        for sub in s.subjects:
            print(f"  [{sub.subject_type:6}] {sub.code:12} {sub.name[:40]:40} "
                  f"L{sub.lectures_per_week}T{sub.tutorials_per_week}P{sub.practicals_per_week}")