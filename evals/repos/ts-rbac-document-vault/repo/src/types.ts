export type Role = "owner" | "editor" | "viewer";

export interface Actor {
  readonly userId: string;
  readonly tenantId: string;
  readonly isAdmin?: boolean;
}

export interface DocumentRecord {
  readonly id: string;
  readonly tenantId: string;
  readonly path: string;
  readonly content: string;
  readonly ownerId: string;
}

export interface PermissionGrant {
  readonly tenantId: string;
  readonly path: string;
  readonly userId: string;
  readonly role: Role;
}

export interface ShareLink {
  readonly token: string;
  readonly tenantId: string;
  readonly documentPath: string;
  readonly createdBy: string;
  readonly expiresAt: number;
  revoked: boolean;
}
