import { Clock } from "./clock.ts";
import { EventStore } from "./events.ts";
import { buildProjection } from "./projection.ts";
import type { OrderItem, Reservation, WriteOptions } from "./types.ts";

export class InventoryService {
  readonly clock: Clock;
  readonly eventStore: EventStore;

  constructor(clock?: Clock) {
    this.clock = clock ?? new Clock(0);
    this.eventStore = new EventStore();
  }

  restock(sku: string, qty: number, options?: WriteOptions): number {
    if (!sku || !sku.trim()) {
      throw new Error("sku is required");
    }
    if (!Number.isInteger(qty) || qty <= 0) {
      throw new Error("qty must be a positive integer");
    }
    this.eventStore.append(
      {
        type: "StockAdded",
        version: this.eventStore.version + 1,
        at: this.clock.now(),
        sku,
        qty,
      },
      options?.expectedVersion,
    );
    return this.getAvailable(sku);
  }

  getAvailable(sku: string, now?: number): number {
    const proj = buildProjection(this.eventStore.all(), now ?? this.clock.now());
    const entry = proj.stock.get(sku);
    if (!entry) return 0;
    return entry.onHand - entry.reserved;
  }

  getOnHand(sku: string, now?: number): number {
    const proj = buildProjection(this.eventStore.all(), now ?? this.clock.now());
    return proj.stock.get(sku)?.onHand ?? 0;
  }

  reserveOrder(orderId: string, items: readonly OrderItem[], ttlSeconds: number, options?: WriteOptions): Reservation {
    if (!orderId || !orderId.trim()) {
      throw new Error("orderId is required");
    }
    if (items.length === 0) {
      throw new Error("items must be non-empty");
    }
    if (ttlSeconds <= 0) {
      throw new Error("ttlSeconds must be positive");
    }
    const now = this.clock.now();
    const proj = buildProjection(this.eventStore.all(), now);
    const existing = proj.reservations.get(orderId);
    if (existing && existing.status === "active") {
      return { ...existing, items: existing.items.map((i) => ({ ...i })) };
    }
    this.eventStore.assertVersion(options?.expectedVersion);

    // Combine duplicate SKUs and validate all quantities and availability atomically before appending.
    const totals = new Map<string, number>();
    for (const item of items) {
      if (!item.sku || !Number.isInteger(item.qty) || item.qty <= 0) {
        throw new Error(`invalid order item for ${item.sku}`);
      }
      totals.set(item.sku, (totals.get(item.sku) ?? 0) + item.qty);
    }
    for (const [sku, qty] of totals.entries()) {
      const entry = proj.stock.get(sku);
      const available = entry ? entry.onHand - entry.reserved : 0;
      if (available < qty) {
        throw new Error(`insufficient stock for ${sku}`);
      }
    }
    const normalizedItems: OrderItem[] = [...totals.entries()].map(([sku, qty]) => ({ sku, qty }));
    const expiresAt = now + ttlSeconds;
    this.eventStore.append(
      {
        type: "OrderReserved",
        version: this.eventStore.version + 1,
        at: now,
        orderId,
        items: normalizedItems,
        expiresAt,
      },
      options?.expectedVersion,
    );
    return {
      orderId,
      items: normalizedItems,
      createdAt: now,
      expiresAt,
      status: "active",
    };
  }

  cancelReservation(orderId: string): Reservation {
    const now = this.clock.now();
    const proj = buildProjection(this.eventStore.all(), now);
    const existing = proj.reservations.get(orderId);
    if (!existing) {
      throw new Error(`reservation not found: ${orderId}`);
    }
    if (existing.status === "fulfilled") {
      throw new Error(`cannot cancel fulfilled order: ${orderId}`);
    }
    if (existing.status === "cancelled" || existing.status === "expired") {
      return { ...existing, items: existing.items.map((i) => ({ ...i })) };
    }
    this.eventStore.append({
      type: "ReservationCancelled",
      version: this.eventStore.version + 1,
      at: now,
      orderId,
    });
    return { ...existing, status: "cancelled", items: existing.items.map((i) => ({ ...i })) };
  }

  fulfillReservation(orderId: string): Reservation {
    const now = this.clock.now();
    const proj = buildProjection(this.eventStore.all(), now);
    const existing = proj.reservations.get(orderId);
    if (!existing) {
      throw new Error(`reservation not found: ${orderId}`);
    }
    if (existing.status !== "active") {
      throw new Error(`cannot fulfill reservation in status '${existing.status}'`);
    }
    this.eventStore.append({
      type: "ReservationFulfilled",
      version: this.eventStore.version + 1,
      at: now,
      orderId,
    });
    return { ...existing, status: "fulfilled", items: existing.items.map((i) => ({ ...i })) };
  }

  rebuildProjection(now?: number) {
    return buildProjection(this.eventStore.all(), now ?? this.clock.now());
  }
}
