import { BatchExporter } from "./export.ts";
import { normalizeVaultPath } from "./paths.ts";
import { PermissionRegistry } from "./permissions.ts";
import { ShareLinkRegistry } from "./shares.ts";
import { DocumentStore } from "./store.ts";
import type { Actor, DocumentRecord, Role, ShareLink } from "./types.ts";

export class VaultService {
  readonly store: DocumentStore;
  readonly permissions: PermissionRegistry;
  readonly shares: ShareLinkRegistry;
  readonly exporter: BatchExporter;

  constructor() {
    this.store = new DocumentStore();
    this.permissions = new PermissionRegistry();
    this.shares = new ShareLinkRegistry();
    this.exporter = new BatchExporter(this.store, this.permissions);
  }

  putDocument(actor: Actor, id: string, path: string, content: string): DocumentRecord {
    if (!actor.userId || !actor.tenantId) {
      throw new Error("authentication required");
    }
    const normalized = normalizeVaultPath(path);
    const existing = this.store.getByPath(normalized);
    if (existing && existing.tenantId !== actor.tenantId) {
      throw new Error("forbidden: cross-tenant overwrite");
    }
    const doc = this.store.put({
      id,
      tenantId: actor.tenantId,
      path: normalized,
      content,
      ownerId: actor.userId,
    });
    this.permissions.grant(actor.tenantId, normalized, actor.userId, "owner");
    return doc;
  }

  grantAccess(actor: Actor, path: string, targetUserId: string, role: Role): void {
    const normalized = normalizeVaultPath(path);
    if (!this.permissions.canManage(actor, actor.tenantId, normalized)) {
      throw new Error("forbidden");
    }
    this.permissions.grant(actor.tenantId, normalized, targetUserId, role);
  }

  revokeFolderAccess(actor: Actor, folderPath: string, targetUserId: string): { grantsRevoked: number; sharesRevoked: number } {
    if (!actor.userId || !actor.tenantId) {
      throw new Error("authentication required");
    }
    const normalized = normalizeVaultPath(folderPath);
    if (!this.permissions.canManage(actor, actor.tenantId, normalized)) {
      throw new Error("forbidden");
    }
    const grantsRevoked = this.permissions.revokeSubtree(actor.tenantId, normalized, targetUserId);
    const sharesRevoked = this.shares.revokeForSubtree(actor.tenantId, normalized, targetUserId);
    return { grantsRevoked, sharesRevoked };
  }

  readDocument(actor: Actor, path: string): DocumentRecord {
    if (!actor.userId || !actor.tenantId) {
      throw new Error("authentication required");
    }
    const normalized = normalizeVaultPath(path);
    const doc = this.store.getByPath(normalized);
    if (!doc) {
      throw new Error(`document not found: ${normalized}`);
    }
    if (doc.tenantId !== actor.tenantId || !this.permissions.canRead(actor, doc.tenantId, doc.path)) {
      throw new Error("forbidden");
    }
    return doc;
  }

  createShareLink(actor: Actor, path: string, expiresAt: number): ShareLink {
    const doc = this.readDocument(actor, path);
    return this.shares.create(doc.tenantId, doc.path, actor.userId, expiresAt);
  }

  redeemShareLink(token: string, now: number): DocumentRecord {
    const link = this.shares.get(token);
    if (!link) {
      throw new Error("invalid share link");
    }
    if (link.revoked) {
      throw new Error("share link revoked");
    }
    if (link.expiresAt <= now) {
      throw new Error("share link expired");
    }
    const doc = this.store.getByPath(link.documentPath);
    if (!doc || doc.tenantId !== link.tenantId) {
      throw new Error("document not found");
    }
    return doc;
  }
}
