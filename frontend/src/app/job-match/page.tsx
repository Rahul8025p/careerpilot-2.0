"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Loader2,
  Sparkles,
  Target,
} from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorAlert, LoadingState } from "@/components/StatusUI";
import { api } from "@/lib/api";
import type { ResumeJobAnalysisOutput } from "@/types/api";

function JobMatchContent() {
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();

  const [selectedResumeId, setSelectedResumeId] = useState(
    searchParams.get("resumeId") || ""
  );
  const [selectedJobId, setSelectedJobId] = useState(
    searchParams.get("jobId") || ""
  );

  // Create new Job form
  const [jobTitle, setJobTitle] = useState("");
  const [company, setCompany] = useState("");
  const [location, setLocation] = useState("");
  const [description, setDescription] = useState("");

  const [latestAnalysis, setLatestAnalysis] = useState<{
    jobMatchId: string;
    resumeId: string;
    jobId: string;
    analysis: ResumeJobAnalysisOutput;
  } | null>(null);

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

  const createJobMutation = useMutation({
    mutationFn: () =>
      api.createJob({
        title: jobTitle.trim(),
        company: company.trim() || undefined,
        location: location.trim() || undefined,
        description: description.trim(),
      }),
    onSuccess: (createdJob) => {
      setSelectedJobId(createdJob.id);
      setJobTitle("");
      setCompany("");
      setLocation("");
      setDescription("");
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });

  const analyzeMutation = useMutation({
    mutationFn: () =>
      api.analyzeMatch({
        resume_id: selectedResumeId,
        job_id: selectedJobId,
      }),
    onSuccess: (res) => {
      setLatestAnalysis({
        jobMatchId: res.job_match_id,
        resumeId: res.resume_id,
        jobId: res.job_id,
        analysis: res.analysis,
      });
      queryClient.invalidateQueries({ queryKey: ["job-matches"] });
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });

  const resumes = resumesQuery.data || [];
  const jobs = jobsQuery.data || [];
  const matches = matchesQuery.data || [];

  const handleCreateJob = (e: React.FormEvent) => {
    e.preventDefault();
    createJobMutation.mutate();
  };

  return (
    <AppShell
      title="Job Match & Skill Gap Analysis"
      subtitle="Enter a target job description, run the Resume & Job Analysis Agent, and review your explainable score and skill gaps."
    >
      {resumesQuery.isLoading || jobsQuery.isLoading ? (
        <LoadingState message="Loading resumes and jobs..." />
      ) : resumes.length === 0 ? (
        <EmptyState
          title="Upload a resume first"
          description="You need at least one uploaded resume before analyzing job alignment."
          actionLabel="Go to Resume Upload"
          actionHref="/resumes/upload"
        />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Step A: Create Target Job */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">
                1. Add Target Job Description
              </h2>
              {createJobMutation.error && (
                <div className="mt-3">
                  <ErrorAlert
                    error={createJobMutation.error}
                    title="Could not save job"
                  />
                </div>
              )}
              <form onSubmit={handleCreateJob} className="mt-4 space-y-3">
                <div>
                  <label
                    htmlFor="job-title"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Job Title
                  </label>
                  <input
                    id="job-title"
                    type="text"
                    required
                    value={jobTitle}
                    onChange={(e) => setJobTitle(e.target.value)}
                    placeholder="Senior Python Backend Engineer"
                    className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="job-company"
                      className="block text-xs font-medium text-slate-700"
                    >
                      Company (optional)
                    </label>
                    <input
                      id="job-company"
                      type="text"
                      value={company}
                      onChange={(e) => setCompany(e.target.value)}
                      placeholder="Acme Cloud"
                      className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="job-location"
                      className="block text-xs font-medium text-slate-700"
                    >
                      Location (optional)
                    </label>
                    <input
                      id="job-location"
                      type="text"
                      value={location}
                      onChange={(e) => setLocation(e.target.value)}
                      placeholder="Remote"
                      className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                    />
                  </div>
                </div>
                <div>
                  <label
                    htmlFor="job-description"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Job Description
                  </label>
                  <textarea
                    id="job-description"
                    rows={5}
                    required
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="Paste required skills, responsibilities, technologies, and qualifications..."
                    className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <button
                  type="submit"
                  disabled={createJobMutation.isPending}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-slate-300 bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
                >
                  {createJobMutation.isPending && (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  )}
                  Save Job Description
                </button>
              </form>
            </div>

            {/* Step B: Run Match Analysis */}
            <div className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  2. Run Resume & Job Analysis
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  Select a saved resume and job description to calculate your
                  explainable match score and skill gaps.
                </p>

                {analyzeMutation.error && (
                  <div className="mt-4">
                    <ErrorAlert
                      error={analyzeMutation.error}
                      title="Analysis failed"
                    />
                  </div>
                )}

                <div className="mt-4 space-y-4">
                  <div>
                    <label
                      htmlFor="match-resume-select"
                      className="block text-xs font-medium text-slate-700"
                    >
                      Resume
                    </label>
                    <select
                      id="match-resume-select"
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
                      htmlFor="match-job-select"
                      className="block text-xs font-medium text-slate-700"
                    >
                      Target Job
                    </label>
                    {jobs.length === 0 ? (
                      <p className="mt-1 rounded-lg border border-dashed border-slate-300 p-3 text-xs text-slate-500">
                        Save a job description on the left first.
                      </p>
                    ) : (
                      <select
                        id="match-job-select"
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
                    )}
                  </div>
                </div>
              </div>

              <button
                type="button"
                disabled={
                  !selectedResumeId || !selectedJobId || analyzeMutation.isPending
                }
                onClick={() => analyzeMutation.mutate()}
                className="mt-6 inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
              >
                {analyzeMutation.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Target className="h-4 w-4" />
                )}
                {analyzeMutation.isPending
                  ? "Analyzing Match..."
                  : "Analyze Match"}
              </button>
            </div>
          </div>

          {/* Live Analysis Output */}
          {latestAnalysis && (
            <div className="space-y-5 rounded-2xl border border-blue-200 bg-white p-6 shadow-sm">
              <div className="flex flex-col gap-4 border-b border-slate-100 pb-5 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wide text-blue-600">
                    Explainable Job Match Report
                  </span>
                  <h2 className="mt-1 text-2xl font-bold text-slate-900">
                    {latestAnalysis.analysis.match_score}% Match Score
                  </h2>
                  <p className="mt-1 text-sm text-slate-600">
                    {latestAnalysis.analysis.score_breakdown.explanation}
                  </p>
                </div>

                <Link
                  href={`/optimization?resumeId=${latestAnalysis.resumeId}&jobId=${latestAnalysis.jobId}&matchId=${latestAnalysis.jobMatchId}`}
                  className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  <Sparkles className="h-4 w-4" />
                  Optimize Resume <ArrowRight className="h-4 w-4" />
                </Link>
              </div>

              <p className="text-sm text-slate-700">
                {latestAnalysis.analysis.analysis_summary}
              </p>

              {/* Score Breakdown */}
              <div className="grid gap-3 sm:grid-cols-3">
                {[
                  {
                    label: "Required Skills",
                    score:
                      latestAnalysis.analysis.score_breakdown
                        .required_skills_score,
                  },
                  {
                    label: "Technologies",
                    score:
                      latestAnalysis.analysis.score_breakdown.technologies_score,
                  },
                  {
                    label: "Preferred Skills",
                    score:
                      latestAnalysis.analysis.score_breakdown
                        .preferred_skills_score,
                  },
                ].map((bar) => (
                  <div
                    key={bar.label}
                    className="rounded-xl border border-slate-200 bg-slate-50 p-3.5"
                  >
                    <div className="flex justify-between text-xs font-semibold text-slate-700">
                      <span>{bar.label}</span>
                      <span>{bar.score}%</span>
                    </div>
                    <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                      <div
                        className="h-full rounded-full bg-blue-600"
                        style={{ width: `${bar.score}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              {/* Matching vs Missing Skills (Skill Gaps) */}
              <div className="grid gap-4 md:grid-cols-2">
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-4">
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-emerald-900">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    Matching Skills (
                    {latestAnalysis.analysis.matching_skills.length})
                  </h3>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {latestAnalysis.analysis.matching_skills.map((skill) => (
                      <span
                        key={skill}
                        className="rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-medium text-emerald-800"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-4">
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-amber-900">
                    <AlertTriangle className="h-4 w-4 text-amber-600" />
                    Identified Skill Gaps (
                    {latestAnalysis.analysis.missing_skills.length})
                  </h3>
                  {latestAnalysis.analysis.missing_skills.length === 0 ? (
                    <p className="mt-2 text-xs text-amber-800">
                      No missing skills detected!
                    </p>
                  ) : (
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {latestAnalysis.analysis.missing_skills.map((skill) => (
                        <span
                          key={skill}
                          className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-medium text-amber-900"
                        >
                          {skill}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Strengths, Weaknesses & Relevant Projects */}
              <div className="grid gap-4 md:grid-cols-2">
                <div className="rounded-xl border border-slate-200 p-4">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Strengths
                  </h3>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
                    {latestAnalysis.analysis.strengths.map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>

                <div className="rounded-xl border border-slate-200 p-4">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Weaknesses & Gaps
                  </h3>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
                    {latestAnalysis.analysis.weaknesses.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              </div>

              {latestAnalysis.analysis.relevant_projects.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-4">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Relevant Projects
                  </h3>
                  <div className="mt-2.5 space-y-2.5">
                    {latestAnalysis.analysis.relevant_projects.map((p, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg bg-slate-50 p-3 text-sm"
                      >
                        <p className="font-medium text-slate-900">{p.project}</p>
                        <p className="mt-0.5 text-xs text-slate-600">
                          {p.relevance_reason}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Saved Match History */}
          {matches.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-base font-semibold text-slate-900">
                Past Job Matches
              </h2>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">Job</th>
                      <th className="py-2 pr-4">Score</th>
                      <th className="py-2 pr-4">Missing Skills</th>
                      <th className="py-2 text-right">Next Step</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {matches.map((m) => {
                      const job = jobs.find((j) => j.id === m.job_id);
                      return (
                        <tr key={m.id}>
                          <td className="py-2.5 pr-4 font-medium text-slate-900">
                            {job ? job.title : "Job"}
                          </td>
                          <td className="py-2.5 pr-4">
                            <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700">
                              {m.match_score ?? 0}%
                            </span>
                          </td>
                          <td className="py-2.5 pr-4 text-xs text-slate-600">
                            {m.missing_skills?.join(", ") || "None"}
                          </td>
                          <td className="py-2.5 text-right">
                            <Link
                              href={`/optimization?resumeId=${m.resume_id}&jobId=${m.job_id}&matchId=${m.id}`}
                              className="text-xs font-semibold text-blue-600 hover:underline"
                            >
                              Optimize
                            </Link>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function JobMatchPage() {
  return (
    <Suspense fallback={<LoadingState message="Loading job matching..." />}>
      <JobMatchContent />
    </Suspense>
  );
}
