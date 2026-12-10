import type { Metadata } from "next";
import React from "react";

import "@/app/globals.css";
import { AuthProvider } from "@/lib/auth";
import { QueryProvider } from "@/lib/query-provider";

export const metadata: Metadata = {
  title: "CareerPilot 2.0 — AI Career Assistant",
  description:
    "Analyze resumes against job descriptions, optimize truthfully with RAG, and prepare for interviews.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <QueryProvider>
          <AuthProvider>{children}</AuthProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
