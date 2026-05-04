"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Sparkles,
  Activity,
  Settings,
  Film,
  CreditCard,
  Shield,
} from "lucide-react";
import clsx from "clsx";

const NAV = [
  { href: "/",         label: "Dashboard",    icon: LayoutDashboard },
  { href: "/create",   label: "Create Video", icon: Sparkles },
  { href: "/jobs",     label: "Jobs",         icon: Activity },
  { href: "/usage",    label: "Usage",        icon: CreditCard },
  { href: "/settings", label: "Settings",     icon: Settings },
  { href: "/admin",    label: "Admin",        icon: Shield },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <>
      {/* Desktop sidebar */}
      <aside className="hidden md:flex w-56 shrink-0 bg-surface border-r border-border flex-col">
        <SidebarContent pathname={pathname} />
      </aside>

      {/* Mobile bottom nav — show first 4 items to avoid overflow */}
      <nav className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-surface border-t border-border flex items-center justify-around px-2 py-2">
        {NAV.slice(0, 5).map(({ href, label, icon: Icon }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={clsx(
                "flex flex-col items-center gap-0.5 px-2 py-1.5 rounded-lg text-xs font-medium transition-colors",
                active ? "text-accent" : "text-slate-500 hover:text-slate-300"
              )}
            >
              <Icon className="w-5 h-5" />
              <span>{label}</span>
            </Link>
          );
        })}
      </nav>
    </>
  );
}

function SidebarContent({ pathname }: { pathname: string }) {
  return (
    <>
      {/* Logo */}
      <div className="flex items-center gap-2.5 px-5 py-5 border-b border-border">
        <div className="w-7 h-7 rounded-lg bg-accent flex items-center justify-center">
          <Film className="w-4 h-4 text-white" />
        </div>
        <span className="font-bold text-slate-100 text-sm tracking-tight">
          AI Video
        </span>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-3 py-4 space-y-0.5">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={clsx(
                "flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors",
                active
                  ? "bg-accent/10 text-accent"
                  : "text-slate-400 hover:text-slate-200 hover:bg-surface-2"
              )}
            >
              <Icon className="w-4 h-4 shrink-0" />
              {label}
            </Link>
          );
        })}
      </nav>

      {/* Footer */}
      <div className="px-5 py-4 border-t border-border">
        <p className="text-xs text-slate-600">AI Video Generator v1.0</p>
      </div>
    </>
  );
}
