import test from "node:test";
import assert from "node:assert/strict";
import { Clock } from "../src/clock.ts";
import { InventoryService } from "../src/service.ts";

test("restock, reserve, and fulfill basic order", () => {
  const clock = new Clock(100);
  const svc = new InventoryService(clock);
  svc.restock("sku-a", 10);
  assert.equal(svc.getAvailable("sku-a"), 10);

  const res = svc.reserveOrder("ord-1", [{ sku: "sku-a", qty: 4 }], 60);
  assert.equal(res.status, "active");
  assert.equal(svc.getAvailable("sku-a"), 6);

  const done = svc.fulfillReservation("ord-1");
  assert.equal(done.status, "fulfilled");
  assert.equal(svc.getOnHand("sku-a"), 6);
  assert.equal(svc.getAvailable("sku-a"), 6);
});
