"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BriefcaseBusiness,
  Compass,
  FileSearch,
  FileUp,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareCode,
  Sparkles,
  X,
} from "lucide-react";

import { RequireAuth, useAuth } from "@/lib/auth";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/resumes/upload", label: "Resume Upload", icon: FileUp },
  { href: "/analysis", label: "Resume Analysis", icon: FileSearch },
  { href: "/job-match", label: "Job Match", icon: BriefcaseBusiness },
  { href: "/optimization", label: "Optimization", icon: Sparkles },
  { href: "/interview-prep", label: "Interview Prep", icon: MessageSquareCode },
  { href: "/versions", label: "Resume Versions", icon: History },
];

export function AppShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <RequireAuth>
      <div className="min-h-screen bg-slate-50 lg:flex">
        {/* Desktop Sidebar */}
        <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-white lg:flex">
          <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-5">
            <Compass className="h-6 w-6 text-blue-600" />
            <span className="text-lg font-bold tracking-tight text-slate-900">
              CareerPilot <span className="text-blue-600">2.0</span>
            </span>
          </div>
          <nav className="flex-1 space-y-1 p-3">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                    active
                      ? "bg-blue-50 text-blue-700"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
          <div className="border-t border-slate-200 p-4">
            <div className="mb-3 truncate">
              <p className="truncate text-sm font-semibold text-slate-900">
                {user?.full_name}
              </p>
              <p className="truncate text-xs text-slate-500">{user?.email}</p>
            </div>
            <button
              type="button"
              onClick={logout}
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </aside>

        {/* Mobile Header & Drawer */}
        <div className="flex flex-1 flex-col">
          <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:hidden">
            <Link href="/dashboard" className="flex items-center gap-2">
              <Compass className="h-5 w-5 text-blue-600" />
              <span className="font-bold text-slate-900">CareerPilot 2.0</span>
            </Link>
            <button
              type="button"
              onClick={() => setMobileOpen((prev) => !prev)}
              aria-label="Toggle navigation"
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100"
            >
              {mobileOpen ? (
                <X className="h-5 w-5" />
              ) : (
                <Menu className="h-5 w-5" />
              )}
            </button>
          </header>

          {mobileOpen && (
            <div className="border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
              <nav className="space-y-1">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium ${
                        active
                          ? "bg-blue-50 text-blue-700"
                          : "text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
              <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3">
                <span className="truncate text-xs text-slate-600">
                  {user?.email}
                </span>
                <button
                  type="button"
                  onClick={logout}
                  className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700"
                >
                  Sign Out
                </button>
              </div>
            </div>
          )}

          <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
            <div className="mb-6">
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                {title}
              </h1>
              {subtitle && (
                <p className="mt-1 text-sm text-slate-600">{subtitle}</p>
              )}
            </div>
            {children}
          </main>
        </div>
      </div>
    </RequireAuth>
  );
}
