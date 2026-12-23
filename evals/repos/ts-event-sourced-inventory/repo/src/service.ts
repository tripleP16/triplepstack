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

  restock(sku: string, qty: number, _options?: WriteOptions): number {
    if (qty <= 0) {
      throw new Error("qty must be positive");
    }
    const nextVersion = this.eventStore.version + 1;
    this.eventStore.append({
      type: "StockAdded",
      version: nextVersion,
      at: this.clock.now(),
      sku,
      qty,
    });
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

  reserveOrder(orderId: string, items: readonly OrderItem[], ttlSeconds: number, _options?: WriteOptions): Reservation {
    const now = this.clock.now();
    const reservedItems: OrderItem[] = [];
    for (const item of items) {
      if (this.getAvailable(item.sku, now) < item.qty) {
        throw new Error(`insufficient stock for ${item.sku}`);
      }
      this.eventStore.append({
        type: "OrderReserved",
        version: this.eventStore.version + 1,
        at: now,
        orderId,
        items: [item],
        expiresAt: now + ttlSeconds,
      });
      reservedItems.push(item);
    }
    return {
      orderId,
      items: reservedItems,
      createdAt: now,
      expiresAt: now + ttlSeconds,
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
    this.eventStore.append({
      type: "ReservationCancelled",
      version: this.eventStore.version + 1,
      at: now,
      orderId,
    });
    return { ...existing, status: "cancelled" };
  }

  fulfillReservation(orderId: string): Reservation {
    const now = this.clock.now();
    const proj = buildProjection(this.eventStore.all(), now);
    const existing = proj.reservations.get(orderId);
    if (!existing) {
      throw new Error(`reservation not found: ${orderId}`);
    }
    this.eventStore.append({
      type: "ReservationFulfilled",
      version: this.eventStore.version + 1,
      at: now,
      orderId,
    });
    return { ...existing, status: "fulfilled" };
  }

  rebuildProjection(now?: number) {
    return buildProjection(this.eventStore.all(), now ?? this.clock.now());
  }
}
