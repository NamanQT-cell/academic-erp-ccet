"""
app/routers/timetable_gen.py
Uses FastAPI BackgroundTasks + polling approach.
Upload saves file, starts background parse, returns immediately.
Frontend polls /timetable-gen/status/{scheme_id} until done.
"""
from __future__ import annotations
import uuid, tempfile, json, subprocess, sys, threading
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

router = APIRouter(prefix="/timetable-gen", tags=["Auto Timetable Generator"])

UPLOAD_DIR = Path(tempfile.gettempdir()) / "tt_gen" / "uploads"
OUTPUT_DIR = Path(tempfile.gettempdir()) / "tt_gen" / "outputs"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

BACKEND_ROOT = str(Path(__file__).parent.parent.parent)

_jobs: dict[str, dict] = {}
_schemes: dict[str, dict] = {}

# Track parse jobs: scheme_id -> "pending"|"done"|"error"
_parse_status: dict[str, dict] = {}

PARSER_SCRIPT = '''
import sys, json
sys.path.insert(0, sys.argv[1])
from app.services.scheme_parser import parse_scheme_pdf
branch = sys.argv[4] if sys.argv[4] != "None" else None
schemes = parse_scheme_pdf(sys.argv[2], target_semester_parity=sys.argv[3], target_branch=branch)
result = []
for s in schemes:
    result.append({
        "branch": s.branch, "semester": s.semester, "year": s.year,
        "subjects": [{"code": sub.code, "name": sub.name, "type": sub.subject_type,
                      "L": sub.lectures_per_week, "T": sub.tutorials_per_week,
                      "P": sub.practicals_per_week} for sub in s.subjects]
    })
print(json.dumps(result))
'''

def _write_parser_script() -> str:
    p = OUTPUT_DIR / "parser_script.py"
    p.write_text(PARSER_SCRIPT, encoding="utf-8")
    return str(p)


def _parse_in_background(scheme_id: str, pdf_path: str, parity: str, branch,
                          filename: str, academic_year: str):
    """Runs in a plain thread — not async, no event loop issues."""
    _parse_status[scheme_id] = {"status": "pending", "message": "Parsing PDF..."}
    try:
        script = _write_parser_script()
        result = subprocess.run(
            [sys.executable, script, BACKEND_ROOT, pdf_path, parity, str(branch)],
            capture_output=True, text=True, timeout=120, cwd=BACKEND_ROOT,
        )
        if result.returncode != 0:
            _parse_status[scheme_id] = {
                "status": "error",
                "message": result.stderr[-300:] or "Parser failed"
            }
            return

        output = result.stdout.strip()
        if not output:
            _parse_status[scheme_id] = {"status": "error", "message": "Parser returned no output"}
            return

        raw_schemes = json.loads(output)
        if not raw_schemes:
            _parse_status[scheme_id] = {"status": "error", "message": "No subjects found in PDF"}
            return

        for s in raw_schemes:
            s["theory_count"] = sum(1 for sub in s["subjects"] if sub["type"] != "lab")
            s["lab_count"]    = sum(1 for sub in s["subjects"] if sub["type"] == "lab")

        _schemes[scheme_id] = {
            "id": scheme_id, "filename": filename, "branch": "AUTO",
            "academic_year": academic_year, "semester_parity": parity,
            "parsed_at": datetime.now().isoformat(),
            "file_path": pdf_path, "schemes": raw_schemes,
        }
        _parse_status[scheme_id] = {
            "status": "done",
            "message": f"Found {len(raw_schemes)} semester(s)",
            "scheme_id": scheme_id,
            "branches_found": list({s["branch"] for s in raw_schemes}),
            "semesters_found": sorted({s["semester"] for s in raw_schemes}),
            "total_subjects": sum(len(s["subjects"]) for s in raw_schemes),
            "schemes": raw_schemes,
        }
    except Exception as e:
        _parse_status[scheme_id] = {"status": "error", "message": str(e)}


@router.post("/upload-scheme", status_code=status.HTTP_202_ACCEPTED)
async def upload_scheme(
    file: UploadFile = File(...),
    branch: str = Form(default="AUTO"),
    academic_year: str = Form(default="2026-2027"),
    semester_parity: str = Form(default="AUTO"),
):
    """
    Upload PDF — returns immediately with scheme_id.
    Poll GET /timetable-gen/status/{scheme_id} until status == 'done'.
    """
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are accepted")

    scheme_id = str(uuid.uuid4())
    save_path = UPLOAD_DIR / f"{scheme_id}_{file.filename.replace(' ', '_')}"
    content = await file.read()
    save_path.write_bytes(content)

    parity = ("odd" if datetime.now().month >= 7 else "even") if semester_parity == "AUTO" else semester_parity
    target_branch = None if branch == "AUTO" else branch

    # Start parsing in background thread — returns immediately
    t = threading.Thread(
        target=_parse_in_background,
        args=(scheme_id, str(save_path), parity, target_branch, file.filename, academic_year),
        daemon=True,
    )
    t.start()

    return {
        "success": True,
        "message": "Upload received — parsing started",
        "data": {
            "scheme_id": scheme_id,
            "status": "pending",
            "poll_url": f"/timetable-gen/status/{scheme_id}",
        },
    }


@router.get("/status/{scheme_id}")
async def get_parse_status(scheme_id: str):
    """Poll this endpoint until status == 'done' or 'error'."""
    if scheme_id not in _parse_status:
        raise HTTPException(404, "Scheme ID not found")
    return {"success": True, "data": _parse_status[scheme_id]}


@router.get("/schemes")
async def list_schemes():
    return {
        "success": True,
        "message": f"{len(_schemes)} scheme(s) uploaded",
        "data": [
            {
                "id": v["id"], "filename": v["filename"],
                "semester_parity": v["semester_parity"],
                "parsed_at": v["parsed_at"],
                "branches_found": [s["branch"] for s in v["schemes"]],
                "semesters_found": [s["semester"] for s in v["schemes"]],
            }
            for v in _schemes.values()
        ],
    }


@router.post("/generate", status_code=status.HTTP_201_CREATED)
async def generate_timetables(body: dict):
    scheme_ids   = body.get("scheme_ids", [])
    college_name = body.get("college_name", "Chandigarh College of Engg. & Technology")
    session      = body.get("session", "July-December 2026")
    faculty_map  = body.get("faculty_map", {})

    if not scheme_ids:
        raise HTTPException(400, "Provide at least one scheme_id")

    from app.services.scheme_parser import SemesterScheme, Subject
    from app.services.timetable_generator import TimetableGenerator, export_to_excel, ConflictTracker

    all_schemes = []
    for sid in scheme_ids:
        if sid not in _schemes:
            raise HTTPException(404, f"Scheme not found: {sid}")
        for s in _schemes[sid]["schemes"]:
            subjects = [
                Subject(
                    code=sub["code"], name=sub["name"], subject_type=sub["type"],
                    lectures_per_week=sub["L"], tutorials_per_week=sub["T"],
                    practicals_per_week=sub["P"], semester=s["semester"],
                    branch=s["branch"], year=s["year"],
                )
                for sub in s["subjects"]
            ]
            all_schemes.append(SemesterScheme(
                branch=s["branch"], semester=s["semester"],
                year=s["year"], subjects=subjects,
            ))

    if not all_schemes:
        raise HTTPException(422, "No schemes to generate from")

    try:
        tracker    = ConflictTracker()
        gen        = TimetableGenerator(conflict_tracker=tracker)
        timetables = gen.generate_all(all_schemes, faculty_map)
    except Exception as e:
        raise HTTPException(500, f"Generation failed: {str(e)}")

    job_id   = str(uuid.uuid4())
    out_path = OUTPUT_DIR / f"timetable_{job_id}.xlsx"

    try:
        export_to_excel(
            timetables=timetables, output_path=str(out_path),
            college_name=college_name, session=session, faculty_map=faculty_map,
        )
    except Exception as e:
        raise HTTPException(500, f"Excel export failed: {str(e)}")

    all_conflicts = [
        f"{tt.branch} Sem {tt.semester}: {c}"
        for tt in timetables for c in tt.conflicts
    ]

    _jobs[job_id] = {
        "id": job_id, "created_at": datetime.now().isoformat(),
        "scheme_ids": scheme_ids, "session": session,
        "output_path": str(out_path),
        "timetables_generated": len(timetables),
        "conflicts": all_conflicts, "status": "completed",
    }

    return {
        "success": True,
        "message": f"Generated {len(timetables)} timetable(s)",
        "data": {
            "job_id": job_id,
            "timetables_generated": len(timetables),
            "sheets": [f"{tt.branch} Sem {tt.semester}" for tt in timetables],
            "conflicts": all_conflicts,
            "conflict_count": len(all_conflicts),
            "download_url": f"/timetable-gen/download/{job_id}",
        },
    }


@router.get("/download/{job_id}")
async def download_timetable(job_id: str):
    if job_id not in _jobs:
        raise HTTPException(404, "Job not found")
    job = _jobs[job_id]
    out_path = Path(job["output_path"])
    if not out_path.exists():
        raise HTTPException(404, "Output file not found")
    return FileResponse(
        path=str(out_path),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=f"timetable_{job['session'].replace(' ','_').replace('-','_')}.xlsx",
    )


@router.get("/jobs")
async def list_jobs():
    return {"success": True, "data": list(_jobs.values())}