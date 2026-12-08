"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowUp, BookOpen, LogOut, RotateCcw, Shield } from "lucide-react";
import { api, ApiError, type ChatResponse } from "@/lib/api";
import { useSession } from "@/lib/useSession";
import { CardView } from "@/components/Cards";
import { RouteTrail } from "@/components/RouteTrail";

type Turn =
  | { role: "user"; text: string }
  | { role: "assistant"; data: ChatResponse }
  | { role: "error"; text: string; retry: string };

const PROMPTS: { group: string; items: string[]; signedIn?: boolean }[] = [
  { group: "Store policies", items: ["How long does delivery take to Karachi?", "What is your return policy?", "Is the down jacket waterproof?"] },
  { group: "Live stock and prices", items: ["Is the TrailLite 2 Tent in stock?", "Show me backpacks"] },
  { group: "Your orders", items: ["Where is my order ORD-1002?", "Cancel order ORD-1002", "Cancel order ORD-1003"], signedIn: true },
  { group: "Limits and help", items: ["Is there a loyalty points programme?", "I want to talk to a human"] },
];

export default function ChatPage() {
  const { user, signOut } = useSession();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const userKey = user?.id ?? "guest";
  const [activeKey, setActiveKey] = useState<string | number>(userKey);

  // A conversation belongs to one identity: start fresh when the user signs in or out.
  if (activeKey !== userKey) {
    setActiveKey(userKey);
    setTurns([]);
    setConversationId(null);
  }

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns, busy]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || busy) return;
    setInput("");
    setTurns((t) => [...t.filter((x) => x.role !== "error"), { role: "user", text: message }]);
    setBusy(true);
    try {
      const data = await api<ChatResponse>("/api/chat", {
        method: "POST",
        json: { message, conversation_id: conversationId },
      });
      setConversationId(data.conversation_id);
      setTurns((t) => [...t, { role: "assistant", data }]);
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : "Something went wrong.";
      setTurns((t) => [...t, { role: "error", text: msg, retry: message }]);
    } finally {
      setBusy(false);
    }
  }

  function newChat() {
    setTurns([]);
    setConversationId(null);
  }

  const lastAssistant = [...turns].reverse().find((t) => t.role === "assistant");

  return (
    <div className="mx-auto flex min-h-dvh max-w-6xl flex-col md:flex-row">
      {/* Side rail */}
      <aside className="border-b border-line px-4 py-4 md:sticky md:top-0 md:h-dvh md:w-72 md:shrink-0 md:overflow-y-auto md:border-b-0 md:border-r md:py-6">
        <div className="flex items-center justify-between md:block">
          <div>
            <div className="flex items-center gap-2">
              <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden>
                <path d="M1 19 L8 7 L12 13 L15 9 L21 19 Z" fill="var(--spruce)" />
                <rect x="13.5" y="3" width="4" height="4" transform="rotate(45 15.5 5)" fill="var(--blaze)" />
              </svg>
              <span className="font-display text-lg font-bold tracking-tight">Kestrel Outdoor</span>
            </div>
            <p className="mt-1 hidden text-sm text-ink-soft md:block">Support assistant for a demo trekking-gear store in Lahore.</p>
          </div>
          <div className="md:mt-5">
            {user ? (
              <div className="flex items-center gap-3 md:block">
                <div className="text-sm">
                  <span className="hidden md:inline text-ink-soft">Signed in as </span>
                  <span className="font-semibold">{user.full_name}</span>
                </div>
                <div className="flex gap-3 text-sm md:mt-1">
                  {user.role === "admin" && (
                    <Link href="/admin" className="inline-flex items-center gap-1 text-spruce underline-offset-2 hover:underline">
                      <Shield size={14} /> Admin
                    </Link>
                  )}
                  <button onClick={signOut} className="inline-flex items-center gap-1 text-ink-soft hover:text-ink">
                    <LogOut size={14} /> Sign out
                  </button>
                </div>
              </div>
            ) : (
              <Link href="/login" className="rounded-md bg-spruce px-3 py-1.5 text-sm font-semibold text-paper">
                Sign in
              </Link>
            )}
          </div>
        </div>

        <nav className="mt-6 hidden space-y-5 md:block" aria-label="Example questions">
          {PROMPTS.map((group) => (
            <div key={group.group}>
              <h2 className="text-sm font-semibold">{group.group}</h2>
              {group.signedIn && !user && <p className="text-xs text-ink-soft">Sign in to use these.</p>}
              <ul className="mt-1.5 space-y-1">
                {group.items.map((p) => (
                  <li key={p}>
                    <button
                      onClick={() => send(p)}
                      disabled={busy}
                      className="text-left text-sm text-ink-soft hover:text-spruce disabled:opacity-50"
                    >
                      {p}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <p className="mt-8 hidden text-xs leading-relaxed text-ink-soft md:block">
          All products, customers and orders are synthetic. Built with FastAPI, LangGraph, Qdrant + BM25 and PostgreSQL.
        </p>
      </aside>

      {/* Conversation */}
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex-1 px-4 pt-6 md:px-10">
          {turns.length === 0 ? (
            <section className="max-w-xl pt-6 md:pt-16">
              <h1 className="font-display text-4xl font-bold leading-[1.05] tracking-tight md:text-5xl">
                Ask about gear, orders and store policies.
              </h1>
              <p className="mt-4 max-w-prose text-ink-soft">
                Answers about policies cite the store&apos;s documents. Prices, stock and orders are read live from the
                database. Order changes always need your confirmation, and you can reach a person at any point.
              </p>
              <div className="mt-6 flex flex-wrap gap-2 md:hidden">
                {PROMPTS.flatMap((g) => g.items).slice(0, 6).map((p) => (
                  <button key={p} onClick={() => send(p)} className="rounded-full border border-line bg-surface px-3 py-1 text-sm">
                    {p}
                  </button>
                ))}
              </div>
            </section>
          ) : (
            <div className="mx-auto max-w-3xl space-y-6 pb-6">
              {turns.map((turn, i) =>
                turn.role === "user" ? (
                  <div key={i} className="flex justify-end">
                    <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-spruce px-4 py-2 text-paper">
                      {turn.text}
                    </p>
                  </div>
                ) : turn.role === "error" ? (
                  <div key={i} role="alert" className="rounded-lg border border-danger/40 bg-danger-soft p-3 text-sm text-danger">
                    {turn.text}{" "}
                    <button onClick={() => send(turn.retry)} className="font-semibold underline">
                      Try again
                    </button>
                  </div>
                ) : (
                  <AssistantTurn key={i} data={turn.data} onSend={send} showSuggestions={turn === lastAssistant && !busy} />
                ),
              )}
              {busy && (
                <div className="flex items-center gap-2 text-sm text-ink-soft" role="status">
                  <span className="flex gap-1">
                    {[0, 1, 2].map((d) => (
                      <span key={d} className="block size-2 rotate-45 animate-pulse bg-spruce" style={{ animationDelay: `${d * 150}ms` }} />
                    ))}
                  </span>
                  Working on it
                </div>
              )}
              <div ref={endRef} />
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => { e.preventDefault(); send(input); }}
          className="sticky bottom-0 border-t border-line bg-paper/95 px-4 py-3 backdrop-blur md:px-10"
        >
          <div className="mx-auto flex max-w-3xl items-end gap-2">
            {turns.length > 0 && (
              <button type="button" onClick={newChat} title="New conversation" aria-label="New conversation"
                className="mb-1 rounded-md p-2 text-ink-soft hover:bg-spruce-soft hover:text-ink">
                <RotateCcw size={18} />
              </button>
            )}
            <label htmlFor="message" className="sr-only">Message</label>
            <textarea
              id="message"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); }
              }}
              rows={1}
              maxLength={2000}
              placeholder="Type your question"
              className="max-h-40 min-h-11 flex-1 resize-none rounded-xl border border-line bg-surface px-4 py-2.5 outline-none focus:border-spruce"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              aria-label="Send"
              className="mb-0.5 grid size-10 place-items-center rounded-xl bg-spruce text-paper disabled:opacity-40"
            >
              <ArrowUp size={18} />
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}

function AssistantTurn({ data, onSend, showSuggestions }: { data: ChatResponse; onSend: (t: string) => void; showSuggestions: boolean }) {
  const [showSources, setShowSources] = useState(false);
  return (
    <div className="max-w-[92%]">
      <p className="whitespace-pre-wrap leading-relaxed">{data.reply}</p>
      {data.cards.length > 0 && (
        <div className="mt-3 space-y-2">
          {data.cards.map((card, i) => <CardView key={i} card={card} onSend={onSend} />)}
        </div>
      )}
      {data.sources.length > 0 && (
        <div className="mt-2">
          <button onClick={() => setShowSources((v) => !v)} aria-expanded={showSources}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-spruce">
            <BookOpen size={14} /> {data.sources.length === 1 ? "1 source" : `${data.sources.length} sources`}
          </button>
          {showSources && (
            <ul className="mt-2 space-y-2">
              {data.sources.map((s) => (
                <li key={s.number} className="rounded-md border border-line bg-surface p-2.5 text-sm">
                  <div className="font-medium">[{s.number}] {s.title}: {s.section}</div>
                  <p className="mt-1 text-ink-soft">{s.snippet}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <RouteTrail trace={data.trace} />
      {showSuggestions && data.suggestions.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {data.suggestions.map((s) => (
            <button key={s} onClick={() => onSend(s)}
              className="rounded-full border border-line bg-surface px-3 py-1 text-sm hover:border-spruce">
              {s}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
