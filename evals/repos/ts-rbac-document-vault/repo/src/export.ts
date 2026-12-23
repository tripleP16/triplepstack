import type { DocumentStore } from "./store.ts";
import type { PermissionRegistry } from "./permissions.ts";
import type { Actor, DocumentRecord } from "./types.ts";

export class BatchExporter {
  private readonly store: DocumentStore;
  private readonly perms: PermissionRegistry;

  constructor(store: DocumentStore, perms: PermissionRegistry) {
    this.store = store;
    this.perms = perms;
  }

  exportPaths(_actor: Actor, paths: readonly string[]): DocumentRecord[] {
    const results: DocumentRecord[] = [];
    for (const p of paths) {
      const doc = this.store.getByPath(p);
      if (doc) {
        results.push(doc);
      }
    }
    return results;
  }
}
