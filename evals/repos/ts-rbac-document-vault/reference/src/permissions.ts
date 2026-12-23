import { ancestorPaths, isPathWithin, normalizeVaultPath } from "./paths.ts";
import type { Actor, PermissionGrant, Role } from "./types.ts";

export class PermissionRegistry {
  private grants: PermissionGrant[] = [];

  grant(tenantId: string, path: string, userId: string, role: Role): PermissionGrant {
    const normalized = normalizeVaultPath(path);
    this.grants = this.grants.filter(
      (g) => !(g.tenantId === tenantId && g.path === normalized && g.userId === userId),
    );
    const record: PermissionGrant = { tenantId, path: normalized, userId, role };
    this.grants.push(record);
    return record;
  }

  revokeExact(tenantId: string, path: string, userId: string): number {
    const normalized = normalizeVaultPath(path);
    const before = this.grants.length;
    this.grants = this.grants.filter(
      (g) => !(g.tenantId === tenantId && g.path === normalized && g.userId === userId),
    );
    return before - this.grants.length;
  }

  revokeSubtree(tenantId: string, folderPath: string, userId: string): number {
    const normalized = normalizeVaultPath(folderPath);
    const before = this.grants.length;
    this.grants = this.grants.filter(
      (g) => !(g.tenantId === tenantId && g.userId === userId && isPathWithin(g.path, normalized)),
    );
    return before - this.grants.length;
  }

  canRead(actor: Actor, tenantId: string, docPath: string): boolean {
    if (!actor.userId || !actor.tenantId || actor.tenantId !== tenantId) {
      return false;
    }
    if (actor.isAdmin) {
      return true;
    }
    const ancestors = new Set(ancestorPaths(docPath));
    return this.grants.some(
      (g) => g.tenantId === tenantId && g.userId === actor.userId && ancestors.has(g.path),
    );
  }

  canManage(actor: Actor, tenantId: string, docPath: string): boolean {
    if (!actor.userId || !actor.tenantId || actor.tenantId !== tenantId) {
      return false;
    }
    if (actor.isAdmin) {
      return true;
    }
    const ancestors = new Set(ancestorPaths(docPath));
    return this.grants.some(
      (g) => g.tenantId === tenantId && g.userId === actor.userId && g.role === "owner" && ancestors.has(g.path),
    );
  }

  listForUser(tenantId: string, userId: string): PermissionGrant[] {
    return this.grants.filter((g) => g.tenantId === tenantId && g.userId === userId);
  }
}
