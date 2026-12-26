import { randomUUID } from "node:crypto";
import { NextResponse } from "next/server";
import type { ApiErrorResponse, HealthResponse } from "@ai-finance/shared-contracts";

const SERVICE_NAME = "ai-finance-web";
const SERVICE_VERSION = "0.1.0";

export async function GET(): Promise<NextResponse<HealthResponse | ApiErrorResponse>> {
  try {
    const payload: HealthResponse = {
      status: "ok",
      service: SERVICE_NAME,
      version: SERVICE_VERSION,
      timestamp: new Date().toISOString(),
    };

    return NextResponse.json<HealthResponse>(payload, {
      status: 200,
      headers: {
        "Cache-Control": "no-store",
      },
    });
  } catch (error) {
    const requestId = randomUUID();
    const message = error instanceof Error ? error.name : "UnexpectedError";
    console.error("[health] unexpected error", { request_id: requestId, error_type: message });

    const errorPayload: ApiErrorResponse = {
      error: {
        code: "HEALTH_CHECK_FAILED",
        message: "Sağlık kontrolü sırasında beklenmeyen bir hata oluştu.",
        request_id: requestId,
        details: [],
      },
    };

    return NextResponse.json<ApiErrorResponse>(errorPayload, {
      status: 500,
      headers: {
        "Cache-Control": "no-store",
      },
    });
  }
}
