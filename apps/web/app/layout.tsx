import type { Metadata } from "next";
import { headers } from "next/headers";
import type { ReactNode } from "react";
import { CSP_NONCE_HEADER } from "@/lib/security/constants";
import "./globals.css";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "V&I Automation Studio · Hardened Review & Analytics BFF",
  description:
    "Local-first dual-tier AI storytelling video production, QA approval, and monetization optimizer.",
  robots: {
    index: false,
    follow: false,
  },
};

export default async function RootLayout({
  children,
}: {
  children: ReactNode;
}) {
  const hdrs = await headers();
  const nonce = hdrs.get(CSP_NONCE_HEADER) ?? undefined;

  return (
    <html lang="en" className="dark" data-csp-nonce={nonce ? "active" : "static"}>
      <body className="min-h-screen font-sans">{children}</body>
    </html>
  );
}
