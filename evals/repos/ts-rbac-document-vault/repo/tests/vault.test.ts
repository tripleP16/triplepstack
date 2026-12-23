import test from "node:test";
import assert from "node:assert/strict";
import { VaultService } from "../src/vault.ts";
import type { Actor } from "../src/types.ts";

test("owner can upload, share, and read document", () => {
  const vault = new VaultService();
  const alice: Actor = { userId: "alice", tenantId: "org1", isAdmin: true };
  const bob: Actor = { userId: "bob", tenantId: "org1" };

  vault.putDocument(alice, "d1", "/org1/finance/q4.txt", "revenue=100");
  vault.grantAccess(alice, "/org1/finance", "bob", "viewer");

  const doc = vault.readDocument(bob, "/org1/finance/q4.txt");
  assert.equal(doc.content, "revenue=100");

  const link = vault.createShareLink(bob, "/org1/finance/q4.txt", 2000);
  const shared = vault.redeemShareLink(link.token, 1500);
  assert.equal(shared.id, "d1");
});
