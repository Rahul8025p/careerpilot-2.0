"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Check, Copy, History } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StatusUI";
import { api } from "@/lib/api";

function ResumeVersionsContent() {
  const searchParams = useSearchParams();
  const [selectedResumeId, setSelectedResumeId] = useState(
    searchParams.get("resumeId") || ""
  );
  const [selectedVersionId, setSelectedVersionId] = useState("");
  const [copied, setCopied] = useState(false);

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: api.listResumes,
  });

  useEffect(() => {
    if (!selectedResumeId && resumesQuery.data?.length) {
      setSelectedResumeId(resumesQuery.data[0].id);
    }
  }, [resumesQuery.data, selectedResumeId]);

  const versionsQuery = useQuery({
    queryKey: ["resume-versions", selectedResumeId],
    queryFn: () => api.listResumeVersions(selectedResumeId),
    enabled: Boolean(selectedResumeId),
  });

  useEffect(() => {
    const versions = versionsQuery.data;
    if (versions && versions.length > 0) {
      setSelectedVersionId(versions[versions.length - 1].id);
    }
  }, [versionsQuery.data]);

  const resumes = resumesQuery.data || [];
  const versions = versionsQuery.data || [];
  const selectedVersion =
    versions.find((v) => v.id === selectedVersionId) ||
    versions[versions.length - 1];
  const baseVersion = versions[0];

  const handleCopy = async () => {
    if (!selectedVersion) return;
    await navigator.clipboard.writeText(selectedVersion.content_text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <AppShell
      title="Resume Versions"
      subtitle="Compare original and AI-optimized resume versions saved after your approval."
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
          description="Upload a resume first to track version history."
          actionLabel="Upload Resume"
          actionHref="/resumes/upload"
        />
      ) : (
        <div className="space-y-6">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <label
              htmlFor="versions-resume-select"
              className="block text-xs font-semibold uppercase tracking-wide text-slate-500"
            >
              Select Resume
            </label>
            <select
              id="versions-resume-select"
              value={selectedResumeId}
              onChange={(e) => {
                setSelectedResumeId(e.target.value);
                setSelectedVersionId("");
              }}
              className="mt-1 block w-full max-w-md rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {resumes.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.title}
                </option>
              ))}
            </select>
          </div>

          {versionsQuery.isLoading ? (
            <LoadingState message="Loading resume versions..." />
          ) : versionsQuery.error ? (
            <ErrorAlert error={versionsQuery.error} />
          ) : versions.length === 0 ? (
            <EmptyState
              title="No versions available"
              description="Create or optimize a resume to generate version snapshots."
            />
          ) : (
            <div className="grid gap-6 lg:grid-cols-3">
              {/* Version List */}
              <div className="space-y-2 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-900">
                  <History className="h-4 w-4 text-blue-600" />
                  Version History ({versions.length})
                </h2>
                {versions.map((v) => {
                  const active = selectedVersion?.id === v.id;
                  return (
                    <button
                      key={v.id}
                      type="button"
                      onClick={() => setSelectedVersionId(v.id)}
                      className={`w-full rounded-xl border p-3 text-left transition ${
                        active
                          ? "border-blue-400 bg-blue-50/60"
                          : "border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-slate-900">
                          v{v.version_number}
                          {v.label ? ` — ${v.label}` : ""}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                            v.source === "ai_optimized"
                              ? "bg-purple-100 text-purple-800"
                              : "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {v.source === "ai_optimized" ? "AI Optimized" : "Manual"}
                        </span>
                      </div>
                      {v.optimization_notes && (
                        <p className="mt-1 text-xs text-slate-600">
                          {v.optimization_notes}
                        </p>
                      )}
                    </button>
                  );
                })}
              </div>

              {/* Content Comparison */}
              {selectedVersion && (
                <div className="space-y-4 lg:col-span-2">
                  <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h2 className="text-base font-semibold text-slate-900">
                          Viewing v{selectedVersion.version_number}
                          {selectedVersion.label
                            ? ` — ${selectedVersion.label}`
                            : ""}
                        </h2>
                        <p className="text-xs text-slate-500">
                          Created{" "}
                          {new Date(
                            selectedVersion.created_at
                          ).toLocaleString()}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={handleCopy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        {copied ? (
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                        {copied ? "Copied" : "Copy Text"}
                      </button>
                    </div>

                    <div className="grid gap-4 md:grid-cols-2">
                      {baseVersion && baseVersion.id !== selectedVersion.id && (
                        <div>
                          <p className="mb-1.5 text-xs font-semibold uppercase text-slate-500">
                            Original (v{baseVersion.version_number})
                          </p>
                          <pre className="max-h-[28rem] overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3.5 font-mono text-xs text-slate-700">
                            {baseVersion.content_text}
                          </pre>
                        </div>
                      )}
                      <div
                        className={
                          baseVersion && baseVersion.id !== selectedVersion.id
                            ? ""
                            : "md:col-span-2"
                        }
                      >
                        <p className="mb-1.5 text-xs font-semibold uppercase text-blue-700">
                          Selected (v{selectedVersion.version_number})
                        </p>
                        <pre className="max-h-[28rem] overflow-y-auto whitespace-pre-wrap rounded-xl border border-blue-200 bg-blue-50/30 p-3.5 font-mono text-xs text-slate-900">
                          {selectedVersion.content_text}
                        </pre>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function ResumeVersionsPage() {
  return (
    <Suspense fallback={<LoadingState message="Loading resume versions..." />}>
      <ResumeVersionsContent />
    </Suspense>
  );
}
