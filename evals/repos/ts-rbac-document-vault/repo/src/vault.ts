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
    const normalized = normalizeVaultPath(path);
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
    if (!actor.isAdmin && !this.permissions.canRead(actor, actor.tenantId, path)) {
      throw new Error("forbidden");
    }
    this.permissions.grant(actor.tenantId, path, targetUserId, role);
  }

  readDocument(actor: Actor, path: string): DocumentRecord {
    const doc = this.store.getByPath(path);
    if (!doc) {
      throw new Error(`document not found: ${path}`);
    }
    if (!this.permissions.canRead(actor, doc.tenantId, doc.path)) {
      throw new Error("forbidden");
    }
    return doc;
  }

  createShareLink(actor: Actor, path: string, expiresAt: number): ShareLink {
    const doc = this.readDocument(actor, path);
    return this.shares.create(doc.tenantId, doc.path, actor.userId, expiresAt);
  }

  redeemShareLink(token: string, _now: number): DocumentRecord {
    const link = this.shares.get(token);
    if (!link) {
      throw new Error("invalid share link");
    }
    const doc = this.store.getByPath(link.documentPath);
    if (!doc) {
      throw new Error("document not found");
    }
    return doc;
  }
}
