import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { forwardToInternalApi, UpstreamConfigError } from "@/lib/bff/proxy";
import { mintStudioConfirmationTicket } from "@/lib/bff/studio-data";
import { resolveVerifiedRouteOwner } from "@/lib/security/guard";

const MintTicketSchema = z
  .object({
    episodeId: z
      .string()
      .min(3)
      .max(128)
      .regex(/^[a-z0-9][a-z0-9_-]*$/),
    artifactSha256: z
      .string()
      .regex(/^[a-fA-F0-9]{64}$/, "Expected 64-hex SHA-256 digest"),
    action: z.enum(["approve_draft", "approve_scheduled", "reject"]),
  })
  .strict();

export async function POST(request: NextRequest): Promise<Response> {
  const auth = resolveVerifiedRouteOwner(request);
  if (!auth.ok) {
    return NextResponse.json(
      { error: auth.error, detail: auth.detail },
      { status: auth.status, headers: { "Cache-Control": "no-store" } },
    );
  }
  const ownerLogin = auth.ownerLogin;

  let rawJson: unknown;
  try {
    rawJson = await request.json();
  } catch {
    return NextResponse.json(
      { error: "invalid_json", detail: "Malformed JSON request body." },
      { status: 400, headers: { "Cache-Control": "no-store" } },
    );
  }

  const parsed = MintTicketSchema.safeParse(rawJson);
  if (!parsed.success) {
    return NextResponse.json(
      {
        error: "validation_error",
        detail: "Invalid ticket mint request payload.",
        issues: parsed.error.issues.map((i) => i.message),
      },
      { status: 422, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (process.env.VI_BFF_STANDALONE_FALLBACK === "true") {
    try {
      const ticket = mintStudioConfirmationTicket({
        episodeId: parsed.data.episodeId,
        artifactSha256: parsed.data.artifactSha256,
        action: parsed.data.action,
        ownerLogin,
      });
      return NextResponse.json(
        {
          ticketId: ticket.ticketId,
          episodeId: ticket.episodeId,
          artifactSha256: ticket.artifactSha256,
          action: ticket.action,
          expiresAtIso: new Date(ticket.expiresAtMs).toISOString(),
          singleUse: true,
        },
        { status: 201, headers: { "Cache-Control": "no-store" } },
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : "Ticket mint failed";
      const status = message.includes("VSEC-38") ? 409 : 400;
      return NextResponse.json(
        { error: "ticket_mint_rejected", detail: message },
        { status, headers: { "Cache-Control": "no-store" } },
      );
    }
  }

  try {
    return await forwardToInternalApi({
      upstreamPath: "/api/v1/tickets/mint",
      method: "POST",
      ownerLogin,
      body: JSON.stringify(parsed.data),
    });
  } catch (err) {
    if (err instanceof UpstreamConfigError) {
      return NextResponse.json(
        { error: "upstream_config_error", detail: err.message },
        { status: err.status, headers: { "Cache-Control": "no-store" } },
      );
    }
    return NextResponse.json(
      {
        error: "upstream_unavailable",
        detail: "Internal vi-api backend unreachable while minting ticket.",
      },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
