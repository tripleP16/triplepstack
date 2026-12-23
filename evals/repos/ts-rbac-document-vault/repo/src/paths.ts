/** Vault path normalization and hierarchy helpers. */

export function normalizeVaultPath(rawPath: string): string {
  const trimmed = rawPath.trim();
  if (!trimmed) {
    throw new Error("path must be non-empty");
  }
  const withLead = trimmed.startsWith("/") ? trimmed : `/${trimmed}`;
  return withLead.replace(/\/+/g, "/");
}

export function isPathWithin(childPath: string, parentPath: string): boolean {
  const child = normalizeVaultPath(childPath);
  const parent = normalizeVaultPath(parentPath);
  return child.startsWith(parent);
}

export function ancestorPaths(path: string): string[] {
  const normalized = normalizeVaultPath(path);
  const parts = normalized.split("/").filter(Boolean);
  const out: string[] = ["/"];
  let current = "";
  for (const part of parts) {
    current += `/${part}`;
    out.push(current);
  }
  return out;
}
