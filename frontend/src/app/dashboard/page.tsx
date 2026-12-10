"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BriefcaseBusiness,
  FileText,
  FileUp,
  MessageSquareCode,
  Sparkles,
  Target,
} from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StatusUI";
import { api } from "@/lib/api";

export default function DashboardPage() {
  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: api.listResumes,
  });
  const jobsQuery = useQuery({
    queryKey: ["jobs"],
    queryFn: api.listJobs,
  });
  const matchesQuery = useQuery({
    queryKey: ["job-matches"],
    queryFn: api.listJobMatches,
  });

  const isLoading =
    resumesQuery.isLoading || jobsQuery.isLoading || matchesQuery.isLoading;
  const error = resumesQuery.error || jobsQuery.error || matchesQuery.error;

  const resumes = resumesQuery.data || [];
  const jobs = jobsQuery.data || [];
  const matches = matchesQuery.data || [];

  return (
    <AppShell
      title="Dashboard"
      subtitle="Follow the end-to-end workflow from resume upload to interview preparation."
    >
      {error && (
        <div className="mb-6">
          <ErrorAlert
            error={error}
            title="Failed to load dashboard"
            onRetry={() => {
              resumesQuery.refetch();
              jobsQuery.refetch();
              matchesQuery.refetch();
            }}
          />
        </div>
      )}

      {/* Guided Journey */}
      <section className="mb-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500">
          Core Workflow
        </h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              step: "1. Upload Resume",
              desc: "Upload PDF/DOCX or paste resume text.",
              href: "/resumes/upload",
              icon: FileUp,
            },
            {
              step: "2. Analyze Job Match",
              desc: "Enter a JD and inspect skill gaps & score.",
              href: "/job-match",
              icon: Target,
            },
            {
              step: "3. Optimize Resume",
              desc: "Review evidence-verified rewrites & approve.",
              href: "/optimization",
              icon: Sparkles,
            },
            {
              step: "4. Interview Prep",
              desc: "Practice technical, project & gap questions.",
              href: "/interview-prep",
              icon: MessageSquareCode,
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <Link
                key={card.href}
                href={card.href}
                className="group flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-4 transition hover:border-blue-300 hover:bg-blue-50/40"
              >
                <div>
                  <Icon className="h-5 w-5 text-blue-600" />
                  <h3 className="mt-2.5 text-sm font-semibold text-slate-900">
                    {card.step}
                  </h3>
                  <p className="mt-1 text-xs text-slate-600">{card.desc}</p>
                </div>
                <span className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-blue-600 group-hover:underline">
                  Open <ArrowRight className="h-3.5 w-3.5" />
                </span>
              </Link>
            );
          })}
        </div>
      </section>

      {isLoading ? (
        <LoadingState message="Loading your workspace..." />
      ) : (
        <div className="space-y-6">
          {/* Summary Stats */}
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-slate-500">
                <span className="text-xs font-semibold uppercase">Resumes</span>
                <FileText className="h-4 w-4 text-blue-600" />
              </div>
              <p className="mt-2 text-3xl font-bold text-slate-900">
                {resumes.length}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-slate-500">
                <span className="text-xs font-semibold uppercase">
                  Target Jobs
                </span>
                <BriefcaseBusiness className="h-4 w-4 text-blue-600" />
              </div>
              <p className="mt-2 text-3xl font-bold text-slate-900">
                {jobs.length}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-slate-500">
                <span className="text-xs font-semibold uppercase">
                  Analyzed Matches
                </span>
                <Target className="h-4 w-4 text-blue-600" />
              </div>
              <p className="mt-2 text-3xl font-bold text-slate-900">
                {matches.length}
              </p>
            </div>
          </div>

          {resumes.length === 0 ? (
            <EmptyState
              title="No resumes uploaded yet"
              description="Upload your PDF or DOCX resume to extract your structured profile and begin matching against jobs."
              actionLabel="Upload Your First Resume"
              actionHref="/resumes/upload"
            />
          ) : (
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-base font-semibold text-slate-900">
                    Your Resumes
                  </h2>
                  <Link
                    href="/resumes/upload"
                    className="text-xs font-medium text-blue-600 hover:underline"
                  >
                    + Upload new
                  </Link>
                </div>
                <ul className="divide-y divide-slate-100">
                  {resumes.slice(0, 5).map((r) => (
                    <li
                      key={r.id}
                      className="flex items-center justify-between py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-medium text-slate-900">{r.title}</p>
                        <p className="text-xs text-slate-500">
                          {r.original_filename || "Text resume"} •{" "}
                          {(r.file_type || "text").toUpperCase()}
                        </p>
                      </div>
                      <Link
                        href={`/analysis?resumeId=${r.id}`}
                        className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        Inspect
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-base font-semibold text-slate-900">
                    Recent Job Matches
                  </h2>
                  <Link
                    href="/job-match"
                    className="text-xs font-medium text-blue-600 hover:underline"
                  >
                    Analyze match
                  </Link>
                </div>
                {matches.length === 0 ? (
                  <p className="text-sm text-slate-500">
                    No job match analyses yet. Head to{" "}
                    <Link
                      href="/job-match"
                      className="font-medium text-blue-600 hover:underline"
                    >
                      Job Match
                    </Link>{" "}
                    to analyze your resume against a target job.
                  </p>
                ) : (
                  <ul className="divide-y divide-slate-100">
                    {matches.slice(0, 5).map((m) => {
                      const job = jobs.find((j) => j.id === m.job_id);
                      return (
                        <li
                          key={m.id}
                          className="flex items-center justify-between py-2.5 text-sm"
                        >
                          <div>
                            <p className="font-medium text-slate-900">
                              {job ? job.title : "Target Job"}
                            </p>
                            <p className="text-xs text-slate-500">
                              {m.missing_skills?.length || 0} missing skills
                            </p>
                          </div>
                          <span className="rounded-full bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700">
                            {m.match_score ?? 0}% match
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}
