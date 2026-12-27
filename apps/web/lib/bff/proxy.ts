import { APPROVED_INTERNAL_API_ORIGINS } from "@/lib/security/constants";
import {
  readSecretFromEnvOrFile,
  type SecurityEnv,
} from "@/lib/security/guard";

export class UpstreamConfigError extends Error {
  public readonly status: number;

  constructor(message: string, status = 500) {
    super(message);
    this.name = "UpstreamConfigError";
    this.status = status;
  }
}

export type FetchLike = typeof fetch;

/**
 * Resolve and validate internal `VI_API_URL` (`http://vi-api:8000` by default).
 * Rejects any origin outside APPROVED_INTERNAL_API_ORIGINS to block SSRF even under env misconfig.
 */
export function resolveInternalApiOrigin(
  env: SecurityEnv = process.env as SecurityEnv,
): string {
  const configured = (env.VI_API_URL ?? "http://vi-api:8000").trim();
  let parsed: URL;
  try {
    parsed = new URL(configured);
  } catch {
    throw new UpstreamConfigError("Malformed VI_API_URL configuration", 500);
  }

  if (parsed.pathname !== "/" || parsed.search || parsed.hash) {
    throw new UpstreamConfigError(
      "VI_API_URL must be a bare internal origin without path/query",
      500,
    );
  }

  const normalizedOrigin = parsed.origin.toLowerCase();
  if (!APPROVED_INTERNAL_API_ORIGINS.has(normalizedOrigin)) {
    throw new UpstreamConfigError(
      `Unapproved VI_API_URL origin rejected (VSEC-24): ${normalizedOrigin}`,
      500,
    );
  }

  return normalizedOrigin;
}

/**
 * Validate path segments before joining onto VI_API_URL to prevent path traversal (`..`, `%2e`, `\`).
 */
export function sanitizeUpstreamPathSegments(segments: readonly string[]): string {
  if (segments.length === 0) {
    throw new UpstreamConfigError("Empty upstream path rejected", 400);
  }

  const cleaned: string[] = [];
  for (const seg of segments) {
    const decoded = decodeURIComponent(seg);
    if (
      !seg ||
      !decoded ||
      decoded === "." ||
      decoded === ".." ||
      decoded.includes("/") ||
      decoded.includes("\\") ||
      /[\x00-\x1f\x7f]/.test(decoded)
    ) {
      throw new UpstreamConfigError(
        "Disallowed path traversal or control character in BFF path",
        400,
      );
    }
    cleaned.push(encodeURIComponent(decoded));
  }

  return cleaned.join("/");
}

export interface ForwardToInternalApiOptions {
  upstreamPath: string;
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  ownerLogin: string;
  body?: string | Uint8Array | null;
  contentType?: string | null;
  queryString?: string;
  env?: SecurityEnv;
  fetchImpl?: FetchLike;
  timeoutMs?: number;
}

/**
 * Forward a verified BFF request strictly to internal `vi-api:8000` using `X-Service-Token`.
 * Client cookies, Authorization headers, and Mac tokens are never forwarded.
 */
export async function forwardToInternalApi(
  options: ForwardToInternalApiOptions,
): Promise<Response> {
  const env = options.env ?? (process.env as SecurityEnv);
  const fetchImpl = options.fetchImpl ?? fetch;
  const origin = resolveInternalApiOrigin(env);

  if (!options.upstreamPath.startsWith("/")) {
    throw new UpstreamConfigError("Upstream path must start with '/'", 500);
  }

  const webServiceToken = readSecretFromEnvOrFile(
    env.VI_WEB_SERVICE_TOKEN ?? env.VI_WEB_TOKEN,
    env.VI_WEB_TOKEN_FILE ?? env.VI_WEB_SERVICE_TOKEN_FILE,
    "/run/secrets/vi_web_token",
  );

  if (!webServiceToken) {
    throw new UpstreamConfigError(
      "Missing internal vi_web_token secret for BFF -> vi-api call (VSEC-10)",
      503,
    );
  }

  const qs =
    options.queryString && options.queryString.length > 0
      ? options.queryString.startsWith("?")
        ? options.queryString
        : `?${options.queryString}`
      : "";
  const targetUrl = `${origin}${options.upstreamPath}${qs}`;

  const headers = new Headers({
    Accept: "application/json",
    "X-Service-Token": webServiceToken,
    "X-Verified-Owner": options.ownerLogin,
  });

  if (options.contentType) {
    headers.set("Content-Type", options.contentType);
  } else if (options.body !== undefined && options.body !== null) {
    headers.set("Content-Type", "application/json");
  }

  const upstreamRes = await fetchImpl(targetUrl, {
    method: options.method,
    headers,
    body:
      options.body !== undefined && options.body !== null
        ? (options.body as BodyInit)
        : undefined,
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.timeout(options.timeoutMs ?? 15_000),
  });

  const payloadText = await upstreamRes.text();
  return new Response(payloadText, {
    status: upstreamRes.status,
    headers: {
      "Content-Type":
        upstreamRes.headers.get("Content-Type") ?? "application/json",
      "Cache-Control": "no-store",
    },
  });
}
