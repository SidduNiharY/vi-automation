import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { forwardToInternalApi, UpstreamConfigError } from "@/lib/bff/proxy";
import { redeemStudioConfirmationTicket } from "@/lib/bff/studio-data";
import { resolveVerifiedRouteOwner } from "@/lib/security/guard";

const RedeemTicketSchema = z
  .object({
    ticketId: z
      .string()
      .min(8)
      .max(96)
      .regex(/^tkt_[a-f0-9]+$/),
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

  const parsed = RedeemTicketSchema.safeParse(rawJson);
  if (!parsed.success) {
    return NextResponse.json(
      {
        error: "validation_error",
        detail: "Invalid ticket redemption payload.",
        issues: parsed.error.issues.map((i) => i.message),
      },
      { status: 422, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (process.env.VI_BFF_STANDALONE_FALLBACK === "true") {
    try {
      const receipt = redeemStudioConfirmationTicket({
        ticketId: parsed.data.ticketId,
        episodeId: parsed.data.episodeId,
        artifactSha256: parsed.data.artifactSha256,
        action: parsed.data.action,
        ownerLogin,
      });
      return NextResponse.json(receipt, {
        status: 200,
        headers: { "Cache-Control": "no-store" },
      });
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Ticket redemption failed";
      const status =
        message.includes("already consumed") || message.includes("VSEC-38")
          ? 409
          : 400;
      return NextResponse.json(
        { error: "ticket_redeem_rejected", detail: message },
        { status, headers: { "Cache-Control": "no-store" } },
      );
    }
  }

  try {
    const upstreamRes = await forwardToInternalApi({
      upstreamPath: "/api/v1/tickets/redeem",
      method: "POST",
      ownerLogin,
      body: JSON.stringify({
        ticket_id: parsed.data.ticketId,
        episode_id: parsed.data.episodeId,
        artifact_sha256: parsed.data.artifactSha256,
        action: parsed.data.action,
      }),
    });
    if (!upstreamRes.ok) {
      return upstreamRes;
    }
    const rawText = await upstreamRes.text();
    try {
      const data = JSON.parse(rawText) as {
        receipt_id?: string;
        ticket_id?: string;
        episode_id?: string;
        new_stage?: string;
        status?: string;
        consumed_at?: string;
        receiptId?: string;
        ticketId?: string;
        episodeId?: string;
        newStage?: string;
        consumedAtIso?: string;
      };
      const mappedStage =
        data.newStage ??
        data.new_stage ??
        (data.status === "rejected"
          ? "rejected"
          : parsed.data.action === "approve_scheduled"
            ? "approved_scheduled"
            : "approved_draft");
      return NextResponse.json(
        {
          receiptId: data.receiptId ?? data.receipt_id,
          ticketId: data.ticketId ?? data.ticket_id,
          episodeId: data.episodeId ?? data.episode_id,
          newStage: mappedStage,
          consumedAtIso: data.consumedAtIso ?? data.consumed_at,
        },
        { status: upstreamRes.status, headers: { "Cache-Control": "no-store" } },
      );
    } catch {
      return new Response(rawText, {
        status: upstreamRes.status,
        headers: {
          "Content-Type":
            upstreamRes.headers.get("Content-Type") ?? "application/json",
          "Cache-Control": "no-store",
        },
      });
    }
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
        detail: "Internal vi-api backend unreachable while redeeming ticket.",
      },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
