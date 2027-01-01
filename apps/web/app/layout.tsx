import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import type { ReactNode } from "react";
import { ThemeProvider } from "@/components/ThemeProvider";
import { CSP_NONCE_HEADER } from "@/lib/security/constants";
import "./globals.css";

export const dynamic = "force-dynamic";

export const viewport: Viewport = {
  themeColor: "#0e1014",
};

export const metadata: Metadata = {
  title: "V&I Studio · Local AI Video Creator",
  description:
    "Create, preview, rate, and publish 60fps YouTube and Instagram videos from your private local studio.",
  manifest: "/manifest.webmanifest",
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "V&I Studio",
  },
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
    <html
      lang="en"
      data-theme="dark"
      className="dark"
      data-csp-nonce={nonce ? "active" : "static"}
    >
      <body className="min-h-screen font-sans">
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
