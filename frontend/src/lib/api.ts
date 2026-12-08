// Typed client for the FastAPI backend. The base URL comes from NEXT_PUBLIC_API_URL at build time.
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type User = { id: number; email: string; full_name: string; role: "customer" | "admin" };

export type Product = {
  id: number; sku: string; name: string; category: string; description: string;
  price: number; currency: string; is_active: boolean; stock_quantity: number;
  stock_status: "in_stock" | "low_stock" | "out_of_stock";
};

export type Order = {
  order_number: string; status: string; total: number; currency: string; shipping_city: string;
  tracking_number: string | null; estimated_delivery: string | null; created_at: string;
  cancelled_at: string | null; items: { product_id: number; name: string; quantity: number; unit_price: number }[];
  customer_name?: string; customer_email?: string;
};

export type Ticket = {
  id: number; ticket_number: string; customer_id: number | null; contact_email: string | null;
  issue: string; summary: string; escalation_reason: string; status: string; created_at: string;
};

export type Source = { number: number; title: string; section: string; snippet: string; doc_id: string };

export type Card =
  | { type: "products"; products: Product[] }
  | { type: "order"; order: Order }
  | { type: "order_list"; orders: Order[] }
  | { type: "cancel_confirmation"; order: Order; confirmation_token: string; expires_in_minutes: number }
  | { type: "ticket"; ticket: Ticket }
  | { type: "login_required" }
  | { type: "escalation_offer"; reason: string };

export type ChatResponse = {
  conversation_id: string; reply: string; intent: string; sources: Source[];
  cards: Card[]; suggestions: string[]; trace: string[];
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const TOKEN_KEY = "kestrel.token";
const USER_KEY = "kestrel.user";

export const session = {
  get token(): string | null {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  get user(): User | null {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? (JSON.parse(raw) as User) : null;
    } catch { return null; }
  },
  save(token: string, user: User) {
    try { localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(USER_KEY, JSON.stringify(user)); } catch {}
  },
  clear() {
    try { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(USER_KEY); } catch {}
  },
};

function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown })?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: string }).message);
  if (Array.isArray(detail)) return "Please check the form and try again.";
  if (status === 429) return "Too many requests. Wait a minute and try again.";
  return `The server returned an error (${status}).`;
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  const token = session.token;
  if (token) headers.Authorization = `Bearer ${token}`;
  if (init.json !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init, headers, body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
    });
  } catch {
    throw new ApiError(0, "Can't reach the support server. Check that the backend is running, then try again.");
  }
  const body = await response.json().catch(() => null);
  if (response.status === 401 && token) session.clear(); // expired session
  if (!response.ok) throw new ApiError(response.status, errorMessage(response.status, body));
  return body as T;
}

export const money = (amount: number, currency = "PKR") =>
  `${currency} ${amount.toLocaleString("en-PK", { maximumFractionDigits: 0 })}`;

export const shortDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—";
