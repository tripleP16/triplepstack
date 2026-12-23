export interface OrderItem {
  readonly sku: string;
  readonly qty: number;
}

export interface WriteOptions {
  readonly expectedVersion?: number;
}

export type ReservationStatus = "active" | "cancelled" | "fulfilled" | "expired";

export interface Reservation {
  readonly orderId: string;
  readonly items: readonly OrderItem[];
  readonly createdAt: number;
  readonly expiresAt: number;
  status: ReservationStatus;
}

export interface SkuStock {
  onHand: number;
  reserved: number;
}

export type InventoryEvent =
  | { readonly type: "StockAdded"; readonly version: number; readonly at: number; readonly sku: string; readonly qty: number }
  | { readonly type: "OrderReserved"; readonly version: number; readonly at: number; readonly orderId: string; readonly items: readonly OrderItem[]; readonly expiresAt: number }
  | { readonly type: "ReservationCancelled"; readonly version: number; readonly at: number; readonly orderId: string }
  | { readonly type: "ReservationFulfilled"; readonly version: number; readonly at: number; readonly orderId: string };
