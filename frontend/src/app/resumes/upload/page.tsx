"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  CheckCircle2,
  FileText,
  FileUp,
  Loader2,
} from "lucide-react";

import { AppShell } from "@/components/AppShell";
import { ErrorAlert } from "@/components/StatusUI";
import { api } from "@/lib/api";
import type { Resume } from "@/types/api";

const MAX_BYTES = 5 * 1024 * 1024;

export default function ResumeUploadPage() {
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<"file" | "text">("file");
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [rawText, setRawText] = useState("");
  const [clientError, setClientError] = useState<string | null>(null);
  const [uploadedResume, setUploadedResume] = useState<Resume | null>(null);

  const uploadFileMutation = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Please select a PDF or DOCX file.");
      return api.uploadResume(file, title);
    },
    onSuccess: (resume) => {
      setUploadedResume(resume);
      queryClient.invalidateQueries({ queryKey: ["resumes"] });
    },
  });

  const createTextMutation = useMutation({
    mutationFn: () =>
      api.createTextResume({
        title: title.trim() || "My Resume",
        raw_text: rawText,
      }),
    onSuccess: (resume) => {
      setUploadedResume(resume);
      queryClient.invalidateQueries({ queryKey: ["resumes"] });
    },
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setClientError(null);
    const chosen = e.target.files?.[0] || null;
    if (!chosen) {
      setFile(null);
      return;
    }
    const lower = chosen.name.toLowerCase();
    if (!lower.endsWith(".pdf") && !lower.endsWith(".docx")) {
      setClientError("Only PDF (.pdf) and Word (.docx) files are supported.");
      setFile(null);
      return;
    }
    if (chosen.size > MAX_BYTES) {
      setClientError("File exceeds the 5 MB size limit.");
      setFile(null);
      return;
    }
    setFile(chosen);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setClientError(null);
    if (mode === "file") {
      if (!file) {
        setClientError("Please select a .pdf or .docx resume file.");
        return;
      }
      uploadFileMutation.mutate();
    } else {
      if (!rawText.trim()) {
        setClientError("Please paste your resume text.");
        return;
      }
      createTextMutation.mutate();
    }
  };

  const isPending =
    uploadFileMutation.isPending || createTextMutation.isPending;
  const serverError = uploadFileMutation.error || createTextMutation.error;

  return (
    <AppShell
      title="Resume Upload"
      subtitle="Upload a PDF or DOCX resume (or paste plain text) to extract your structured candidate profile."
    >
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-3">
          <div className="mb-5 flex gap-2 border-b border-slate-200 pb-3">
            <button
              type="button"
              onClick={() => {
                setMode("file");
                setClientError(null);
              }}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
                mode === "file"
                  ? "bg-blue-600 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              Upload PDF / DOCX
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("text");
                setClientError(null);
              }}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
                mode === "text"
                  ? "bg-blue-600 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              Paste Text
            </button>
          </div>

          {(clientError || serverError) && (
            <div className="mb-4">
              <ErrorAlert
                error={clientError ? new Error(clientError) : serverError}
                title="Upload failed"
              />
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="resume-title"
                className="block text-sm font-medium text-slate-700"
              >
                Resume Title
              </label>
              <input
                id="resume-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Senior Backend Engineer Resume"
                className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>

            {mode === "file" ? (
              <div>
                <label
                  htmlFor="resume-file"
                  className="block text-sm font-medium text-slate-700"
                >
                  Resume File (.pdf or .docx, max 5 MB)
                </label>
                <label
                  htmlFor="resume-file"
                  className="mt-1 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center hover:border-blue-400 hover:bg-blue-50/30"
                >
                  <FileUp className="h-8 w-8 text-blue-600" />
                  <span className="mt-2 text-sm font-medium text-slate-700">
                    {file ? file.name : "Click to select PDF or DOCX file"}
                  </span>
                  {file && (
                    <span className="mt-1 text-xs text-slate-500">
                      {(file.size / 1024).toFixed(1)} KB
                    </span>
                  )}
                  <input
                    id="resume-file"
                    type="file"
                    accept=".pdf,.docx"
                    onChange={handleFileChange}
                    className="hidden"
                  />
                </label>
              </div>
            ) : (
              <div>
                <label
                  htmlFor="resume-raw-text"
                  className="block text-sm font-medium text-slate-700"
                >
                  Resume Content
                </label>
                <textarea
                  id="resume-raw-text"
                  rows={10}
                  value={rawText}
                  onChange={(e) => setRawText(e.target.value)}
                  placeholder={
                    "Summary\nBackend engineer...\n\nExperience\n- Built APIs...\n\nSkills\nPython, FastAPI, PostgreSQL"
                  }
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={isPending}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
            >
              {isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {isPending ? "Extracting & Saving..." : "Upload & Parse Resume"}
            </button>
          </form>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-2">
          <h2 className="text-base font-semibold text-slate-900">
            Extraction Status
          </h2>
          {!uploadedResume ? (
            <div className="mt-4 flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 p-8 text-center">
              <FileText className="h-8 w-8 text-slate-300" />
              <p className="mt-2 text-sm text-slate-500">
                Upload or paste a resume to inspect its extracted sections and
                metadata.
              </p>
            </div>
          ) : (
            <div className="mt-4 space-y-4">
              <div className="flex items-start gap-2.5 rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-900">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                <div>
                  <p className="font-semibold">{uploadedResume.title}</p>
                  <p className="text-xs text-emerald-700">
                    Parsed successfully (
                    {(uploadedResume.file_type || "text").toUpperCase()}
                    {uploadedResume.file_size_bytes
                      ? ` • ${(uploadedResume.file_size_bytes / 1024).toFixed(1)} KB`
                      : ""}
                    )
                  </p>
                </div>
              </div>

              <div className="space-y-2 text-xs text-slate-600">
                <p>
                  <span className="font-semibold text-slate-800">
                    Skills detected:
                  </span>{" "}
                  {uploadedResume.parsed_data?.skills?.length || 0}
                </p>
                <p>
                  <span className="font-semibold text-slate-800">
                    Experience items:
                  </span>{" "}
                  {uploadedResume.parsed_data?.experience?.length || 0}
                </p>
                <p>
                  <span className="font-semibold text-slate-800">
                    Projects items:
                  </span>{" "}
                  {uploadedResume.parsed_data?.projects?.length || 0}
                </p>
              </div>

              <div className="flex flex-col gap-2 pt-2">
                <Link
                  href={`/analysis?resumeId=${uploadedResume.id}`}
                  className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Inspect Structured Profile
                </Link>
                <Link
                  href={`/job-match?resumeId=${uploadedResume.id}`}
                  className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700"
                >
                  Next: Match Against a Job <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
