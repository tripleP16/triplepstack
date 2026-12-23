import { isPathWithin, normalizeVaultPath } from "./paths.ts";
import type { ShareLink } from "./types.ts";

export class ShareLinkRegistry {
  private readonly links = new Map<string, ShareLink>();
  private seq = 0;

  create(tenantId: string, documentPath: string, createdBy: string, expiresAt: number): ShareLink {
    this.seq += 1;
    const token = `shr_${tenantId}_${this.seq}`;
    const link: ShareLink = {
      token,
      tenantId,
      documentPath: normalizeVaultPath(documentPath),
      createdBy,
      expiresAt,
      revoked: false,
    };
    this.links.set(token, link);
    return link;
  }

  get(token: string): ShareLink | undefined {
    return this.links.get(token);
  }

  revoke(token: string): boolean {
    const link = this.links.get(token);
    if (!link) return false;
    link.revoked = true;
    return true;
  }

  revokeForSubtree(tenantId: string, folderPath: string, createdBy: string): number {
    const normalized = normalizeVaultPath(folderPath);
    let count = 0;
    for (const link of this.links.values()) {
      if (
        !link.revoked &&
        link.tenantId === tenantId &&
        link.createdBy === createdBy &&
        isPathWithin(link.documentPath, normalized)
      ) {
        link.revoked = true;
        count += 1;
      }
    }
    return count;
  }

  listAll(): ShareLink[] {
    return [...this.links.values()];
  }
}
