import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Overview",
  description:
    "Learn how TicketAgent turns Mailtrap complaint emails into RAG-grounded reply drafts with human-in-the-loop safety controls.",
};

const highlights = [
  {
    title: "Mailtrap Intake",
    description:
      "Pull complaint emails from Mailtrap inboxes and route them into a structured after-sales workflow.",
  },
  {
    title: "RAG-Grounded Analysis",
    description:
      "Combine a local knowledge base and Bitext after-sales dataset retrieval to support decisions and replies.",
  },
  {
    title: "Reply Draft Generation",
    description:
      "Generate customer-ready drafts with AI, then regenerate or edit them with operator prompts before sending.",
  },
  {
    title: "Controllable Autonomy",
    description:
      "Switch between dry run, assisted, and autonomous modes with approval gates and reply safety review.",
  },
];

const workflow = [
  "Mailtrap inbox sync picks up inbound complaint emails.",
  "The backend classifies issue type, severity, and routing path.",
  "RAG retrieves relevant rules, KB chunks, and Bitext support examples.",
  "The agent drafts a reply and records its sources, confidence, and audit trail.",
  "Operators approve, adjust, or send with a dedicated reply adapter.",
];

const launchChecklist = [
  "Deploy the FastAPI backend and expose /health on a public API domain.",
  "Set NEXT_PUBLIC_API_URL and NEXT_PUBLIC_SITE_URL in the frontend deployment.",
  "Allow the frontend domain in CORS_ALLOW_ORIGINS on the backend.",
  "Run Mailtrap connection test, then sync a real sandbox inbox.",
  "Submit the site sitemap to Google Search Console after launch.",
];

export default function OverviewPage() {
  return (
    <div className="min-h-full overflow-y-auto bg-[radial-gradient(circle_at_top_left,_#eff6ff,_transparent_28%),linear-gradient(180deg,_#ffffff_0%,_#f8fafc_100%)]">
      <div className="mx-auto max-w-5xl px-6 py-14">
        <div className="rounded-[32px] border border-slate-200 bg-white/90 p-8 shadow-[0_20px_80px_rgba(15,23,42,0.08)] backdrop-blur">
          <p className="text-sm font-semibold uppercase tracking-[0.25em] text-sky-700">
            Public Overview
          </p>
          <h1 className="mt-4 max-w-3xl text-4xl font-semibold tracking-tight text-slate-950">
            TicketAgent is an AI after-sales email agent built for real complaint workflows.
          </h1>
          <p className="mt-5 max-w-3xl text-lg leading-8 text-slate-600">
            It connects Mailtrap email intake, RAG retrieval, AI reply drafting, and
            human-in-the-loop execution into a single support operations surface.
          </p>

          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              href="/"
              className="rounded-full bg-sky-600 px-5 py-3 text-sm font-medium text-white transition hover:bg-sky-700"
            >
              Open Product
            </Link>
            <Link
              href="/knowledge"
              className="rounded-full border border-slate-300 px-5 py-3 text-sm font-medium text-slate-700 transition hover:border-slate-400 hover:bg-slate-50"
            >
              View Knowledge Base
            </Link>
          </div>
        </div>

        <section className="mt-10 grid gap-4 md:grid-cols-2">
          {highlights.map((item) => (
            <article
              key={item.title}
              className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm"
            >
              <h2 className="text-xl font-semibold text-slate-900">{item.title}</h2>
              <p className="mt-3 text-sm leading-7 text-slate-600">{item.description}</p>
            </article>
          ))}
        </section>

        <section className="mt-10 rounded-3xl border border-slate-200 bg-slate-950 p-8 text-slate-50 shadow-sm">
          <p className="text-sm font-semibold uppercase tracking-[0.25em] text-sky-300">
            Workflow
          </p>
          <ol className="mt-5 space-y-4">
            {workflow.map((step) => (
              <li key={step} className="rounded-2xl border border-white/10 bg-white/5 px-4 py-4 text-sm leading-7">
                {step}
              </li>
            ))}
          </ol>
        </section>

        <section className="mt-10 grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
          <article className="rounded-3xl border border-slate-200 bg-white p-8 shadow-sm">
            <p className="text-sm font-semibold uppercase tracking-[0.25em] text-sky-700">
              Why it feels different
            </p>
            <h2 className="mt-4 text-2xl font-semibold text-slate-950">
              This is not just an email classifier.
            </h2>
            <p className="mt-4 text-sm leading-7 text-slate-600">
              TicketAgent combines inbox intake, structured extraction, grounded retrieval,
              reply generation, approval routing, and execution records into one auditable
              operator workflow. That is what makes it demo well and scale beyond a toy
              assistant.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                href="/dashboard"
                className="rounded-full bg-slate-900 px-5 py-3 text-sm font-medium text-white transition hover:bg-slate-800"
              >
                Explore Dashboard
              </Link>
              <Link
                href="/settings"
                className="rounded-full border border-slate-300 px-5 py-3 text-sm font-medium text-slate-700 transition hover:border-slate-400 hover:bg-slate-50"
              >
                Check Runtime Controls
              </Link>
            </div>
          </article>

          <article className="rounded-3xl border border-slate-200 bg-sky-50 p-8 shadow-sm">
            <p className="text-sm font-semibold uppercase tracking-[0.25em] text-sky-700">
              Launch checklist
            </p>
            <ul className="mt-5 space-y-3 text-sm leading-7 text-slate-700">
              {launchChecklist.map((item) => (
                <li
                  key={item}
                  className="rounded-2xl border border-sky-100 bg-white px-4 py-3"
                >
                  {item}
                </li>
              ))}
            </ul>
          </article>
        </section>
      </div>
    </div>
  );
}
