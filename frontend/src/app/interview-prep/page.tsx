"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, MessageSquareCode } from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StatusUI";
import { api } from "@/lib/api";
import type { InterviewQuestionItem } from "@/types/api";

const CATEGORIES: Array<{
  key:
    | "technical_questions"
    | "project_questions"
    | "behavioral_questions"
    | "missing_skill_questions";
  label: string;
  badgeClass: string;
}> = [
  {
    key: "technical_questions",
    label: "Technical Questions",
    badgeClass: "bg-blue-50 text-blue-700",
  },
  {
    key: "project_questions",
    label: "Project-Based Questions",
    badgeClass: "bg-indigo-50 text-indigo-700",
  },
  {
    key: "behavioral_questions",
    label: "Behavioral Questions",
    badgeClass: "bg-emerald-50 text-emerald-700",
  },
  {
    key: "missing_skill_questions",
    label: "Missing Skill / Gap Questions",
    badgeClass: "bg-amber-50 text-amber-800",
  },
];

function InterviewPrepContent() {
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();

  const [selectedResumeId, setSelectedResumeId] = useState(
    searchParams.get("resumeId") || ""
  );
  const [selectedJobId, setSelectedJobId] = useState(
    searchParams.get("jobId") || ""
  );
  const [questionsPerCategory, setQuestionsPerCategory] = useState(3);
  const [activeTab, setActiveTab] =
    useState<(typeof CATEGORIES)[number]["key"]>("technical_questions");

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: api.listResumes,
  });
  const jobsQuery = useQuery({
    queryKey: ["jobs"],
    queryFn: api.listJobs,
  });
  const sessionsQuery = useQuery({
    queryKey: ["interview-prep-sessions"],
    queryFn: api.listInterviewPrep,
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

  const generateMutation = useMutation({
    mutationFn: () =>
      api.generateInterviewPrep({
        resume_id: selectedResumeId,
        job_id: selectedJobId,
        questions_per_category: questionsPerCategory,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["interview-prep-sessions"] });
    },
  });

  const resumes = resumesQuery.data || [];
  const jobs = jobsQuery.data || [];
  const sessions = sessionsQuery.data || [];

  const activeSession =
    generateMutation.data ||
    sessions.find(
      (s) =>
        (!selectedResumeId || s.resume_id === selectedResumeId) &&
        (!selectedJobId || s.job_id === selectedJobId)
    ) ||
    sessions[0];

  const activeQuestions: InterviewQuestionItem[] =
    activeSession?.prep_data?.[activeTab] || [];

  return (
    <AppShell
      title="Interview Preparation"
      subtitle="Generate technical, project-based, behavioral, and skill-gap interview questions tailored to your resume and target job."
    >
      {resumesQuery.isLoading || jobsQuery.isLoading ? (
        <LoadingState message="Loading interview workspace..." />
      ) : resumes.length === 0 || jobs.length === 0 ? (
        <EmptyState
          title="Resume and Target Job required"
          description="Upload a resume and save a target job description first to generate tailored interview questions."
          actionLabel="Go to Job Match"
          actionHref="/job-match"
        />
      ) : (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="grid gap-4 md:grid-cols-4 md:items-end">
              <div>
                <label
                  htmlFor="prep-resume"
                  className="block text-xs font-medium text-slate-700"
                >
                  Resume
                </label>
                <select
                  id="prep-resume"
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
                  htmlFor="prep-job"
                  className="block text-xs font-medium text-slate-700"
                >
                  Target Job
                </label>
                <select
                  id="prep-job"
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
              <div>
                <label
                  htmlFor="prep-count"
                  className="block text-xs font-medium text-slate-700"
                >
                  Questions / Category
                </label>
                <select
                  id="prep-count"
                  value={questionsPerCategory}
                  onChange={(e) =>
                    setQuestionsPerCategory(Number(e.target.value))
                  }
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value={2}>2 per category</option>
                  <option value={3}>3 per category</option>
                  <option value={5}>5 per category</option>
                </select>
              </div>
              <button
                type="button"
                disabled={
                  !selectedResumeId ||
                  !selectedJobId ||
                  generateMutation.isPending
                }
                onClick={() => generateMutation.mutate()}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
              >
                {generateMutation.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <MessageSquareCode className="h-4 w-4" />
                )}
                {generateMutation.isPending
                  ? "Generating..."
                  : "Generate Interview Questions"}
              </button>
            </div>
          </div>

          {generateMutation.error && (
            <ErrorAlert
              error={generateMutation.error}
              title="Interview prep generation failed"
            />
          )}

          {sessionsQuery.isLoading ? (
            <LoadingState message="Loading interview prep sessions..." />
          ) : !activeSession ? (
            <EmptyState
              title="No interview prep generated yet"
              description="Click 'Generate Interview Questions' above to create your personalized question bank."
            />
          ) : (
            <div className="space-y-5">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-blue-600">
                  Overall Interview Strategy
                </h2>
                <p className="mt-1.5 text-sm text-slate-700">
                  {activeSession.prep_data.overall_strategy}
                </p>
              </div>

              {/* Category Tabs */}
              <div className="flex flex-wrap gap-2">
                {CATEGORIES.map((cat) => {
                  const count = activeSession.prep_data[cat.key]?.length || 0;
                  const active = activeTab === cat.key;
                  return (
                    <button
                      key={cat.key}
                      type="button"
                      onClick={() => setActiveTab(cat.key)}
                      className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                        active
                          ? "bg-slate-900 text-white"
                          : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      {cat.label} ({count})
                    </button>
                  );
                })}
              </div>

              {/* Questions List */}
              {activeQuestions.length === 0 ? (
                <EmptyState
                  title="No questions in this category"
                  description="Try generating another interview prep session."
                />
              ) : (
                <div className="space-y-4">
                  {activeQuestions.map((q, idx) => {
                    const catMeta = CATEGORIES.find(
                      (c) => c.key === activeTab
                    )!;
                    return (
                      <div
                        key={idx}
                        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                      >
                        <div className="mb-2.5 flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${catMeta.badgeClass}`}
                          >
                            {q.focus_area}
                          </span>
                          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium capitalize text-slate-700">
                            {q.difficulty}
                          </span>
                        </div>
                        <h3 className="text-base font-semibold text-slate-900">
                          {q.question}
                        </h3>
                        <p className="mt-1.5 text-xs text-slate-500">
                          <span className="font-semibold text-slate-700">
                            Why they ask this:
                          </span>{" "}
                          {q.why_asked}
                        </p>

                        {q.key_points_to_cover.length > 0 && (
                          <div className="mt-3">
                            <p className="text-xs font-semibold uppercase text-slate-500">
                              Key Points to Cover
                            </p>
                            <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">
                              {q.key_points_to_cover.map((pt, pIdx) => (
                                <li key={pIdx}>{pt}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
                          <span className="font-semibold text-slate-900">
                            Preparation Tip:
                          </span>{" "}
                          {q.preparation_tip}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function InterviewPrepPage() {
  return (
    <Suspense fallback={<LoadingState message="Loading interview prep..." />}>
      <InterviewPrepContent />
    </Suspense>
  );
}
