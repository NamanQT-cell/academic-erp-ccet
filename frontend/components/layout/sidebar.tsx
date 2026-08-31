"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  GraduationCap,
  Users,
  Wallet,
  CalendarCheck,
  CalendarClock,
  UserCog,
  Award,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils/cn";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  enabled: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/students", label: "Admissions", icon: Users, enabled: true },
  { href: "/fees", label: "Fee Management", icon: Wallet, enabled: true },
  { href: "/attendance", label: "Attendance", icon: CalendarCheck, enabled: true },
  { href: "/timetable", label: "Timetable", icon: CalendarClock, enabled: true },
  { href: "/faculty", label: "Faculty & Courses", icon: UserCog, enabled: true },
  { href: "/alumni", label: "Alumni", icon: Award, enabled: false },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-60 shrink-0 bg-[var(--color-navy-900)] text-[var(--color-paper)] min-h-screen flex flex-col">
      <div className="px-5 py-6 flex items-center gap-2.5 border-b border-white/10">
        <GraduationCap className="w-6 h-6 text-[var(--color-paper)]" strokeWidth={1.75} />
        <div>
          <div className="font-display text-[1.05rem] leading-tight font-600">
            Academic ERP
          </div>
          <div className="text-[0.6875rem] text-white/50 tracking-wide">
            Registrar&apos;s Office
          </div>
        </div>
      </div>

      <nav className="flex-1 py-4">
        <ul className="space-y-0.5 px-2.5">
          {NAV_ITEMS.map((item) => {
            const active = pathname.startsWith(item.href);
            const Icon = item.icon;

            const content = (
              <span
                className={cn(
                  "group flex items-center gap-3 px-3 py-2.5 rounded-[3px] text-sm font-medium transition-colors relative",
                  active
                    ? "bg-white/10 text-white"
                    : item.enabled
                    ? "text-white/65 hover:bg-white/5 hover:text-white"
                    : "text-white/30 cursor-not-allowed"
                )}
              >
                {/* Ledger-tab active indicator */}
                {active && (
                  <span className="absolute left-0 top-1/2 -translate-y-1/2 w-[3px] h-5 bg-[var(--color-brick)] rounded-r" />
                )}
                <Icon className="w-4 h-4 shrink-0" strokeWidth={1.75} />
                <span>{item.label}</span>
                {!item.enabled && (
                  <span className="ml-auto text-[0.625rem] uppercase tracking-wide bg-white/10 text-white/40 px-1.5 py-0.5 rounded-full">
                    Soon
                  </span>
                )}
              </span>
            );

            return (
              <li key={item.href}>
                {item.enabled ? (
                  <Link href={item.href}>{content}</Link>
                ) : (
                  <div aria-disabled="true">{content}</div>
                )}
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="px-5 py-4 border-t border-white/10 text-[0.6875rem] text-white/40">
        CSE · ECE · MECH · CIVIL
      </div>
    </aside>
  );
}