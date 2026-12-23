import { normalizeVaultPath } from "./paths.ts";
import type { DocumentRecord } from "./types.ts";

export class DocumentStore {
  private readonly docsByPath = new Map<string, DocumentRecord>();

  put(record: DocumentRecord): DocumentRecord {
    const normalized = normalizeVaultPath(record.path);
    const saved: DocumentRecord = { ...record, path: normalized };
    this.docsByPath.set(normalized, saved);
    return saved;
  }

  getByPath(path: string): DocumentRecord | undefined {
    return this.docsByPath.get(normalizeVaultPath(path));
  }

  deleteByPath(path: string): boolean {
    return this.docsByPath.delete(normalizeVaultPath(path));
  }

  listAll(): DocumentRecord[] {
    return [...this.docsByPath.values()];
  }
}
