import { NextResponse } from "next/server";

export async function GET(): Promise<NextResponse> {
  return NextResponse.json(
    {
      status: "ok",
      service: "vi-web",
      bind: "127.0.0.1:18300",
      tailscaleServePort: 8443,
      tailscaleFunnel: false,
      allowCloudAi: process.env.VI_ALLOW_CLOUD_AI === "true",
    },
    {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    },
  );
}
