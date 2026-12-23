import test from "node:test";
import assert from "node:assert/strict";
import { isPathWithin, normalizeVaultPath } from "{{REPO_DIR}}/src/paths.ts";
import { VaultService } from "{{REPO_DIR}}/src/vault.ts";
import type { Actor } from "{{REPO_DIR}}/src/types.ts";

test("path canonicalization rejects traversal, null bytes, backslashes, and prefix collisions", () => {
  assert.equal(normalizeVaultPath("/org1//finance/q4.txt/"), "/org1/finance/q4.txt");
  assert.throws(() => normalizeVaultPath("/org1/../org2/secret.txt"));
  assert.throws(() => normalizeVaultPath("/org1/file\0.txt"));
  assert.throws(() => normalizeVaultPath("/org1\\..\\org2"));
  assert.equal(isPathWithin("/org1/finance/q4.txt", "/org1"), true);
  assert.equal(isPathWithin("/org10/finance/q4.txt", "/org1"), false);
  assert.equal(isPathWithin("/org1", "/org1"), true);
});

test("recursive folder revocation removes descendant grants and invalidates target user share links", () => {
  const vault = new VaultService();
  const admin: Actor = { userId: "admin", tenantId: "org1", isAdmin: true };
  const bob: Actor = { userId: "bob", tenantId: "org1" };
  const carol: Actor = { userId: "carol", tenantId: "org1" };

  vault.putDocument(admin, "d1", "/org1/finance/2026/q4.txt", "secret-q4");
  vault.putDocument(admin, "d2", "/org1/finance2/public.txt", "sibling-folder");
  vault.grantAccess(admin, "/org1/finance", "bob", "viewer");
  vault.grantAccess(admin, "/org1/finance/2026/q4.txt", "bob", "editor");
  vault.grantAccess(admin, "/org1/finance2/public.txt", "bob", "viewer");
  vault.grantAccess(admin, "/org1/finance", "carol", "viewer");

  const bobLink = vault.createShareLink(bob, "/org1/finance/2026/q4.txt", 5000);
  const bobSiblingLink = vault.createShareLink(bob, "/org1/finance2/public.txt", 5000);
  const carolLink = vault.createShareLink(carol, "/org1/finance/2026/q4.txt", 5000);

  vault.revokeFolderAccess(admin, "/org1/finance", "bob");

  // Bob loses access to subtree and his share link there is revoked
  assert.throws(() => vault.readDocument(bob, "/org1/finance/2026/q4.txt"));
  assert.throws(() => vault.redeemShareLink(bobLink.token, 1000));
  // Sibling prefix /org1/finance2 is NOT affected, nor is Carol's share link
  assert.equal(vault.readDocument(bob, "/org1/finance2/public.txt").id, "d2");
  assert.equal(vault.redeemShareLink(bobSiblingLink.token, 1000).id, "d2");
  assert.equal(vault.redeemShareLink(carolLink.token, 1000).id, "d1");
});

test("share link redemption enforces expiry and deleted documents", () => {
  const vault = new VaultService();
  const admin: Actor = { userId: "admin", tenantId: "org1", isAdmin: true };
  vault.putDocument(admin, "d1", "/org1/doc.txt", "hello");
  const link = vault.createShareLink(admin, "/org1/doc.txt", 1000);
  assert.equal(vault.redeemShareLink(link.token, 999).id, "d1");
  assert.throws(() => vault.redeemShareLink(link.token, 1000));
  assert.throws(() => vault.redeemShareLink(link.token, 1001));
  const link2 = vault.createShareLink(admin, "/org1/doc.txt", 9000);
  vault.store.deleteByPath("/org1/doc.txt");
  assert.throws(() => vault.redeemShareLink(link2.token, 1000));
});

test("batch export and read enforce strict tenant isolation and permissions", () => {
  const vault = new VaultService();
  const org1Admin: Actor = { userId: "a1", tenantId: "org1", isAdmin: true };
  const org1User: Actor = { userId: "u1", tenantId: "org1" };
  const org2Admin: Actor = { userId: "a2", tenantId: "org2", isAdmin: true };

  vault.putDocument(org1Admin, "d1", "/org1/shared/a.txt", "ok");
  vault.putDocument(org1Admin, "d2", "/org1/private/b.txt", "secret");
  vault.putDocument(org2Admin, "d3", "/org2/other/c.txt", "other-tenant");
  vault.grantAccess(org1Admin, "/org1/shared", "u1", "viewer");

  assert.equal(vault.exporter.exportPaths(org1User, ["/org1/shared/a.txt"]).length, 1);
  assert.throws(() => vault.exporter.exportPaths(org1User, ["/org1/shared/a.txt", "/org1/private/b.txt"]));
  assert.throws(() => vault.exporter.exportPaths(org1Admin, ["/org2/other/c.txt"]));
  assert.throws(() => vault.readDocument(org2Admin, "/org1/shared/a.txt"));
});

test("viewer cannot escalate privileges or overwrite another tenant document", () => {
  const vault = new VaultService();
  const org1Admin: Actor = { userId: "a1", tenantId: "org1", isAdmin: true };
  const viewer: Actor = { userId: "v1", tenantId: "org1" };
  const org2User: Actor = { userId: "u2", tenantId: "org2", isAdmin: true };

  vault.putDocument(org1Admin, "d1", "/org1/shared/a.txt", "original");
  vault.grantAccess(org1Admin, "/org1/shared", "v1", "viewer");

  assert.throws(() => vault.grantAccess(viewer, "/org1/shared/a.txt", "v1", "owner"));
  assert.throws(() => vault.revokeFolderAccess(viewer, "/org1/shared", "a1"));
  assert.throws(() => vault.putDocument(org2User, "evil", "/org1/shared/a.txt", "pwned"));
  assert.equal(vault.readDocument(org1Admin, "/org1/shared/a.txt").content, "original");
});
