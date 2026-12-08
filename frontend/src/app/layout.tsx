import type { Metadata } from "next";
// Fonts are self-hosted from npm packages, so builds never depend on reaching Google Fonts.
import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/instrument-sans";
import "./globals.css";

export const metadata: Metadata = {
  title: "Kestrel Support Agent",
  description:
    "AI customer-support agent demo: FastAPI, LangGraph, hybrid RAG and safe, permission-checked order actions. Synthetic data.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="min-h-dvh antialiased">{children}</body>
    </html>
  );
}
