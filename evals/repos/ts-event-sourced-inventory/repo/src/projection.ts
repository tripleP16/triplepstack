import type { InventoryEvent, Reservation, SkuStock } from "./types.ts";

export interface InventoryProjection {
  readonly stock: Map<string, SkuStock>;
  readonly reservations: Map<string, Reservation>;
}

export function buildProjection(events: readonly InventoryEvent[], _now: number): InventoryProjection {
  const stock = new Map<string, SkuStock>();
  const reservations = new Map<string, Reservation>();

  const getSku = (sku: string): SkuStock => {
    let entry = stock.get(sku);
    if (!entry) {
      entry = { onHand: 0, reserved: 0 };
      stock.set(sku, entry);
    }
    return entry;
  };

  for (const ev of events) {
    if (ev.type === "StockAdded") {
      getSku(ev.sku).onHand += ev.qty;
    } else if (ev.type === "OrderReserved") {
      for (const item of ev.items) {
        getSku(item.sku).reserved += item.qty;
      }
      reservations.set(ev.orderId, {
        orderId: ev.orderId,
        items: ev.items.map((i) => ({ ...i })),
        createdAt: ev.at,
        expiresAt: ev.expiresAt,
        status: "active",
      });
    } else if (ev.type === "ReservationCancelled") {
      const res = reservations.get(ev.orderId);
      if (res) {
        for (const item of res.items) {
          getSku(item.sku).reserved -= item.qty;
        }
        res.status = "cancelled";
      }
    } else if (ev.type === "ReservationFulfilled") {
      const res = reservations.get(ev.orderId);
      if (res) {
        for (const item of res.items) {
          const s = getSku(item.sku);
          s.reserved -= item.qty;
          s.onHand -= item.qty;
        }
        res.status = "fulfilled";
      }
    }
  }
  return { stock, reservations };
}
