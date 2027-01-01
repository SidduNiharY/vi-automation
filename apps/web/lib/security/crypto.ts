import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";

/**
 * Per-process random key used strictly for constant-time HMAC equality checks
 * so token comparisons never leak expected secret length or prefix timing.
 */
const PROCESS_COMPARE_KEY = randomBytes(32);

const NONCE_PATTERN = /^[A-Za-z0-9+/=_-]{16,64}$/;

/**
 * Generate a fresh per-request 144-bit cryptographic CSP nonce (VSEC-24).
 */
export function generateCspNonce(): string {
  return randomBytes(18).toString("base64");
}

/**
 * Constant-time token comparison (VSEC-24).
 * Computes 32-byte HMAC-SHA256 digests under a random per-process key and compares
 * them with `node:crypto.timingSafeEqual` so neither token length nor byte prefix leaks.
 */
export function constantTimeTokenEquals(
  provided: string | null | undefined,
  expected: string | null | undefined,
): boolean {
  const safeProvided = typeof provided === "string" ? provided : "";
  const safeExpected = typeof expected === "string" ? expected : "";
  const bothNonEmpty = safeProvided.length > 0 && safeExpected.length > 0;

  const digestProvided = createHmac("sha256", PROCESS_COMPARE_KEY)
    .update(safeProvided, "utf8")
    .digest();
  const digestExpected = createHmac("sha256", PROCESS_COMPARE_KEY)
    .update(safeExpected, "utf8")
    .digest();

  const digestsEqual = timingSafeEqual(digestProvided, digestExpected);
  return bothNonEmpty && digestsEqual;
}

/**
 * Build per-request strict Content-Security-Policy header (VSEC-24).
 * - NO `unsafe-eval`
 * - NO `unsafe-inline`
 * - NO external CDNs
 * - `frame-ancestors 'none'`
 */
export function buildStrictCsp(nonce: string): string {
  if (!NONCE_PATTERN.test(nonce)) {
    throw new Error("Invalid CSP nonce format");
  }

  return [
    "default-src 'none'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'`,
    `style-src 'self' 'nonce-${nonce}'`,
    "img-src 'self' data: blob:",
    "media-src 'self' blob:",
    "font-src 'self'",
    "manifest-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

/**
 * Enforce SameSite=Strict, HttpOnly, Path=/ (and Secure over HTTPS) on Set-Cookie headers (VSEC-24).
 */
export function enforceSameSiteStrictCookie(
  rawCookie: string,
  isHttps: boolean,
): string {
  const parts = rawCookie
    .split(";")
    .map((segment) => segment.trim())
    .filter((segment) => segment.length > 0);

  const [nameValue, ...attrs] = parts;
  if (!nameValue || !nameValue.includes("=")) {
    throw new Error("Malformed Set-Cookie header");
  }

  const filteredAttrs = attrs.filter((attr) => {
    const lower = attr.toLowerCase();
    return (
      !lower.startsWith("samesite=") &&
      lower !== "httponly" &&
      lower !== "secure" &&
      !lower.startsWith("path=")
    );
  });

  filteredAttrs.push("Path=/", "HttpOnly", "SameSite=Strict");
  if (isHttps) {
    filteredAttrs.push("Secure");
  }

  return [nameValue, ...filteredAttrs].join("; ");
}
