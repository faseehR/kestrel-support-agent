"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, money, shortDate, type Order, type Product, type Ticket } from "@/lib/api";
import { useSession } from "@/lib/useSession";
import { RouteTrail } from "@/components/RouteTrail";

type Metrics = {
  conversations: number; customer_messages: number; customer_messages_24h: number;
  intents: Record<string, number>; tickets_total: number; tickets_open: number;
  escalations_by_reason: Record<string, number>; orders_cancelled_via_agent: number;
  audit_outcomes: Record<string, number>; products_out_of_stock: number;
  knowledge_index: { embedder: string; chunks: number; vector_store: string; warning: string | null };
  llm_mode: string;
};
type Audit = { id: number; actor_type: string; actor_user_id: number | null; action: string; target_type: string;
  target_id: string | null; outcome: string; reason: string | null; created_at: string };
type Convo = { id: string; customer: string; message_count: number; preview: string; updated_at: string };
type Msg = { id: number; role: string; content: string; intent: string | null; meta: { trace?: string[] } };

const TABS = ["Overview", "Tickets", "Conversations", "Orders", "Stock", "Audit log"] as const;
type Tab = (typeof TABS)[number];

const time = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export default function AdminPage() {
  const { user } = useSession();
  const [tab, setTab] = useState<Tab>("Overview");
  const [error, setError] = useState("");

  if (!user || user.role !== "admin") {
    return (
      <main className="mx-auto max-w-xl px-4 py-20">
        <h1 className="font-display text-3xl font-bold">Admin access only</h1>
        <p className="mt-2 text-ink-soft">Sign in with the demo admin account to view tickets, orders, stock and the audit log.</p>
        <Link href="/login" className="mt-6 inline-block rounded-md bg-spruce px-4 py-2 font-semibold text-paper">Go to sign in</Link>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl px-4 py-6 md:py-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Link href="/" className="text-sm text-spruce hover:underline">Back to chat</Link>
          <h1 className="mt-1 font-display text-3xl font-bold tracking-tight">Support desk</h1>
        </div>
        <ResetDemo onError={setError} />
      </header>
      <nav className="mt-6 flex gap-1 overflow-x-auto border-b border-line" aria-label="Admin sections">
        {TABS.map((t) => (
          <button key={t} onClick={() => { setTab(t); setError(""); }} aria-current={tab === t ? "page" : undefined}
            className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${tab === t ? "border-spruce text-ink" : "border-transparent text-ink-soft hover:text-ink"}`}>
            {t}
          </button>
        ))}
      </nav>
      {error && <p role="alert" className="mt-4 rounded-md bg-danger-soft p-3 text-sm text-danger">{error}</p>}
      <div className="mt-6">
        {tab === "Overview" && <Overview onError={setError} />}
        {tab === "Tickets" && <Tickets onError={setError} />}
        {tab === "Conversations" && <Conversations onError={setError} />}
        {tab === "Orders" && <Orders onError={setError} />}
        {tab === "Stock" && <Stock onError={setError} />}
        {tab === "Audit log" && <AuditLog onError={setError} />}
      </div>
    </main>
  );
}

type Props = { onError: (m: string) => void };

function useLoad<T>(path: string, onError: (m: string) => void) {
  const [data, setData] = useState<T | null>(null);
  const reload = useCallback(() => {
    api<T>(path).then(setData).catch((e) => onError(e instanceof ApiError ? e.message : "Couldn't load data."));
  }, [path, onError]);
  useEffect(() => { reload(); }, [reload]);
  return { data, reload };
}

function Stat({ label, value, note }: { label: string; value: number | string; note?: string }) {
  return (
    <div className="border-l-2 border-spruce pl-3">
      <div className="text-sm text-ink-soft">{label}</div>
      <div className="font-display text-3xl font-bold tabular-nums">{value}</div>
      {note && <div className="text-xs text-ink-soft">{note}</div>}
    </div>
  );
}

function Breakdown({ title, data }: { title: string; data: Record<string, number> }) {
  const entries = Object.entries(data).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map(([, v]) => v));
  return (
    <section>
      <h2 className="font-semibold">{title}</h2>
      {entries.length === 0 ? <p className="mt-2 text-sm text-ink-soft">Nothing recorded yet.</p> : (
        <ul className="mt-2 space-y-1.5">
          {entries.map(([k, v]) => (
            <li key={k} className="grid grid-cols-[9rem_1fr_2rem] items-center gap-2 text-sm">
              <span className="truncate">{k.replaceAll("_", " ")}</span>
              <span className="h-2 rounded-sm bg-spruce" style={{ width: `${(v / max) * 100}%` }} />
              <span className="text-right tabular-nums">{v}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Overview({ onError }: Props) {
  const { data } = useLoad<Metrics>("/api/admin/metrics", onError);
  if (!data) return <p className="text-ink-soft">Loading…</p>;
  return (
    <div className="space-y-8">
      <div className="grid grid-cols-2 gap-6 md:grid-cols-4">
        <Stat label="Conversations" value={data.conversations} note={`${data.customer_messages_24h} messages in 24 h`} />
        <Stat label="Open tickets" value={data.tickets_open} note={`${data.tickets_total} total`} />
        <Stat label="Cancelled by customers" value={data.orders_cancelled_via_agent} note="via confirmed chat flow" />
        <Stat label="Out-of-stock products" value={data.products_out_of_stock} />
      </div>
      <div className="grid gap-8 md:grid-cols-3">
        <Breakdown title="Requests by route" data={data.intents} />
        <Breakdown title="Escalations by reason" data={data.escalations_by_reason} />
        <Breakdown title="Sensitive actions by outcome" data={data.audit_outcomes} />
      </div>
      <p className="text-sm text-ink-soft">
        Answer mode: {data.llm_mode}. Knowledge index: {data.knowledge_index.chunks} chunks, {data.knowledge_index.embedder} embeddings, {data.knowledge_index.vector_store}.
        {data.knowledge_index.warning && <span className="text-danger"> {data.knowledge_index.warning}</span>}
      </p>
    </div>
  );
}

function Table({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-line text-ink-soft">
          <tr>{head.map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-line">{children}</tbody>
      </table>
    </div>
  );
}

function Tickets({ onError }: Props) {
  const { data, reload } = useLoad<Ticket[]>("/api/admin/tickets", onError);
  async function setStatus(id: number, status: string) {
    try { await api(`/api/admin/tickets/${id}`, { method: "PATCH", json: { status } }); reload(); }
    catch (e) { onError(e instanceof ApiError ? e.message : "Update failed."); }
  }
  if (!data) return <p className="text-ink-soft">Loading…</p>;
  if (!data.length) return <p className="text-ink-soft">No tickets yet. Ask the assistant to talk to a human to create one.</p>;
  return (
    <Table head={["Ticket", "Customer issue", "Reason", "Created", "Status"]}>
      {data.map((t) => (
        <tr key={t.id} className="align-top">
          <td className="px-3 py-2 font-medium">{t.ticket_number}<div className="text-xs font-normal text-ink-soft">{t.contact_email ?? "guest"}</div></td>
          <td className="max-w-md px-3 py-2"><p className="line-clamp-3 whitespace-pre-wrap">{t.issue}</p></td>
          <td className="px-3 py-2">{t.escalation_reason.replaceAll("_", " ")}</td>
          <td className="whitespace-nowrap px-3 py-2">{time(t.created_at)}</td>
          <td className="px-3 py-2">
            <select value={t.status} onChange={(e) => setStatus(t.id, e.target.value)} aria-label={`Status of ${t.ticket_number}`}
              className="rounded border border-line bg-surface px-2 py-1">
              {["open", "in_progress", "resolved", "closed"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
            </select>
          </td>
        </tr>
      ))}
    </Table>
  );
}

function Conversations({ onError }: Props) {
  const { data } = useLoad<Convo[]>("/api/admin/conversations", onError);
  const [selected, setSelected] = useState<string | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  async function open(id: string) {
    setSelected(id);
    try { setMessages(await api<Msg[]>(`/api/admin/conversations/${id}`)); }
    catch (e) { onError(e instanceof ApiError ? e.message : "Couldn't load conversation."); }
  }
  if (!data) return <p className="text-ink-soft">Loading…</p>;
  if (!data.length) return <p className="text-ink-soft">No conversations yet.</p>;
  return (
    <div className="grid gap-6 md:grid-cols-[18rem_1fr]">
      <ul className="space-y-1">
        {data.map((c) => (
          <li key={c.id}>
            <button onClick={() => open(c.id)}
              className={`w-full rounded-md px-3 py-2 text-left text-sm ${selected === c.id ? "bg-spruce-soft" : "hover:bg-spruce-soft/60"}`}>
              <div className="font-medium">{c.customer} <span className="font-normal text-ink-soft">· {c.message_count} messages</span></div>
              <div className="truncate text-ink-soft">{c.preview}</div>
            </button>
          </li>
        ))}
      </ul>
      <div className="space-y-4">
        {!selected && <p className="text-ink-soft">Pick a conversation to read it with the route the agent took.</p>}
        {messages.map((m) => (
          <div key={m.id} className={m.role === "user" ? "text-right" : ""}>
            <p className={`inline-block max-w-[90%] whitespace-pre-wrap rounded-lg px-3 py-2 text-left text-sm ${m.role === "user" ? "bg-spruce text-paper" : "bg-surface border border-line"}`}>{m.content}</p>
            {m.meta?.trace && <RouteTrail trace={m.meta.trace} />}
          </div>
        ))}
      </div>
    </div>
  );
}

function Orders({ onError }: Props) {
  const { data } = useLoad<Order[]>("/api/admin/orders", onError);
  if (!data) return <p className="text-ink-soft">Loading…</p>;
  return (
    <Table head={["Order", "Customer", "Items", "Total", "Status", "Placed"]}>
      {data.map((o) => (
        <tr key={o.order_number}>
          <td className="px-3 py-2 font-medium">{o.order_number}</td>
          <td className="px-3 py-2">{o.customer_name}</td>
          <td className="px-3 py-2">{o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}</td>
          <td className="whitespace-nowrap px-3 py-2 tabular-nums">{money(o.total, o.currency)}</td>
          <td className="px-3 py-2 capitalize">{o.status}</td>
          <td className="whitespace-nowrap px-3 py-2">{shortDate(o.created_at)}</td>
        </tr>
      ))}
    </Table>
  );
}

function Stock({ onError }: Props) {
  const { data, reload } = useLoad<Product[]>("/api/admin/products", onError);
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  async function save(id: number) {
    const quantity = Number(drafts[id]);
    if (!Number.isInteger(quantity) || quantity < 0) { onError("Stock must be a whole number of 0 or more."); return; }
    try {
      await api(`/api/admin/products/${id}/inventory`, { method: "PATCH", json: { quantity } });
      setDrafts((current) => {
        const next = { ...current };
        delete next[id];
        return next;
      });
      reload();
    } catch (e) { onError(e instanceof ApiError ? e.message : "Update failed."); }
  }
  if (!data) return <p className="text-ink-soft">Loading…</p>;
  return (
    <Table head={["Product", "Category", "Price", "Stock", ""]}>
      {data.map((p) => (
        <tr key={p.id}>
          <td className="px-3 py-2 font-medium">{p.name}<div className="text-xs font-normal text-ink-soft">{p.sku}</div></td>
          <td className="px-3 py-2">{p.category}</td>
          <td className="whitespace-nowrap px-3 py-2 tabular-nums">{money(p.price, p.currency)}</td>
          <td className="px-3 py-2">
            <input type="number" min={0} aria-label={`Stock for ${p.name}`}
              value={drafts[p.id] ?? String(p.stock_quantity)}
              onChange={(e) => setDrafts({ ...drafts, [p.id]: e.target.value })}
              className={`w-20 rounded border px-2 py-1 tabular-nums ${p.stock_quantity === 0 ? "border-danger" : "border-line"} bg-surface`} />
          </td>
          <td className="px-3 py-2">
            {drafts[p.id] !== undefined && drafts[p.id] !== String(p.stock_quantity) && (
              <button onClick={() => save(p.id)} className="rounded bg-spruce px-2.5 py-1 text-xs font-semibold text-paper">Save stock</button>
            )}
          </td>
        </tr>
      ))}
    </Table>
  );
}

function AuditLog({ onError }: Props) {
  const { data } = useLoad<Audit[]>("/api/admin/audit-logs", onError);
  if (!data) return <p className="text-ink-soft">Loading…</p>;
  if (!data.length) return <p className="text-ink-soft">No sensitive actions recorded yet.</p>;
  const tone = (o: string) => (o === "success" ? "text-ok" : o === "denied" ? "text-danger" : "text-ink-soft");
  return (
    <Table head={["When", "Who", "Action", "Target", "Outcome", "Reason"]}>
      {data.map((a) => (
        <tr key={a.id}>
          <td className="whitespace-nowrap px-3 py-2">{time(a.created_at)}</td>
          <td className="px-3 py-2">{a.actor_type}{a.actor_user_id ? ` #${a.actor_user_id}` : ""}</td>
          <td className="px-3 py-2">{a.action.replaceAll("_", " ")}</td>
          <td className="px-3 py-2">{a.target_id ?? a.target_type}</td>
          <td className={`px-3 py-2 font-medium ${tone(a.outcome)}`}>{a.outcome}</td>
          <td className="px-3 py-2 text-ink-soft">{a.reason?.replaceAll("_", " ") ?? ""}</td>
        </tr>
      ))}
    </Table>
  );
}

function ResetDemo({ onError }: Props) {
  const { signOut } = useSession();
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  async function reset() {
    try { await api("/api/admin/reset-demo", { method: "POST" }); signOut(); router.push("/login"); }
    catch (e) { onError(e instanceof ApiError ? e.message : "Reset failed."); }
  }
  return confirming ? (
    <div className="flex items-center gap-2 text-sm">
      <span>Erase all chats and tickets and restore the demo data?</span>
      <button onClick={reset} className="rounded bg-danger px-2.5 py-1 font-semibold text-white">Reset demo data</button>
      <button onClick={() => setConfirming(false)} className="px-2 py-1 text-ink-soft">Keep data</button>
    </div>
  ) : (
    <button onClick={() => setConfirming(true)} className="rounded-md border border-line px-3 py-1.5 text-sm">Reset demo data</button>
  );
}
