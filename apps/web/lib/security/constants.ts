/**
 * VSEC-01, VSEC-02, VSEC-24: Immutable security constants for vi-web BFF.
 * Bound strictly to 127.0.0.1:18300 behind Tailscale Serve :8443 (Funnel permanently OFF).
 */

export const DEFAULT_ALLOWED_HOSTS = [
  "127.0.0.1:18300",
  "localhost:18300",
  "127.0.0.1:3000",
  "localhost:3000",
] as const;

export const LOOPBACK_HOSTNAMES = new Set<string>([
  "127.0.0.1",
  "localhost",
  "[::1]",
  "::1",
]);

export const LOOPBACK_IPS = new Set<string>([
  "127.0.0.1",
  "::1",
  "::ffff:127.0.0.1",
]);

export const MUTATING_METHODS = new Set<string>([
  "POST",
  "PUT",
  "PATCH",
  "DELETE",
]);

export const APPROVED_INTERNAL_API_ORIGINS = new Set<string>([
  "http://vi-api:8000",
  "http://127.0.0.1:18000",
  "http://localhost:18000",
  "http://127.0.0.1:8000",
]);

export const CSP_NONCE_HEADER = "x-nonce";
export const VERIFIED_OWNER_HEADER = "x-vi-verified-owner";
