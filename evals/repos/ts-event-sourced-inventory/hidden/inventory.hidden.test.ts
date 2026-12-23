import test from "node:test";
import assert from "node:assert/strict";
import { Clock } from "{{REPO_DIR}}/src/clock.ts";
import { InventoryService } from "{{REPO_DIR}}/src/service.ts";

test("atomic multi-SKU reservation rolls back completely on partial shortage and is idempotent", () => {
  const clock = new Clock(100);
  const svc = new InventoryService(clock);
  svc.restock("sku-a", 10);
  svc.restock("sku-b", 2);
  const beforeVer = svc.eventStore.version;

  assert.throws(() =>
    svc.reserveOrder("ord-fail", [{ sku: "sku-a", qty: 5 }, { sku: "sku-b", qty: 3 }], 60),
  );
  // Zero partial reservation or stray events
  assert.equal(svc.getAvailable("sku-a"), 10);
  assert.equal(svc.getAvailable("sku-b"), 2);
  assert.equal(svc.eventStore.version, beforeVer);

  // Duplicate SKU in one order cannot bypass availability check
  assert.throws(() =>
    svc.reserveOrder("ord-dup-sku", [{ sku: "sku-b", qty: 2 }, { sku: "sku-b", qty: 1 }], 60),
  );
  assert.equal(svc.getAvailable("sku-b"), 2);

  // Idempotent repeat of active orderId does not double-reserve
  const r1 = svc.reserveOrder("ord-ok", [{ sku: "sku-a", qty: 4 }, { sku: "sku-b", qty: 2 }], 60);
  const r2 = svc.reserveOrder("ord-ok", [{ sku: "sku-a", qty: 4 }, { sku: "sku-b", qty: 2 }], 60);
  assert.equal(r1.orderId, r2.orderId);
  assert.equal(svc.getAvailable("sku-a"), 6);
  assert.equal(svc.getAvailable("sku-b"), 0);
});

test("expired reservations are reclaimed automatically in availability and projection rebuild", () => {
  const clock = new Clock(100);
  const svc = new InventoryService(clock);
  svc.restock("sku-a", 5);
  svc.reserveOrder("ord-1", [{ sku: "sku-a", qty: 5 }], 30);
  assert.equal(svc.getAvailable("sku-a"), 0);

  clock.advance(30);
  assert.equal(svc.getAvailable("sku-a"), 5);
  const proj = svc.rebuildProjection();
  assert.equal(proj.reservations.get("ord-1")?.status, "expired");
  assert.throws(() => svc.fulfillReservation("ord-1"));

  // New order can now claim the reclaimed stock
  svc.reserveOrder("ord-2", [{ sku: "sku-a", qty: 5 }], 30);
  assert.equal(svc.getAvailable("sku-a"), 0);
});

test("optimistic concurrency rejects stale expectedVersion without appending events", () => {
  const clock = new Clock(0);
  const svc = new InventoryService(clock);
  svc.restock("sku-a", 10);
  const v = svc.eventStore.version;
  svc.restock("sku-a", 5, { expectedVersion: v });
  assert.throws(() => svc.restock("sku-a", 1, { expectedVersion: v }), /version conflict/i);
  assert.throws(
    () => svc.reserveOrder("ord-stale", [{ sku: "sku-a", qty: 2 }], 60, { expectedVersion: v }),
    /version conflict/i,
  );
  assert.equal(svc.getAvailable("sku-a"), 15);
});

test("idempotent cancellation never inflates stock above onHand and rejects fulfilled orders", () => {
  const clock = new Clock(0);
  const svc = new InventoryService(clock);
  svc.restock("sku-a", 10);
  svc.reserveOrder("ord-c", [{ sku: "sku-a", qty: 4 }], 60);
  assert.equal(svc.getAvailable("sku-a"), 6);

  const c1 = svc.cancelReservation("ord-c");
  const c2 = svc.cancelReservation("ord-c");
  assert.equal(c1.status, "cancelled");
  assert.equal(c2.status, "cancelled");
  assert.equal(svc.getAvailable("sku-a"), 10);
  assert.throws(() => svc.fulfillReservation("ord-c"));

  // Fulfilled order cannot be cancelled
  svc.reserveOrder("ord-f", [{ sku: "sku-a", qty: 3 }], 60);
  svc.fulfillReservation("ord-f");
  assert.throws(() => svc.cancelReservation("ord-f"));
  assert.equal(svc.getOnHand("sku-a"), 7);
  assert.equal(svc.getAvailable("sku-a"), 7);
});
