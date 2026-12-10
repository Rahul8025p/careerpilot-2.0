"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Check,
  CheckCheck,
  CheckCircle2,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StatusUI";
import { api } from "@/lib/api";
import type { ApplyOptimizationResponse, ResumeOptimization } from "@/types/api";

function OptimizationContent() {
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();

  const [selectedResumeId, setSelectedResumeId] = useState(
    searchParams.get("resumeId") || ""
  );
  const [selectedJobId, setSelectedJobId] = useState(
    searchParams.get("jobId") || ""
  );
  const jobMatchIdParam = searchParams.get("matchId") || undefined;

  const [activeOptId, setActiveOptId] = useState<string>("");
  const [appliedResult, setAppliedResult] =
    useState<ApplyOptimizationResponse | null>(null);

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: api.listResumes,
  });
  const jobsQuery = useQuery({
    queryKey: ["jobs"],
    queryFn: api.listJobs,
  });
  const optimizationsQuery = useQuery({
    queryKey: ["optimizations"],
    queryFn: api.listOptimizations,
  });

  useEffect(() => {
    if (!selectedResumeId && resumesQuery.data?.length) {
      setSelectedResumeId(resumesQuery.data[0].id);
    }
  }, [resumesQuery.data, selectedResumeId]);

  useEffect(() => {
    if (!selectedJobId && jobsQuery.data?.length) {
      setSelectedJobId(jobsQuery.data[0].id);
    }
  }, [jobsQuery.data, selectedJobId]);

  useEffect(() => {
    if (!activeOptId && optimizationsQuery.data?.length) {
      const match = optimizationsQuery.data.find(
        (o) =>
          (!selectedResumeId || o.resume_id === selectedResumeId) &&
          (!selectedJobId || o.job_id === selectedJobId)
      );
      if (match) {
        setActiveOptId(match.id);
      }
    }
  }, [optimizationsQuery.data, activeOptId, selectedResumeId, selectedJobId]);

  const activeOptQuery = useQuery({
    queryKey: ["optimization", activeOptId],
    queryFn: () => api.getOptimization(activeOptId),
    enabled: Boolean(activeOptId),
  });

  const runMutation = useMutation({
    mutationFn: () =>
      api.runOptimization({
        resume_id: selectedResumeId,
        job_id: selectedJobId,
        job_match_id: jobMatchIdParam,
      }),
    onSuccess: (opt) => {
      setActiveOptId(opt.id);
      setAppliedResult(null);
      queryClient.setQueryData(["optimization", opt.id], opt);
      queryClient.invalidateQueries({ queryKey: ["optimizations"] });
    },
  });

  const acceptMutation = useMutation({
    mutationFn: (changeId: string) => api.acceptChange(activeOptId, changeId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["optimization", activeOptId] });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: (changeId: string) => api.rejectChange(activeOptId, changeId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["optimization", activeOptId] });
    },
  });

  const acceptAllMutation = useMutation({
    mutationFn: () =>
      api.acceptAllVerified(activeOptId, { apply_immediately: false }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["optimization", activeOptId] });
    },
  });

  const applyMutation = useMutation({
    mutationFn: () => api.applyOptimization(activeOptId),
    onSuccess: (res) => {
      setAppliedResult(res);
      queryClient.invalidateQueries({ queryKey: ["optimization", activeOptId] });
      queryClient.invalidateQueries({
        queryKey: ["resume-versions", selectedResumeId],
      });
    },
  });

  const resumes = resumesQuery.data || [];
  const jobs = jobsQuery.data || [];
  const activeOpt: ResumeOptimization | undefined = activeOptQuery.data;

  const acceptedCount =
    activeOpt?.changes.filter((c) => c.approval_status === "accepted").length ||
    0;
  const verifiedPendingCount =
    activeOpt?.changes.filter(
      (c) =>
        c.validation_status === "verified" && c.approval_status === "pending"
    ).length || 0;

  const mutationError =
    runMutation.error ||
    acceptMutation.error ||
    rejectMutation.error ||
    acceptAllMutation.error ||
    applyMutation.error;

  return (
    <AppShell
      title="Resume Optimization"
      subtitle="Review evidence-backed resume improvements. Unsupported claims are automatically rejected; approve changes to create a new version."
    >
      {resumesQuery.isLoading || jobsQuery.isLoading ? (
        <LoadingState message="Loading resumes and jobs..." />
      ) : resumes.length === 0 || jobs.length === 0 ? (
        <EmptyState
          title="Resume and Target Job required"
          description="Upload a resume and save a target job description first before running optimization."
          actionLabel="Go to Job Match"
          actionHref="/job-match"
        />
      ) : (
        <div className="space-y-6">
          {/* Controls */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="grid gap-4 md:grid-cols-3 md:items-end">
              <div>
                <label
                  htmlFor="opt-resume"
                  className="block text-xs font-medium text-slate-700"
                >
                  Resume
                </label>
                <select
                  id="opt-resume"
                  value={selectedResumeId}
                  onChange={(e) => setSelectedResumeId(e.target.value)}
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  {resumes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.title}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label
                  htmlFor="opt-job"
                  className="block text-xs font-medium text-slate-700"
                >
                  Target Job
                </label>
                <select
                  id="opt-job"
                  value={selectedJobId}
                  onChange={(e) => setSelectedJobId(e.target.value)}
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  {jobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.title}
                      {j.company ? ` @ ${j.company}` : ""}
                    </option>
                  ))}
                </select>
              </div>
              <button
                type="button"
                disabled={
                  !selectedResumeId || !selectedJobId || runMutation.isPending
                }
                onClick={() => runMutation.mutate()}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
              >
                {runMutation.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Sparkles className="h-4 w-4" />
                )}
                {runMutation.isPending
                  ? "Optimizing with RAG..."
                  : "Run Optimization Agent"}
              </button>
            </div>
          </div>

          {mutationError && (
            <ErrorAlert error={mutationError} title="Optimization action failed" />
          )}

          {appliedResult && (
            <div className="flex flex-col gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-2.5">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                <div>
                  <p className="font-semibold">
                    Saved Version v{appliedResult.version_number} (
                    {appliedResult.label})
                  </p>
                  <p className="text-xs text-emerald-700">
                    Applied {appliedResult.applied_change_count} verified
                    change(s) as a new resume version.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link
                  href={`/versions?resumeId=${selectedResumeId}`}
                  className="rounded-lg border border-emerald-300 bg-white px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                >
                  View Versions
                </Link>
                <Link
                  href={`/interview-prep?resumeId=${selectedResumeId}&jobId=${selectedJobId}`}
                  className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
                >
                  Interview Prep <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          )}

          {activeOptQuery.isLoading ? (
            <LoadingState message="Loading optimization proposals..." />
          ) : !activeOpt ? (
            <EmptyState
              title="No optimization run selected"
              description="Click 'Run Optimization Agent' above to retrieve resume evidence via pgvector and review truthful improvement suggestions."
            />
          ) : (
            <div className="space-y-5">
              {/* Summary + Bulk Actions */}
              <div className="flex flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:flex-row lg:items-center lg:justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-base font-semibold text-slate-900">
                      Proposed Improvements ({activeOpt.changes.length})
                    </h2>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {activeOpt.status}
                    </span>
                  </div>
                  {activeOpt.summary && (
                    <p className="mt-1 text-sm text-slate-600">
                      {activeOpt.summary}
                    </p>
                  )}
                  {activeOpt.reordered_skills &&
                    activeOpt.reordered_skills.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                        <span className="text-xs font-semibold text-slate-500">
                          Verified Skills Order:
                        </span>
                        {activeOpt.reordered_skills.map((skill) => (
                          <span
                            key={skill}
                            className="rounded-full bg-blue-50 px-2 py-0.5 text-xs font-medium text-blue-700"
                          >
                            {skill}
                          </span>
                        ))}
                      </div>
                    )}
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={
                      verifiedPendingCount === 0 || acceptAllMutation.isPending
                    }
                    onClick={() => acceptAllMutation.mutate()}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    <CheckCheck className="h-4 w-4 text-emerald-600" />
                    Accept All Verified
                  </button>
                  <button
                    type="button"
                    disabled={acceptedCount === 0 || applyMutation.isPending}
                    onClick={() => applyMutation.mutate()}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    {applyMutation.isPending && (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    )}
                    Save Accepted as New Version ({acceptedCount})
                  </button>
                </div>
              </div>

              {/* Change Review Cards */}
              <div className="space-y-4">
                {activeOpt.changes.map((change) => {
                  const isVerified = change.validation_status === "verified";
                  return (
                    <div
                      key={change.id}
                      className={`rounded-2xl border bg-white p-5 shadow-sm ${
                        isVerified
                          ? "border-slate-200"
                          : "border-red-200 bg-red-50/30"
                      }`}
                    >
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-semibold uppercase text-slate-700">
                            {change.category.replace(/_/g, " ")}
                          </span>
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              isVerified
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-red-100 text-red-700"
                            }`}
                          >
                            {isVerified ? (
                              <ShieldCheck className="h-3.5 w-3.5" />
                            ) : (
                              <ShieldAlert className="h-3.5 w-3.5" />
                            )}
                            {isVerified
                              ? "Evidence Verified"
                              : "Rejected (Unsupported)"}
                          </span>
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                              change.approval_status === "accepted"
                                ? "bg-blue-100 text-blue-800"
                                : change.approval_status === "rejected"
                                  ? "bg-slate-200 text-slate-700"
                                  : "bg-amber-50 text-amber-800"
                            }`}
                          >
                            {change.approval_status}
                          </span>
                        </div>

                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            disabled={
                              !isVerified ||
                              change.approval_status === "accepted" ||
                              acceptMutation.isPending
                            }
                            onClick={() => acceptMutation.mutate(change.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 disabled:opacity-40"
                          >
                            <Check className="h-3.5 w-3.5" />
                            Accept
                          </button>
                          <button
                            type="button"
                            disabled={
                              change.approval_status === "rejected" ||
                              rejectMutation.isPending
                            }
                            onClick={() => rejectMutation.mutate(change.id)}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40"
                          >
                            <X className="h-3.5 w-3.5" />
                            Reject
                          </button>
                        </div>
                      </div>

                      <div className="grid gap-3 md:grid-cols-2">
                        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                          <p className="text-xs font-semibold uppercase text-slate-500">
                            Original
                          </p>
                          <p className="mt-1 text-sm text-slate-700">
                            {change.original_text}
                          </p>
                        </div>
                        <div className="rounded-xl border border-blue-200 bg-blue-50/40 p-3.5">
                          <p className="text-xs font-semibold uppercase text-blue-700">
                            Proposed Improvement
                          </p>
                          <p className="mt-1 text-sm text-slate-900">
                            {change.proposed_text}
                          </p>
                        </div>
                      </div>

                      <div className="mt-3 space-y-1 text-xs text-slate-600">
                        <p>
                          <span className="font-semibold text-slate-800">
                            Supporting Evidence:
                          </span>{" "}
                          &ldquo;{change.supporting_evidence}&rdquo;
                        </p>
                        <p>
                          <span className="font-semibold text-slate-800">
                            Rationale:
                          </span>{" "}
                          {change.rationale}
                        </p>
                        {change.validation_notes && (
                          <p
                            className={
                              isVerified ? "text-emerald-700" : "text-red-700"
                            }
                          >
                            <span className="font-semibold">Validation:</span>{" "}
                            {change.validation_notes}
                          </p>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function OptimizationPage() {
  return (
    <Suspense fallback={<LoadingState message="Loading optimization workspace..." />}>
      <OptimizationContent />
    </Suspense>
  );
}
