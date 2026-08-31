"""
app/services/timetable_generator.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Constraint-based timetable generator with 3-group lab rotation.

Lab rotation logic
───────────────────
If a semester has 3 lab subjects (e.g. DS Lab, DBMS Lab, Web Tech Lab),
the class is split into 3 groups (Grp-1, Grp-2, Grp-3). All groups have
lab during the SAME afternoon time slot, but on DIFFERENT subjects,
rotating across 3 days so every group does every lab exactly once:

         Mon (2-5pm)   Tue (2-5pm)   Wed (2-5pm)
Grp-1    DS Lab        DBMS Lab      Web Lab
Grp-2    DBMS Lab      Web Lab       DS Lab
Grp-3    Web Lab       DS Lab        DBMS Lab

This requires 3 different lab ROOMS to be free at the same time
(one per group) and 3 different faculty (one per lab subject, teaching
a different group each day).
"""

from __future__ import annotations
import random
from dataclasses import dataclass, field
from typing import Optional
from app.services.scheme_parser import Subject, SemesterScheme


DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

SLOTS = [
    "9:30-10:30", "10:30-11:30", "11:30-12:30", "12:30-13:30",
    "13:30-14:30",   # BREAK
    "14:30-15:30", "15:30-16:30", "16:30-17:30",
]
BREAK_SLOT_INDEX = 4
LAB_START_SLOT = 5          # afternoon, after break
LAB_DURATION = 3            # 3 consecutive hours: 14:30-17:30
MAX_THEORY_PER_DAY = 4

LECTURE_HALLS = ["LH-1", "LH-2", "LH-3", "LH-4", "LH-5"]
LAB_GROUPS = ["Grp-1", "Grp-2", "Grp-3"]

LAB_ROOM_POOL = {
    "CS":   ["CS Lab-1", "CS Lab-2", "CS Lab-3"],
    "EE":   ["EE Lab-1", "EE Lab-2"],
    "MECH": ["Mech Lab-1", "Workshop", "CAD Lab"],
    "PHY":  ["Physics Lab"],
    "CHEM": ["Chemistry Lab"],
    "DEFAULT": ["Lab-1", "Lab-2", "Lab-3"],
}


def _lab_room_category(subject_code: str, subject_name: str) -> str:
    code_upper = (subject_code + subject_name).upper()
    if any(kw in code_upper for kw in ["CS", "IT"]):
        return "CS"
    if any(kw in code_upper for kw in ["EE", "ELEC"]):
        return "EE"
    if any(kw in code_upper for kw in ["MEC", "WORK"]):
        return "MECH"
    if any(kw in code_upper for kw in ["ASP", "PHY"]):
        return "PHY"
    if any(kw in code_upper for kw in ["ASC", "CHEM"]):
        return "CHEM"
    return "DEFAULT"


@dataclass
class TimeSlot:
    day: str
    slot_index: int
    subject: Subject
    room: str
    group: Optional[str] = None
    duration: int = 1

    @property
    def time_str(self) -> str:
        return SLOTS[self.slot_index]

    @property
    def is_lab(self) -> bool:
        return self.subject.is_lab


@dataclass
class GeneratedTimetable:
    branch: str
    semester: int
    slots: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)

    def get_day_slots(self, day: str):
        return sorted([s for s in self.slots if s.day == day], key=lambda x: x.slot_index)


class ConflictTracker:
    """Tracks teacher/room bookings across ALL branches to prevent global clashes."""

    def __init__(self):
        self.teacher_bookings = {d: {s: set() for s in range(len(SLOTS))} for d in DAYS}
        self.room_bookings    = {d: {s: set() for s in range(len(SLOTS))} for d in DAYS}

    def is_teacher_free(self, teacher, day, slot):
        if not teacher:
            return True
        return teacher not in self.teacher_bookings[day][slot]

    def is_room_free(self, room, day, slot):
        return room not in self.room_bookings[day][slot]

    def book(self, teacher, room, day, slot):
        if teacher:
            self.teacher_bookings[day][slot].add(teacher)
        self.room_bookings[day][slot].add(room)

    def book_block(self, teacher, room, day, start, duration):
        for i in range(duration):
            if start + i < len(SLOTS):
                self.book(teacher, room, day, start + i)

    def is_block_free(self, teacher, room, day, start, duration):
        for i in range(duration):
            idx = start + i
            if idx >= len(SLOTS):
                return False
            if not self.is_teacher_free(teacher, day, idx):
                return False
            if not self.is_room_free(room, day, idx):
                return False
        return True


class TimetableGenerator:

    def __init__(self, conflict_tracker: Optional[ConflictTracker] = None):
        self.tracker = conflict_tracker or ConflictTracker()
        self._day_load: dict = {}
        self._assigned_hall: dict = {}   # branch_key -> fixed lecture hall

    def _get_or_assign_hall(self, branch_key: str) -> str:
        """
        Each branch+semester gets ONE fixed lecture hall for the whole
        semester — students don't move rooms between theory lectures.
        Only labs use different rooms (group rotation).
        """
        if branch_key not in self._assigned_hall:
            # Pick the first hall not already claimed by another branch+sem
            taken = set(self._assigned_hall.values())
            available = [h for h in LECTURE_HALLS if h not in taken]
            self._assigned_hall[branch_key] = available[0] if available else random.choice(LECTURE_HALLS)
        return self._assigned_hall[branch_key]

    def generate_all(self, schemes: list[SemesterScheme], faculty_map: dict) -> list[GeneratedTimetable]:
        return [self._generate_one(s, faculty_map) for s in schemes]

    def _generate_one(self, scheme: SemesterScheme, faculty_map: dict) -> GeneratedTimetable:
        tt = GeneratedTimetable(branch=scheme.branch, semester=scheme.semester)
        branch_key = f"{scheme.branch}-{scheme.semester}"
        self._day_load[branch_key] = {d: 0 for d in DAYS}

        # 1. Schedule labs first (they need fixed afternoon blocks + rotation)
        self._schedule_lab_rotation(scheme.lab_subjects, tt, faculty_map, branch_key)

        # 2. Build a flat list of all theory lecture instances needed
        theory_instances = []
        for subj in scheme.theory_subjects:
            for _ in range(subj.lectures_per_week):
                theory_instances.append(subj)
            for _ in range(subj.tutorials_per_week):
                theory_instances.append(subj)

        # 3. Fill lab-day mornings FIRST so no day is left with just
        #    1 period then 3 empty hours before the lab block.
        lab_days = sorted({s.day for s in tt.slots if s.is_lab})
        non_lab_days = [d for d in DAYS if d not in lab_days]

        random.shuffle(theory_instances)

        # Pass 1: fill lab-day mornings to capacity (4 periods: 0,1,2,3)
        remaining = []
        for subj in theory_instances:
            if any(self._day_load[branch_key][d] < MAX_THEORY_PER_DAY for d in lab_days):
                if self._schedule_theory_on_days(subj, tt, faculty_map, branch_key, lab_days):
                    continue
            remaining.append(subj)

        # Pass 2: fill remaining days with leftover theory
        for subj in remaining:
            self._schedule_theory_on_days(subj, tt, faculty_map, branch_key, DAYS)

        return tt

    def _schedule_theory_on_days(self, subj: Subject, tt: GeneratedTimetable,
                                  faculty_map: dict, branch_key: str,
                                  candidate_days: list[str]) -> bool:
        teacher = faculty_map.get(subj.code, "")
        # Use the ONE fixed hall assigned to this branch+semester
        room = self._get_or_assign_hall(branch_key)
        theory_slots = [0, 1, 2, 3, 5, 6]

        days = [d for d in candidate_days if self._day_load[branch_key][d] < MAX_THEORY_PER_DAY]
        if not days:
            return False

        days.sort(key=lambda d: -self._day_load[branch_key][d])

        for day in days:
            existing_for_day = sorted(
                s.slot_index for s in tt.slots if s.day == day and not s.is_lab
            )
            if existing_for_day:
                ordered_slots = sorted(
                    theory_slots,
                    key=lambda idx: min(abs(idx - e) for e in existing_for_day)
                )
            else:
                ordered_slots = theory_slots

            for slot_idx in ordered_slots:
                if slot_idx in existing_for_day:
                    continue
                if self.tracker.is_teacher_free(teacher, day, slot_idx) and \
                   self.tracker.is_room_free(room, day, slot_idx):
                    self.tracker.book(teacher, room, day, slot_idx)
                    self._day_load[branch_key][day] += 1
                    tt.slots.append(TimeSlot(day=day, slot_index=slot_idx, subject=subj, room=room))
                    return True
        return False

    def _schedule_lab_rotation(self, lab_subjects: list[Subject], tt: GeneratedTimetable,
                                faculty_map: dict, branch_key: str):
        """
        3-group rotation: if there are N lab subjects, pick N days.
        Each day, all 3 groups do labs simultaneously but on rotating subjects.

        Day 1: Grp1→LabA, Grp2→LabB, Grp3→LabC
        Day 2: Grp1→LabB, Grp2→LabC, Grp3→LabA
        Day 3: Grp1→LabC, Grp2→LabA, Grp3→LabB
        """
        if not lab_subjects:
            return

        n_labs = len(lab_subjects)
        n_groups = min(3, n_labs) if n_labs > 0 else 1
        groups = LAB_GROUPS[:n_groups] if n_labs >= 3 else LAB_GROUPS[:1]

        # If fewer than 3 labs, no rotation needed — just schedule each lab
        # for the whole class (no groups) in its own afternoon slot.
        if n_labs < 3:
            self._schedule_simple_labs(lab_subjects, tt, faculty_map, branch_key)
            return

        # Pick n_labs days for rotation (Mon-Fri, prefer not Saturday)
        available_days = DAYS[:-1]
        random.shuffle(available_days)
        rotation_days = available_days[:n_labs]

        # Build rotation matrix: day_index -> {group_index -> lab_index}
        # Using a simple cyclic rotation
        for day_idx, day in enumerate(rotation_days):
            for group_idx, group in enumerate(groups):
                lab_idx = (group_idx + day_idx) % n_labs
                subj = lab_subjects[lab_idx]
                teacher = faculty_map.get(subj.code, "")
                room_category = _lab_room_category(subj.code, subj.name)
                rooms = LAB_ROOM_POOL.get(room_category, LAB_ROOM_POOL["DEFAULT"])

                # Each group needs its OWN room at the same time slot
                room = rooms[group_idx % len(rooms)]

                scheduled = False
                # Try the preferred afternoon slot first, then alternatives
                for start in [LAB_START_SLOT] + list(range(LAB_START_SLOT, len(SLOTS) - LAB_DURATION + 1)):
                    if self.tracker.is_block_free(teacher, room, day, start, LAB_DURATION):
                        self.tracker.book_block(teacher, room, day, start, LAB_DURATION)
                        tt.slots.append(TimeSlot(
                            day=day, slot_index=start, subject=subj,
                            room=room, group=group, duration=LAB_DURATION,
                        ))
                        scheduled = True
                        break

                if not scheduled:
                    tt.conflicts.append(
                        f"Could not schedule lab rotation: {subj.name} for {group} "
                        f"on {day} — room/teacher clash"
                    )

    def _schedule_simple_labs(self, lab_subjects: list[Subject], tt: GeneratedTimetable,
                               faculty_map: dict, branch_key: str):
        """For < 3 labs, schedule without group rotation."""
        days = DAYS[:-1].copy()
        random.shuffle(days)

        for subj in lab_subjects:
            teacher = faculty_map.get(subj.code, "")
            room_category = _lab_room_category(subj.code, subj.name)
            rooms = LAB_ROOM_POOL.get(room_category, LAB_ROOM_POOL["DEFAULT"])
            scheduled = False

            for day in days:
                for room in rooms:
                    if self.tracker.is_block_free(teacher, room, day, LAB_START_SLOT, LAB_DURATION):
                        self.tracker.book_block(teacher, room, day, LAB_START_SLOT, LAB_DURATION)
                        tt.slots.append(TimeSlot(
                            day=day, slot_index=LAB_START_SLOT, subject=subj,
                            room=room, duration=LAB_DURATION,
                        ))
                        scheduled = True
                        break
                if scheduled:
                    days = [d for d in days if d != day]
                    break

            if not scheduled:
                tt.conflicts.append(f"Could not schedule lab: {subj.name}")




# ── Excel export ───────────────────────────────────────────────────────────

def export_to_excel(
    timetables: list[GeneratedTimetable],
    output_path: str,
    college_name: str = "Chandigarh College of Engg. & Technology (Degree Wing), Chd",
    session: str = "July-December 2026",
    faculty_map: dict = {},
):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)

    thin = Side(style="thin")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    header_fill  = PatternFill("solid", fgColor="1F3864")
    day_fill     = PatternFill("solid", fgColor="2E75B6")
    break_fill   = PatternFill("solid", fgColor="FFD966")
    lab_fill     = PatternFill("solid", fgColor="E2EFDA")
    theory_fill  = PatternFill("solid", fgColor="DEEAF1")
    white_font   = Font(color="FFFFFF", bold=True, size=9)
    normal_font  = Font(size=8)

    from openpyxl.cell.cell import MergedCell

    for tt in timetables:
        sheet_name = f"{tt.branch} Sem {tt.semester}"[:31]
        ws = wb.create_sheet(title=sheet_name)

        title = f"{college_name} — Time Table ({tt.branch} Sem {tt.semester}) ({session})"
        ws.merge_cells("A1:I1")
        ws["A1"] = title
        ws["A1"].font = Font(bold=True, size=11, color="FFFFFF")
        ws["A1"].fill = header_fill
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 30

        for col_idx, slot_time in enumerate(SLOTS, start=2):
            cell = ws.cell(row=2, column=col_idx, value=slot_time)
            cell.font = white_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border
        ws.row_dimensions[2].height = 25

        for row_offset, day in enumerate(DAYS):
            row_num = row_offset + 3
            day_cell = ws.cell(row=row_num, column=1, value=day)
            day_cell.font = Font(bold=True, size=9, color="FFFFFF")
            day_cell.fill = day_fill
            day_cell.alignment = Alignment(horizontal="center", vertical="center")
            day_cell.border = border

            day_slots = tt.get_day_slots(day)

            # Group lab slots by start time to combine multi-group display
            from collections import defaultdict
            slots_by_start = defaultdict(list)
            theory_by_idx = {}
            for s in day_slots:
                if s.is_lab:
                    slots_by_start[s.slot_index].append(s)
                else:
                    theory_by_idx[s.slot_index] = s

            for col_idx in range(len(SLOTS)):
                cell = ws.cell(row=row_num, column=col_idx + 2)

                # Skip cells already absorbed into a previous merge
                # (e.g. col_idx 6 when col_idx 5's lab spans 3 hours)
                if isinstance(cell, MergedCell):
                    continue

                cell.border = border
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

                if col_idx == BREAK_SLOT_INDEX:
                    cell.value = "Break"
                    cell.font = Font(bold=True, size=9)
                    cell.fill = break_fill
                    continue

                # Theory
                if col_idx in theory_by_idx:
                    ts = theory_by_idx[col_idx]
                    teacher = faculty_map.get(ts.subject.code, "")
                    teacher_str = f"\n{teacher}" if teacher else ""
                    cell.value = f"{ts.subject.name}{teacher_str}\n{ts.room}"
                    cell.font = normal_font
                    cell.fill = theory_fill
                    continue

                # Lab — check if this is the start of a lab block
                if col_idx in slots_by_start:
                    group_lines = []
                    for ts in sorted(slots_by_start[col_idx], key=lambda x: x.group or ""):
                        teacher = faculty_map.get(ts.subject.code, "")
                        teacher_str = f" ({teacher})" if teacher else ""
                        group_str = f"{ts.group}: " if ts.group else ""
                        group_lines.append(f"{group_str}{ts.subject.name}{teacher_str} [{ts.room}]")
                    cell.font = Font(size=7)
                    cell.fill = lab_fill

                    # Merge cells for lab duration FIRST, then write value
                    # to the top-left cell of the merged range (only cell
                    # in a merged range that accepts .value assignment)
                    duration = slots_by_start[col_idx][0].duration
                    if duration > 1 and col_idx + duration <= len(SLOTS):
                        try:
                            ws.merge_cells(
                                start_row=row_num, start_column=col_idx + 2,
                                end_row=row_num, end_column=col_idx + 1 + duration,
                            )
                        except Exception:
                            pass
                    cell.value = "\n".join(group_lines)
                    continue

                cell.value = ""

            ws.row_dimensions[row_num].height = 70

        ws.column_dimensions["A"].width = 12
        for col_idx in range(2, len(SLOTS) + 2):
            ws.column_dimensions[get_column_letter(col_idx)].width = 22

        if tt.conflicts:
            note_row = len(DAYS) + 4
            ws.cell(row=note_row, column=1, value="⚠ Scheduling Notes:")
            ws.cell(row=note_row, column=1).font = Font(bold=True, color="FF0000")
            for i, conflict in enumerate(tt.conflicts):
                ws.cell(row=note_row + 1 + i, column=1, value=conflict)

        sig_row = len(DAYS) + 4 + len(tt.conflicts) + 2
        ws.cell(row=sig_row, column=len(SLOTS), value="HOD, App. Science")
        ws.cell(row=sig_row, column=len(SLOTS)).font = Font(bold=True, size=9)

    wb.save(output_path)
    return output_path