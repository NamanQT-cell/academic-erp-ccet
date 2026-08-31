import Link from "next/link";
import { UploadCloud, CalendarCheck, UserX, AlertOctagon } from "lucide-react";
import { Topbar } from "@/components/layout/topbar";

const SECTIONS = [
  {
    href: "/attendance/upload",
    title: "Bulk CSV Upload",
    description: "Upload a spreadsheet to mark attendance for an entire class at once.",
    icon: UploadCloud,
    enabled: true,
  },
  {
    href: "/attendance/daily",
    title: "Daily Marking",
    description: "Mark attendance for a class, subject by subject.",
    icon: CalendarCheck,
    enabled: false,
  },
  {
    href: "/attendance/absentees",
    title: "Absentee Report",
    description: "See who was absent on a specific date.",
    icon: UserX,
    enabled: false,
  },
  {
    href: "/attendance/defaulters",
    title: "Defaulter Report",
    description: "Students below the attendance threshold.",
    icon: AlertOctagon,
    enabled: false,
  },
];

export default function AttendancePage() {
  return (
    <>
      <Topbar
        title="Attendance"
        description="Mark, upload, and track student attendance"
      />
      <div className="px-8 py-6 max-w-3xl grid grid-cols-1 sm:grid-cols-2 gap-4">
        {SECTIONS.map((s) => {
          const Icon = s.icon;
          const content = (
            <div className="card p-5 h-full flex flex-col gap-3 transition-shadow hover:shadow-[var(--shadow-raised)]">
              <Icon className="w-5 h-5 text-[var(--color-navy-700)]" strokeWidth={1.75} />
              <div>
                <h3 className="font-display text-base font-600 text-[var(--color-navy-900)]">
                  {s.title}
                  {!s.enabled && (
                    <span className="ml-2 text-[0.625rem] uppercase tracking-wide bg-[var(--color-warmgray-100)] text-[var(--color-warmgray-500)] px-1.5 py-0.5 rounded-full align-middle">
                      Soon
                    </span>
                  )}
                </h3>
                <p className="text-sm text-[var(--color-warmgray-500)] mt-1">
                  {s.description}
                </p>
              </div>
            </div>
          );
          return s.enabled ? (
            <Link key={s.href} href={s.href}>
              {content}
            </Link>
          ) : (
            <div key={s.href} className="opacity-50 cursor-not-allowed">
              {content}
            </div>
          );
        })}
      </div>
    </>
  );
}