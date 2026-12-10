"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, Database, Loader2 } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StatusUI";
import { api } from "@/lib/api";

function ResumeAnalysisContent() {
  const searchParams = useSearchParams();
  const initialResumeId = searchParams.get("resumeId") || "";
  const [selectedResumeId, setSelectedResumeId] = useState(initialResumeId);

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: api.listResumes,
  });

  useEffect(() => {
    if (!selectedResumeId && resumesQuery.data && resumesQuery.data.length > 0) {
      setSelectedResumeId(resumesQuery.data[0].id);
    }
  }, [resumesQuery.data, selectedResumeId]);

  const indexMutation = useMutation({
    mutationFn: (resumeId: string) => api.indexResume(resumeId),
  });

  const resumes = resumesQuery.data || [];
  const selectedResume = resumes.find((r) => r.id === selectedResumeId);
  const profile = selectedResume?.parsed_data;

  return (
    <AppShell
      title="Resume Analysis"
      subtitle="Inspect the extracted text, file metadata, and structured candidate profile for your uploaded resume."
    >
      {resumesQuery.isLoading ? (
        <LoadingState message="Loading resumes..." />
      ) : resumesQuery.error ? (
        <ErrorAlert
          error={resumesQuery.error}
          onRetry={() => resumesQuery.refetch()}
        />
      ) : resumes.length === 0 ? (
        <EmptyState
          title="No resumes found"
          description="Upload a resume first to view its extracted candidate profile."
          actionLabel="Upload Resume"
          actionHref="/resumes/upload"
        />
      ) : (
        <div className="space-y-6">
          <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between">
            <div className="flex-1">
              <label
                htmlFor="analysis-resume-select"
                className="block text-xs font-semibold uppercase tracking-wide text-slate-500"
              >
                Select Resume
              </label>
              <select
                id="analysis-resume-select"
                value={selectedResumeId}
                onChange={(e) => {
                  setSelectedResumeId(e.target.value);
                  indexMutation.reset();
                }}
                className="mt-1 block w-full max-w-md rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
              >
                {resumes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.title} ({r.original_filename || "text"})
                  </option>
                ))}
              </select>
            </div>

            {selectedResume && (
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => indexMutation.mutate(selectedResume.id)}
                  disabled={indexMutation.isPending}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
                >
                  {indexMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Database className="h-3.5 w-3.5 text-blue-600" />
                  )}
                  Index into pgvector
                </button>
                <Link
                  href={`/job-match?resumeId=${selectedResume.id}`}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700"
                >
                  Match Against Job <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            )}
          </div>

          {indexMutation.error && (
            <ErrorAlert
              error={indexMutation.error}
              title="Vector indexing failed"
            />
          )}

          {indexMutation.data && (
            <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-800">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              Indexed {indexMutation.data.chunks_indexed} semantic chunks across
              sections: {indexMutation.data.sections.join(", ")}.
            </div>
          )}

          {selectedResume && (
            <div className="grid gap-6 lg:grid-cols-3">
              {/* Structured Candidate Profile */}
              <div className="space-y-4 lg:col-span-2">
                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h2 className="text-base font-semibold text-slate-900">
                    Structured Candidate Profile
                  </h2>

                  <div className="mt-4 space-y-5">
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                        Skills ({profile?.skills?.length || 0})
                      </h3>
                      {profile?.skills && profile.skills.length > 0 ? (
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {profile.skills.map((skill) => (
                            <span
                              key={skill}
                              className="rounded-full bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700"
                            >
                              {skill}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <p className="mt-1 text-xs text-slate-400">
                          No skills section detected.
                        </p>
                      )}
                    </div>

                    {(
                      [
                        ["experience", "Experience"],
                        ["projects", "Projects"],
                        ["education", "Education"],
                        ["achievements", "Achievements"],
                        ["certifications", "Certifications"],
                      ] as const
                    ).map(([key, label]) => {
                      const items = profile?.[key] || [];
                      return (
                        <div key={key}>
                          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                            {label} ({items.length})
                          </h3>
                          {items.length > 0 ? (
                            <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-slate-700">
                              {items.map((item, idx) => (
                                <li key={idx}>{item}</li>
                              ))}
                            </ul>
                          ) : (
                            <p className="mt-1 text-xs text-slate-400">
                              None extracted.
                            </p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Metadata + Extracted Text */}
              <div className="space-y-4">
                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h2 className="text-sm font-semibold text-slate-900">
                    Original Resume Metadata
                  </h2>
                  <dl className="mt-3 space-y-2 text-xs">
                    <div className="flex justify-between gap-2">
                      <dt className="text-slate-500">Filename</dt>
                      <dd className="truncate font-medium text-slate-800">
                        {selectedResume.original_filename || "N/A"}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-slate-500">Type</dt>
                      <dd className="font-medium uppercase text-slate-800">
                        {selectedResume.file_type || "text"}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-slate-500">Size</dt>
                      <dd className="font-medium text-slate-800">
                        {selectedResume.file_size_bytes
                          ? `${(selectedResume.file_size_bytes / 1024).toFixed(1)} KB`
                          : "N/A"}
                      </dd>
                    </div>
                  </dl>
                </div>

                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h2 className="text-sm font-semibold text-slate-900">
                    Extracted Raw Text
                  </h2>
                  <pre className="mt-3 max-h-96 overflow-y-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 font-mono text-xs text-slate-700">
                    {selectedResume.raw_text}
                  </pre>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function ResumeAnalysisPage() {
  return (
    <Suspense fallback={<LoadingState message="Loading resume analysis..." />}>
      <ResumeAnalysisContent />
    </Suspense>
  );
}
