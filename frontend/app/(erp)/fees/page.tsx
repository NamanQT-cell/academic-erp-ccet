import Link from "next/link";
import { Settings2, Wallet, FileWarning } from "lucide-react";
import { Topbar } from "@/components/layout/topbar";

const SECTIONS = [
  {
    href: "/fees/structures",
    title: "Fee Structure Setup",
    description: "Define fee categories and configure amounts per course and semester.",
    icon: Settings2,
    enabled: true,
  },
  {
    href: "/fees/ledger",
    title: "Student Fee Ledger",
    description: "View a student's fee ledger and record payments.",
    icon: Wallet,
    enabled: true,
  },
  {
    href: "/fees/dues",
    title: "Dues Report",
    description: "See all students with pending dues for follow-up.",
    icon: FileWarning,
    enabled: false,
  },
];

export default function FeesPage() {
  return (
    <>
      <Topbar
        title="Fee Management"
        description="Configure fee structures, record payments, and track dues"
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