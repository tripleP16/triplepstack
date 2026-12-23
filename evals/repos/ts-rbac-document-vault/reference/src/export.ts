import { normalizeVaultPath } from "./paths.ts";
import type { PermissionRegistry } from "./permissions.ts";
import type { DocumentStore } from "./store.ts";
import type { Actor, DocumentRecord } from "./types.ts";

export class BatchExporter {
  private readonly store: DocumentStore;
  private readonly perms: PermissionRegistry;

  constructor(store: DocumentStore, perms: PermissionRegistry) {
    this.store = store;
    this.perms = perms;
  }

  exportPaths(actor: Actor, paths: readonly string[]): DocumentRecord[] {
    if (!actor.userId || !actor.tenantId) {
      throw new Error("authentication required");
    }
    const results: DocumentRecord[] = [];
    for (const rawPath of paths) {
      const normalized = normalizeVaultPath(rawPath);
      const doc = this.store.getByPath(normalized);
      if (!doc) {
        throw new Error(`document not found: ${normalized}`);
      }
      if (doc.tenantId !== actor.tenantId || !this.perms.canRead(actor, doc.tenantId, doc.path)) {
        throw new Error(`forbidden: ${normalized}`);
      }
      results.push(doc);
    }
    return results;
  }
}
