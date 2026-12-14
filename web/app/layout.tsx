import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Toaster } from "sonner";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "https://example.com"),
  title: {
    default: "TicketAgent | AI After-Sales Email Agent",
    template: "%s | TicketAgent",
  },
  description:
    "TicketAgent is an AI-powered after-sales email agent with Mailtrap intake, RAG retrieval, reply draft generation, and human-in-the-loop execution.",
  keywords: [
    "AI customer support agent",
    "after-sales email automation",
    "RAG email reply",
    "Mailtrap support inbox",
    "ticket triage agent",
  ],
  openGraph: {
    title: "TicketAgent | AI After-Sales Email Agent",
    description:
      "Search, triage, and reply to after-sales complaint emails with Mailtrap intake, RAG grounding, and human review controls.",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "TicketAgent | AI After-Sales Email Agent",
    description:
      "AI-powered complaint email intake, RAG retrieval, and reply draft generation for after-sales teams.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="zh-CN"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="h-full overflow-hidden bg-[#f6f4ef]">
        <AppShell>
          {children}
          <Toaster position="bottom-right" />
        </AppShell>
      </body>
    </html>
  );
}
