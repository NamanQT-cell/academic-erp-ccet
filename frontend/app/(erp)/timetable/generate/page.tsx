"use client";

/**
 * app/(erp)/timetable/generate/page.tsx
 * Auto Timetable Generator Portal — polling version.
 */

import { useState, useCallback } from "react";
import { useDropzone } from "react-dropzone";
import {
  Upload, FileText, CheckCircle2, AlertTriangle,
  ChevronRight, ChevronLeft, Download, Loader2,
  RefreshCw, BookOpen, FlaskConical, GraduationCap,
  X, Info,
} from "lucide-react";
import { Topbar } from "@/components/layout/topbar";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

interface ParsedSubject {
  code: string; name: string; type: string;
  L: number; T: number; P: number;
}
interface ParsedScheme {
  branch: string; semester: number; year: number;
  theory_count: number; lab_count: number;
  subjects: ParsedSubject[];
}
interface UploadedScheme {
  scheme_id: string; filename: string;
  semester_parity: string;
  branches_found: string[]; semesters_found: number[];
  total_subjects: number; schemes: ParsedScheme[];
}
interface GenerationResult {
  job_id: string; timetables_generated: number;
  sheets: string[]; conflicts: string[]; conflict_count: number;
  download_url: string;
}

const STEPS = ["Upload Schemes", "Review Subjects", "Configure & Generate", "Download"];

function StepBar({ current }: { current: number }) {
  return (
    <div className="flex items-center gap-0 mb-8 flex-wrap">
      {STEPS.map((label, i) => (
        <div key={i} className="flex items-center">
          <div className={`flex items-center gap-2 px-3 py-1.5 rounded text-sm font-medium transition-colors ${
            i < current ? "text-emerald-600"
              : i === current ? "text-[var(--color-navy-900)] bg-[var(--color-navy-50)] border border-[var(--color-navy-200)]"
              : "text-[var(--color-muted)]"
          }`}>
            <span className={`w-5 h-5 rounded-full text-xs flex items-center justify-center font-bold ${
              i < current ? "bg-emerald-600 text-white"
                : i === current ? "bg-[var(--color-navy-900)] text-white"
                : "bg-[var(--color-border)] text-[var(--color-muted)]"
            }`}>
              {i < current ? "✓" : i + 1}
            </span>
            {label}
          </div>
          {i < STEPS.length - 1 && (
            <ChevronRight className="w-4 h-4 text-[var(--color-border)] mx-1" />
          )}
        </div>
      ))}
    </div>
  );
}

/** Poll /status/{id} until done or error */
async function pollUntilDone(schemeId: string, onProgress?: (msg: string) => void): Promise<UploadedScheme> {
  const maxAttempts = 60; // 60 * 3s = 3 min max
  for (let i = 0; i < maxAttempts; i++) {
    await new Promise((r) => setTimeout(r, 3000));
    const res = await fetch(`${API}/timetable-gen/status/${schemeId}`);
    const json = await res.json();
    const data = json.data;

    if (data.status === "done") {
      return {
        scheme_id: data.scheme_id,
        filename: "",
        semester_parity: data.schemes?.[0] ? (data.semesters_found?.[0] % 2 === 1 ? "odd" : "even") : "odd",
        branches_found: data.branches_found,
        semesters_found: data.semesters_found,
        total_subjects: data.total_subjects,
        schemes: data.schemes,
      };
    }
    if (data.status === "error") {
      throw new Error(data.message ?? "Parsing failed");
    }
    onProgress?.(`Parsing… (${(i + 1) * 3}s elapsed)`);
  }
  throw new Error("Parsing timed out after 3 minutes");
}

export default function TimetableGeneratorPage() {
  const [step, setStep] = useState(0);
  const [uploadedSchemes, setUploadedSchemes] = useState<UploadedScheme[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [semesterParity, setSemesterParity] = useState<"odd" | "even" | "AUTO">("AUTO");
  const [facultyMap, setFacultyMap] = useState<Record<string, string>>({});
  const [collegeName, setCollegeName] = useState("Chandigarh College of Engg. & Technology (Degree Wing), Chd");
  const [session, setSession] = useState("July-December 2026");
  const [generating, setGenerating] = useState(false);
  const [genError, setGenError] = useState("");
  const [result, setResult] = useState<GenerationResult | null>(null);

  const onDrop = useCallback(async (acceptedFiles: File[]) => {
    setUploadError("");
    setUploading(true);

    for (const file of acceptedFiles) {
      try {
        setUploadProgress(`Uploading ${file.name}…`);
        const formData = new FormData();
        formData.append("file", file);
        formData.append("branch", "AUTO");
        formData.append("semester_parity", semesterParity);

        // Step 1: Upload (returns immediately with scheme_id)
        const res = await fetch(`${API}/timetable-gen/upload-scheme`, {
          method: "POST",
          body: formData,
        });

        const json = await res.json();
        if (!res.ok) {
          setUploadError(json.detail ?? json.error ?? "Upload failed");
          continue;
        }

        const schemeId: string = json.data.scheme_id;
        setUploadProgress(`Parsing ${file.name}… (this takes ~15 seconds)`);

        // Step 2: Poll until parsing is done
        const parsed = await pollUntilDone(schemeId, setUploadProgress);
        parsed.filename = file.name;

        setUploadedSchemes((prev) => [...prev, parsed]);

        // Pre-populate faculty map
        for (const scheme of parsed.schemes) {
          for (const subj of scheme.subjects) {
            setFacultyMap((prev) => ({ ...prev, [subj.code]: prev[subj.code] ?? "" }));
          }
        }
        setUploadProgress("");
      } catch (e: unknown) {
        const err = e as { message?: string };
        setUploadError(err?.message ?? "Upload or parsing failed");
      }
    }
    setUploading(false);
    setUploadProgress("");
  }, [semesterParity]);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { "application/pdf": [".pdf"] },
    multiple: true,
  });

  async function handleGenerate() {
    setGenError("");
    setGenerating(true);
    try {
      const res = await fetch(`${API}/timetable-gen/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scheme_ids: uploadedSchemes.map((s) => s.scheme_id),
          college_name: collegeName,
          session,
          faculty_map: facultyMap,
        }),
      });
      const json = await res.json();
      if (!res.ok) { setGenError(json.detail ?? json.error ?? "Generation failed"); return; }
      setResult(json.data);
      setStep(3);
    } catch {
      setGenError("Network error during generation");
    } finally {
      setGenerating(false);
    }
  }

  async function handleDownload() {
    if (!result) return;
    const a = document.createElement("a");
    a.href = `${API}${result.download_url}`;
    a.download = `timetable_${session.replace(/ /g, "_")}.xlsx`;
    a.click();
  }

  const allSubjects = uploadedSchemes.flatMap((s) => s.schemes.flatMap((sc) => sc.subjects));
  const uniqueSubjects = Array.from(new Map(allSubjects.map((s) => [s.code, s])).values());

  return (
    <>
      <Topbar
        title="Auto Timetable Generator"
        description="Upload scheme PDFs → auto-generate conflict-free timetables for all branches"
      />
      <div className="px-8 py-6 max-w-4xl">
        <StepBar current={step} />

        {/* STEP 0: Upload */}
        {step === 0 && (
          <div className="space-y-5">
            <div className="card p-5">
              <h3 className="font-display text-base font-600 text-[var(--color-navy-900)] mb-3">Upload one PDF per branch</h3>
              <div className="grid grid-cols-2 gap-3 text-sm">
                {[
                  { label: "1st Year Common", desc: "All 4 branches share 1st year" },
                  { label: "CSE Scheme", desc: "Semesters 3–8" },
                  { label: "ECE Scheme", desc: "Semesters 3–8" },
                  { label: "MECH Scheme", desc: "Semesters 3–8" },
                  { label: "CIVIL Scheme", desc: "Semesters 3–8" },
                ].map((item) => (
                  <div key={item.label} className="flex items-start gap-2 bg-[var(--color-canvas)] rounded p-2.5">
                    <FileText className="w-4 h-4 text-[var(--color-navy-900)] shrink-0 mt-0.5" />
                    <div>
                      <div className="font-medium text-[var(--color-ink)]">{item.label}</div>
                      <div className="text-xs text-[var(--color-muted)]">{item.desc}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="card p-5">
              <h3 className="font-display text-sm font-600 text-[var(--color-navy-900)] mb-3">Session</h3>
              <div className="flex gap-3">
                {[
                  { value: "odd",  label: "July – December",  desc: "Odd sems: 1, 3, 5, 7" },
                  { value: "even", label: "January – June",   desc: "Even sems: 2, 4, 6, 8" },
                  { value: "AUTO", label: "Auto-detect",      desc: "Based on current month" },
                ].map((opt) => (
                  <button key={opt.value}
                    onClick={() => setSemesterParity(opt.value as "odd" | "even" | "AUTO")}
                    className={`flex-1 text-left border rounded p-3 transition-colors ${
                      semesterParity === opt.value
                        ? "border-[var(--color-navy-900)] bg-[var(--color-navy-50)]"
                        : "border-[var(--color-border)] hover:border-[var(--color-navy-900)]"
                    }`}>
                    <div className="font-medium text-sm text-[var(--color-ink)]">{opt.label}</div>
                    <div className="text-xs text-[var(--color-muted)] mt-0.5">{opt.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            <div {...getRootProps()} className={`border-2 border-dashed rounded-lg p-10 text-center cursor-pointer transition-colors ${
              isDragActive
                ? "border-[var(--color-navy-900)] bg-[var(--color-navy-50)]"
                : "border-[var(--color-border)] hover:border-[var(--color-navy-900)] hover:bg-[var(--color-canvas)]"
            }`}>
              <input {...getInputProps()} />
              {uploading ? (
                <div className="flex flex-col items-center gap-3">
                  <Loader2 className="w-8 h-8 text-[var(--color-navy-900)] animate-spin" />
                  <p className="text-sm text-[var(--color-muted)]">{uploadProgress || "Uploading and parsing…"}</p>
                  <p className="text-xs text-[var(--color-muted)]">Please wait — parsing a 100+ page PDF takes ~15 seconds</p>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-3">
                  <Upload className="w-10 h-10 text-[var(--color-muted)]" />
                  <p className="text-base font-medium text-[var(--color-ink)]">Drop scheme PDFs here</p>
                  <p className="text-sm text-[var(--color-muted)]">or click to browse — upload multiple PDFs at once</p>
                </div>
              )}
            </div>

            {uploadError && (
              <div className="flex items-center gap-2 text-sm text-rose-600 bg-rose-50 border border-rose-200 rounded px-4 py-2.5">
                <AlertTriangle className="w-4 h-4 shrink-0" />{uploadError}
              </div>
            )}

            {uploadedSchemes.length > 0 && (
              <div className="card overflow-hidden">
                <div className="px-4 py-2.5 bg-[var(--color-canvas)] border-b border-[var(--color-border)] text-xs font-semibold uppercase tracking-wide text-[var(--color-muted)]">
                  Uploaded & Parsed
                </div>
                {uploadedSchemes.map((s) => (
                  <div key={s.scheme_id} className="px-4 py-3 border-b border-[var(--color-border)] last:border-0">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                        <span className="text-sm font-medium text-[var(--color-ink)]">{s.filename}</span>
                      </div>
                      <button onClick={() => setUploadedSchemes((p) => p.filter((x) => x.scheme_id !== s.scheme_id))}
                        className="text-[var(--color-muted)] hover:text-rose-600">
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <div className="flex gap-2 mt-1.5 flex-wrap">
                      {s.branches_found.map((b) => (
                        <span key={b} className="text-xs bg-sky-50 text-sky-700 border border-sky-200 rounded px-2 py-0.5">{b}</span>
                      ))}
                      {s.semesters_found.map((sem) => (
                        <span key={sem} className="text-xs bg-violet-50 text-violet-700 border border-violet-200 rounded px-2 py-0.5">Sem {sem}</span>
                      ))}
                      <span className="text-xs text-[var(--color-muted)]">{s.total_subjects} subjects</span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="flex justify-end">
              <button onClick={() => setStep(1)} disabled={uploadedSchemes.length === 0} className="btn btn-primary">
                Next: Review Subjects <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}

        {/* STEP 1: Review */}
        {step === 1 && (
          <div className="space-y-5">
            <div className="card p-4 bg-sky-50 border-sky-200 text-sm text-sky-800 flex items-start gap-2">
              <Info className="w-4 h-4 shrink-0 mt-0.5" />
              Assign faculty names below — optional but enables teacher clash detection across branches.
            </div>

            {uploadedSchemes.flatMap((u) => u.schemes).map((sc) => (
              <div key={`${sc.branch}-${sc.semester}`} className="card overflow-hidden">
                <div className="px-4 py-2.5 bg-[var(--color-canvas)] border-b border-[var(--color-border)] flex items-center gap-3">
                  <GraduationCap className="w-4 h-4 text-[var(--color-navy-900)]" />
                  <span className="font-semibold text-sm text-[var(--color-navy-900)]">
                    {sc.branch} — Semester {sc.semester}
                  </span>
                  <span className="text-xs text-[var(--color-muted)] ml-auto">
                    {sc.theory_count} theory · {sc.lab_count} labs
                  </span>
                </div>
                <div className="divide-y divide-[var(--color-border)]">
                  {sc.subjects.map((subj) => (
                    <div key={subj.code} className="flex items-center gap-3 px-4 py-2.5">
                      <div className="shrink-0">
                        {subj.type === "lab"
                          ? <FlaskConical className="w-3.5 h-3.5 text-emerald-600" />
                          : <BookOpen className="w-3.5 h-3.5 text-sky-600" />}
                      </div>
                      <span className="text-xs font-mono text-[var(--color-muted)] w-20 shrink-0">{subj.code}</span>
                      <span className="text-sm text-[var(--color-ink)] flex-1 min-w-0 truncate">{subj.name}</span>
                      <span className="text-xs text-[var(--color-muted)] w-16 shrink-0">L{subj.L} T{subj.T} P{subj.P}</span>
                      <input
                        type="text"
                        placeholder="Faculty name (optional)"
                        value={facultyMap[subj.code] ?? ""}
                        onChange={(e) => setFacultyMap((p) => ({ ...p, [subj.code]: e.target.value }))}
                        className="input-field !py-1 !text-xs w-48 shrink-0"
                      />
                    </div>
                  ))}
                </div>
              </div>
            ))}

            <div className="flex justify-between">
              <button onClick={() => setStep(0)} className="btn btn-secondary"><ChevronLeft className="w-4 h-4" /> Back</button>
              <button onClick={() => setStep(2)} className="btn btn-primary">Next: Configure <ChevronRight className="w-4 h-4" /></button>
            </div>
          </div>
        )}

        {/* STEP 2: Configure & Generate */}
        {step === 2 && (
          <div className="space-y-5">
            <div className="card p-5 space-y-4">
              <h3 className="font-display text-base font-600 text-[var(--color-navy-900)]">College & Session</h3>
              <div>
                <label className="block text-xs font-medium text-[var(--color-ink)] mb-1">College Name</label>
                <input className="input-field" value={collegeName} onChange={(e) => setCollegeName(e.target.value)} />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--color-ink)] mb-1">Session</label>
                <input className="input-field" value={session} onChange={(e) => setSession(e.target.value)} placeholder="July-December 2026" />
              </div>
            </div>

            <div className="card p-5">
              <h3 className="font-display text-sm font-600 text-[var(--color-navy-900)] mb-3">Summary</h3>
              <div className="grid grid-cols-3 gap-3 mb-4">
                <div className="text-center p-3 rounded bg-[var(--color-canvas)]">
                  <div className="text-2xl font-display font-600 text-[var(--color-ink)]">
                    {uploadedSchemes.flatMap((s) => s.schemes).length}
                  </div>
                  <div className="text-xs text-[var(--color-muted)]">Timetables</div>
                </div>
                <div className="text-center p-3 rounded bg-[var(--color-canvas)]">
                  <div className="text-2xl font-display font-600 text-[var(--color-ink)]">{uniqueSubjects.length}</div>
                  <div className="text-xs text-[var(--color-muted)]">Subjects</div>
                </div>
                <div className="text-center p-3 rounded bg-[var(--color-canvas)]">
                  <div className="text-2xl font-display font-600 text-[var(--color-ink)]">
                    {Object.values(facultyMap).filter(Boolean).length}
                  </div>
                  <div className="text-xs text-[var(--color-muted)]">Faculty assigned</div>
                </div>
              </div>
              <div className="space-y-1">
                {uploadedSchemes.flatMap((s) => s.schemes).map((sc) => (
                  <div key={`${sc.branch}-${sc.semester}`} className="flex items-center gap-2 text-sm">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    {sc.branch} — Semester {sc.semester}
                    <span className="text-xs text-[var(--color-muted)]">({sc.theory_count} theory, {sc.lab_count} labs)</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="card p-4 bg-amber-50 border-amber-200 text-sm text-amber-800 flex items-start gap-2">
              <Info className="w-4 h-4 shrink-0 mt-0.5" />
              Generator ensures: no teacher double-booked, no room double-booked, labs get afternoon blocks, theory spread across the week.
            </div>

            {genError && (
              <div className="flex items-center gap-2 text-sm text-rose-600 bg-rose-50 border border-rose-200 rounded px-4 py-2.5">
                <AlertTriangle className="w-4 h-4 shrink-0" />{genError}
              </div>
            )}

            <div className="flex justify-between">
              <button onClick={() => setStep(1)} className="btn btn-secondary"><ChevronLeft className="w-4 h-4" /> Back</button>
              <button onClick={handleGenerate} disabled={generating} className="btn btn-primary">
                {generating
                  ? <><Loader2 className="w-4 h-4 animate-spin" /> Generating…</>
                  : <><RefreshCw className="w-4 h-4" /> Generate All Timetables</>}
              </button>
            </div>
          </div>
        )}

        {/* STEP 3: Download */}
        {step === 3 && result && (
          <div className="space-y-5">
            <div className="card p-6 text-center">
              <CheckCircle2 className="w-14 h-14 text-emerald-500 mx-auto mb-3" />
              <h3 className="font-display text-xl font-600 text-[var(--color-navy-900)]">Timetables Generated!</h3>
              <p className="text-sm text-[var(--color-muted)] mt-1">
                {result.timetables_generated} timetables created for {session}
              </p>
              <div className="flex flex-wrap gap-2 justify-center mt-4">
                {result.sheets.map((sheet) => (
                  <span key={sheet} className="text-xs bg-sky-50 text-sky-700 border border-sky-200 rounded px-2.5 py-1">{sheet}</span>
                ))}
              </div>
              <button onClick={handleDownload} className="btn btn-primary mt-5 mx-auto">
                <Download className="w-4 h-4" /> Download Excel Timetables
              </button>
            </div>

            {result.conflicts.length > 0 && (
              <div className="card p-5">
                <div className="flex items-center gap-2 text-amber-700 font-semibold text-sm mb-3">
                  <AlertTriangle className="w-4 h-4" />
                  {result.conflict_count} scheduling note{result.conflict_count !== 1 ? "s" : ""}
                </div>
                <div className="space-y-1.5">
                  {result.conflicts.map((c, i) => (
                    <div key={i} className="text-xs bg-amber-50 border border-amber-200 rounded px-3 py-1.5 text-amber-800">{c}</div>
                  ))}
                </div>
              </div>
            )}

            <div className="flex justify-between">
              <button onClick={() => { setStep(0); setUploadedSchemes([]); setResult(null); }} className="btn btn-secondary">
                <RefreshCw className="w-4 h-4" /> Start Over
              </button>
              <button onClick={handleDownload} className="btn btn-primary">
                <Download className="w-4 h-4" /> Download Again
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  );
}