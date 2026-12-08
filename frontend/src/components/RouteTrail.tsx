"use client";

import { useState } from "react";

// Shows the LangGraph path a reply took, like stops on a trail.
const LABELS: Record<string, string> = {
  validate_input: "Check input",
  classify_intent: "Pick route",
  retrieve_knowledge: "Search documents",
  check_evidence: "Check evidence",
  generate_answer: "Write answer",
  respond_no_evidence: "Decline to guess",
  lookup_products: "Read catalogue",
  verify_customer: "Verify customer",
  lookup_order: "Read order",
  check_order_eligibility: "Apply cancel rules",
  request_confirmation: "Ask to confirm",
  create_support_ticket: "Open ticket",
  respond_simple: "Reply",
  format_response: "Send",
};

function parse(step: string) {
  const [node, detail] = step.split(":");
  return { node, label: LABELS[node] ?? node, detail };
}

export function RouteTrail({ trace }: { trace: string[] }) {
  const [open, setOpen] = useState(false);
  const steps = trace.map(parse).filter((s) => s.node !== "validate_input" && s.node !== "format_response");
  if (!steps.length) return null;

  return (
    <div className="mt-2">
      <button
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="group flex items-center gap-2 text-xs text-ink-soft hover:text-ink"
      >
        <span className="flex items-center" aria-hidden>
          {steps.map((s, i) => (
            <span key={i} className="flex items-center">
              {i > 0 && <span className="h-px w-3 bg-line group-hover:bg-spruce" />}
              <span
                className={`block size-2 rotate-45 ${i === steps.length - 1 ? "bg-blaze" : "bg-spruce/70"}`}
              />
            </span>
          ))}
        </span>
        <span>{open ? "Hide route" : `Route: ${steps.map((s) => s.label).join(", ")}`}</span>
      </button>
      {open && (
        <ol className="mt-2 border-l-2 border-dashed border-line pl-4 text-xs">
          {steps.map((s, i) => (
            <li key={i} className="relative py-1">
              <span
                className={`absolute -left-[21px] top-2 block size-2 rotate-45 ${
                  i === steps.length - 1 ? "bg-blaze" : "bg-spruce"
                }`}
              />
              <span className="font-medium text-ink">{s.label}</span>
              <code className="ml-2 text-ink-soft">{s.node}{s.detail ? ` → ${s.detail}` : ""}</code>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
