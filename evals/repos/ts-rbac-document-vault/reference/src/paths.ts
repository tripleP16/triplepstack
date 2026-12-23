/** Hardened vault path normalization and hierarchy helpers. */

export function normalizeVaultPath(rawPath: string): string {
  if (typeof rawPath !== "string") {
    throw new Error("path must be a string");
  }
  if (rawPath.includes("\0")) {
    throw new Error("path cannot contain null bytes");
  }
  if (rawPath.includes("\\")) {
    throw new Error("path cannot contain backslashes");
  }
  const trimmed = rawPath.trim();
  if (!trimmed) {
    throw new Error("path must be non-empty");
  }
  const rawSegments = trimmed.split("/");
  const stack: string[] = [];
  for (const seg of rawSegments) {
    if (seg === "" || seg === ".") {
      continue;
    }
    if (seg === "..") {
      throw new Error("path traversal ('..') is not allowed");
    }
    stack.push(seg);
  }
  return stack.length === 0 ? "/" : `/${stack.join("/")}`;
}

export function isPathWithin(childPath: string, parentPath: string): boolean {
  const child = normalizeVaultPath(childPath);
  const parent = normalizeVaultPath(parentPath);
  if (parent === "/") {
    return true;
  }
  return child === parent || child.startsWith(`${parent}/`);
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
