"use client";

import { useState } from "react";
import Link from "next/link";
import { CircleAlert, CircleCheck, LifeBuoy, LogIn, Package, Truck } from "lucide-react";
import { api, ApiError, money, shortDate, type Card, type Order, type Product, type Ticket } from "@/lib/api";

const STATUS_STEPS = ["pending", "processing", "shipped", "delivered"];

function StockBadge({ product }: { product: Product }) {
  const styles = {
    in_stock: "bg-ok-soft text-ok",
    low_stock: "bg-blaze/20 text-ink",
    out_of_stock: "bg-danger-soft text-danger",
  }[product.stock_status];
  const text = {
    in_stock: `${product.stock_quantity} in stock`,
    low_stock: `Only ${product.stock_quantity} left`,
    out_of_stock: "Out of stock",
  }[product.stock_status];
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${styles}`}>{text}</span>;
}

function Products({ products }: { products: Product[] }) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {products.map((p) => (
        <article key={p.id} className="rounded-lg border border-line bg-surface p-3">
          <div className="text-xs text-ink-soft">{p.category}</div>
          <h4 className="font-display text-base font-semibold leading-tight">{p.name}</h4>
          <p className="mt-1 line-clamp-2 text-sm text-ink-soft">{p.description}</p>
          <div className="mt-2 flex items-center justify-between gap-2">
            <span className="font-semibold tabular-nums">{money(p.price, p.currency)}</span>
            <StockBadge product={p} />
          </div>
        </article>
      ))}
    </div>
  );
}

export function OrderSummary({ order }: { order: Order }) {
  const cancelled = order.status === "cancelled";
  const reached = STATUS_STEPS.indexOf(order.status);
  return (
    <article className="rounded-lg border border-line bg-surface p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="font-display text-base font-semibold">{order.order_number}</h4>
        <span className="text-sm text-ink-soft">
          Placed {shortDate(order.created_at)} · {order.shipping_city}
        </span>
      </div>
      {cancelled ? (
        <p className="mt-2 text-sm font-medium text-danger">Cancelled {shortDate(order.cancelled_at)}</p>
      ) : (
        <ol className="mt-3 grid grid-cols-4 gap-1" aria-label={`Status: ${order.status}`}>
          {STATUS_STEPS.map((step, i) => (
            <li key={step} className="text-xs">
              <div className={`h-1.5 rounded-full ${i <= reached ? "bg-spruce" : "bg-line"}`} />
              <span className={`mt-1 block capitalize ${i === reached ? "font-semibold text-ink" : "text-ink-soft"}`}>
                {step}
              </span>
            </li>
          ))}
        </ol>
      )}
      <ul className="mt-3 space-y-0.5 text-sm">
        {order.items.map((item) => (
          <li key={item.product_id} className="flex justify-between gap-2">
            <span>{item.quantity} × {item.name}</span>
            <span className="tabular-nums text-ink-soft">{money(item.unit_price * item.quantity, order.currency)}</span>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex flex-wrap justify-between gap-2 border-t border-line pt-2 text-sm">
        <span className="text-ink-soft">
          {order.tracking_number && <>Tracking {order.tracking_number}. </>}
          {order.estimated_delivery && !cancelled && <>Expected {shortDate(order.estimated_delivery)}</>}
        </span>
        <span className="font-semibold tabular-nums">{money(order.total, order.currency)}</span>
      </div>
    </article>
  );
}

function CancelConfirmation({ card }: { card: Extract<Card, { type: "cancel_confirmation" }> }) {
  const [state, setState] = useState<"idle" | "working" | "cancelled" | "kept" | "error">("idle");
  const [message, setMessage] = useState("");
  const path = `/api/orders/${card.order.order_number}/cancel`;

  async function act(kind: "confirm" | "decline") {
    setState("working");
    try {
      const res = await api<{ message: string }>(kind === "confirm" ? path : `${path}/decline`, {
        method: "POST",
        json: { confirmation_token: card.confirmation_token },
      });
      setMessage(res.message);
      setState(kind === "confirm" ? "cancelled" : "kept");
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Something went wrong.");
      setState("error");
    }
  }

  return (
    <div className="rounded-lg border-2 border-blaze bg-surface p-3">
      <p className="text-sm">
        Cancel <strong>{card.order.order_number}</strong> ({money(card.order.total, card.order.currency)})? The server
        re-checks the order before cancelling. This request expires in {card.expires_in_minutes} minutes.
      </p>
      {state === "idle" || state === "working" ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            onClick={() => act("confirm")}
            disabled={state === "working"}
            className="rounded-md bg-danger px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-60"
          >
            {state === "working" ? "Working…" : "Cancel order"}
          </button>
          <button
            onClick={() => act("decline")}
            disabled={state === "working"}
            className="rounded-md border border-line px-3 py-1.5 text-sm font-semibold disabled:opacity-60"
          >
            Keep order
          </button>
        </div>
      ) : (
        <p
          role="status"
          className={`mt-3 flex items-center gap-2 text-sm font-medium ${state === "error" ? "text-danger" : "text-ok"}`}
        >
          {state === "error" ? <CircleAlert size={16} /> : <CircleCheck size={16} />} {message}
        </p>
      )}
    </div>
  );
}

function TicketNotice({ ticket }: { ticket: Ticket }) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-line bg-spruce-soft p-3 text-sm">
      <LifeBuoy size={18} className="mt-0.5 shrink-0 text-spruce" />
      <div>
        <div className="font-semibold">Ticket {ticket.ticket_number} is open</div>
        <div className="text-ink-soft">Created {shortDate(ticket.created_at)}. Our team replies Mon–Sat, 10 AM–7 PM.</div>
      </div>
    </div>
  );
}

export function CardView({ card, onSend }: { card: Card; onSend: (text: string) => void }) {
  switch (card.type) {
    case "products":
      return <Products products={card.products} />;
    case "order":
      return <OrderSummary order={card.order} />;
    case "order_list":
      return (
        <div className="space-y-2">
          {card.orders.map((o) => (
            <button
              key={o.order_number}
              onClick={() => onSend(`Where is my order ${o.order_number}?`)}
              className="flex w-full items-center justify-between rounded-lg border border-line bg-surface px-3 py-2 text-left text-sm hover:border-spruce"
            >
              <span className="flex items-center gap-2 font-medium">
                {o.status === "shipped" ? <Truck size={16} /> : <Package size={16} />} {o.order_number}
              </span>
              <span className="capitalize text-ink-soft">{o.status} · {money(o.total, o.currency)}</span>
            </button>
          ))}
        </div>
      );
    case "cancel_confirmation":
      return <CancelConfirmation card={card} />;
    case "ticket":
      return <TicketNotice ticket={card.ticket} />;
    case "login_required":
      return (
        <Link
          href="/login"
          className="inline-flex items-center gap-2 rounded-md bg-spruce px-3 py-1.5 text-sm font-semibold text-paper"
        >
          <LogIn size={16} /> Sign in to continue
        </Link>
      );
    case "escalation_offer":
      return (
        <button
          onClick={() => onSend("Please pass my question to a human")}
          className="inline-flex items-center gap-2 rounded-md border border-spruce px-3 py-1.5 text-sm font-semibold text-spruce"
        >
          <LifeBuoy size={16} /> Send to support team
        </button>
      );
    default:
      return null;
  }
}
