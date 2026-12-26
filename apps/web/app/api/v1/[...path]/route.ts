import { randomUUID } from "node:crypto";
import { cookies } from "next/headers";
import { type NextRequest, NextResponse } from "next/server";
import type { ApiErrorResponse } from "@ai-finance/shared-contracts";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

const ALLOWED_PREFIXES = new Set<string>([
  "categories",
  "transactions",
  "dashboard",
  "budgets",
  "goals",
  "analysis",
  "recommendations",
  "imports",
  "reports",
  "account",
  "auth",
]);

const SAFE_SEGMENT_PATTERN = /^[a-zA-Z0-9._-]+$/;
const AUTH_COOKIE_SINGLE_PATTERN = /^sb-.+-auth-token$/;
const AUTH_COOKIE_CHUNK_PATTERN = /^sb-(.+)-auth-token\.(\d+)$/;
const UPSTREAM_TIMEOUT_MS = 60_000;

function jsonError(
  status: number,
  code: string,
  message: string,
  requestId: string,
): NextResponse<ApiErrorResponse> {
  return NextResponse.json<ApiErrorResponse>(
    {
      error: {
        code,
        message,
        request_id: requestId,
        details: [],
      },
    },
    {
      status,
      headers: {
        "Cache-Control": "no-store",
        "X-Request-ID": requestId,
      },
    },
  );
}

function validateAndBuildPath(segments: string[] | undefined): string | null {
  if (!segments || segments.length === 0) {
    return null;
  }

  const root = segments[0];
  if (!root || !ALLOWED_PREFIXES.has(root)) {
    return null;
  }

  const safeSegments: string[] = [];
  for (const segment of segments) {
    if (
      segment.length === 0 ||
      segment === "." ||
      segment === ".." ||
      segment.includes("..") ||
      !SAFE_SEGMENT_PATTERN.test(segment)
    ) {
      return null;
    }

    try {
      const decoded = decodeURIComponent(segment);
      if (
        decoded.length === 0 ||
        decoded === "." ||
        decoded === ".." ||
        decoded.includes("/") ||
        decoded.includes("\\") ||
        decoded.includes(":")
      ) {
        return null;
      }
    } catch {
      return null;
    }

    safeSegments.push(segment);
  }

  return safeSegments.join("/");
}

function decodeCookiePayload(rawValue: string): string {
  const value = rawValue.trim();
  if (value.startsWith("base64-")) {
    const encoded = value.slice("base64-".length);
    return Buffer.from(encoded, "base64url").toString("utf8");
  }

  if (value.startsWith("%7B") || value.startsWith("%5B")) {
    try {
      return decodeURIComponent(value);
    } catch {
      return value;
    }
  }

  return value;
}

function extractJwtFromParsedCookie(parsed: unknown): string | null {
  let candidate: unknown = null;

  if (Array.isArray(parsed) && parsed.length > 0) {
    candidate = parsed[0];
  } else if (parsed && typeof parsed === "object" && "access_token" in parsed) {
    candidate = (parsed as { access_token?: unknown }).access_token;
  }

  if (typeof candidate !== "string") {
    return null;
  }

  const trimmed = candidate.trim();
  if (trimmed.length === 0 || /\s/.test(trimmed)) {
    return null;
  }

  // Must look like a compact JWS/JWT (header.payload.signature).
  if (trimmed.split(".").length !== 3) {
    return null;
  }

  return trimmed;
}

/**
 * Extracts the access token from Supabase SSR cookies strictly AFTER the caller
 * has already been authenticated via `supabase.auth.getUser()`.
 * Never calls `getSession()` on the server.
 */
async function getVerifiedAccessToken(): Promise<string | null> {
  const cookieStore = await cookies();
  const allCookies = cookieStore.getAll();

  const singleCookie = allCookies.find((cookie) => AUTH_COOKIE_SINGLE_PATTERN.test(cookie.name));
  let rawCombined: string | null = singleCookie?.value ?? null;

  if (!rawCombined) {
    const grouped = new Map<string, Array<{ index: number; value: string }>>();
    for (const cookie of allCookies) {
      const match = AUTH_COOKIE_CHUNK_PATTERN.exec(cookie.name);
      if (!match?.[1] || !match[2]) {
        continue;
      }
      const key = match[1];
      const index = Number.parseInt(match[2], 10);
      if (!Number.isSafeInteger(index)) {
        continue;
      }
      const list = grouped.get(key) ?? [];
      list.push({ index, value: cookie.value });
      grouped.set(key, list);
    }

    const firstGroup = grouped.values().next().value;
    if (firstGroup && firstGroup.length > 0) {
      rawCombined = firstGroup
        .toSorted((a, b) => a.index - b.index)
        .map((chunk) => chunk.value)
        .join("");
    }
  }

  if (!rawCombined) {
    return null;
  }

  try {
    const decoded = decodeCookiePayload(rawCombined);
    const parsed: unknown = JSON.parse(decoded);
    return extractJwtFromParsedCookie(parsed);
  } catch {
    return null;
  }
}

function getBackendBaseUrl(): URL | null {
  const raw = (process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
  try {
    const parsed = new URL(raw);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

async function handleProxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  const incomingRequestId = request.headers.get("x-request-id")?.trim();
  const requestId =
    incomingRequestId && /^[a-zA-Z0-9._-]{1,64}$/.test(incomingRequestId)
      ? incomingRequestId
      : randomUUID();

  const { path } = await context.params;
  const validatedPath = validateAndBuildPath(path);
  if (!validatedPath) {
    return jsonError(
      400,
      "INVALID_PROXY_PATH",
      "Geçersiz API uç noktası isteği reddedildi.",
      requestId,
    );
  }

  if (!hasSupabasePublicEnv()) {
    return jsonError(
      503,
      "AUTH_NOT_CONFIGURED",
      "Kimlik doğrulama servisi henüz yapılandırılmadı.",
      requestId,
    );
  }

  // Authorize caller strictly via verified getUser() server check.
  const supabase = await createClient();
  const {
    data: { user },
    error: userError,
  } = await supabase.auth.getUser();

  if (userError || !user) {
    return jsonError(
      401,
      "UNAUTHORIZED",
      "Bu işlem için oturum açmanız gerekiyor. Lütfen tekrar giriş yapın.",
      requestId,
    );
  }

  const accessToken = await getVerifiedAccessToken();
  if (!accessToken) {
    return jsonError(
      401,
      "ACCESS_TOKEN_MISSING",
      "Doğrulanmış oturum belirteci okunamadı. Lütfen çıkış yapıp tekrar giriş yapın.",
      requestId,
    );
  }

  const backendBase = getBackendBaseUrl();
  if (!backendBase) {
    return jsonError(
      503,
      "BACKEND_MISCONFIGURED",
      "Arka plan analiz servisi adresi geçersiz yapılandırılmış.",
      requestId,
    );
  }

  const targetUrl = new URL(`/api/v1/${validatedPath}`, backendBase);
  targetUrl.search = request.nextUrl.search;

  const forwardHeaders = new Headers();
  forwardHeaders.set("Authorization", `Bearer ${accessToken}`);
  forwardHeaders.set("X-Request-ID", requestId);

  const accept = request.headers.get("accept");
  if (accept) {
    forwardHeaders.set("Accept", accept);
  }

  const contentType = request.headers.get("content-type");
  if (contentType) {
    forwardHeaders.set("Content-Type", contentType);
  }

  const method = request.method.toUpperCase();
  let body: ArrayBuffer | undefined;
  if (method === "POST" || method === "PATCH" || method === "PUT" || method === "DELETE") {
    const rawBody = await request.arrayBuffer();
    if (rawBody.byteLength > 0) {
      body = rawBody;
    }
  }

  let upstreamResponse: Response;
  try {
    upstreamResponse = await fetch(targetUrl, {
      method,
      headers: forwardHeaders,
      body,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
    });
  } catch {
    return jsonError(
      503,
      "BACKEND_UNAVAILABLE",
      "Arka plan analiz servisine şu an ulaşılamıyor. Lütfen servisin çalıştığından emin olun.",
      requestId,
    );
  }

  const responseHeaders = new Headers();
  responseHeaders.set("Cache-Control", "no-store");
  responseHeaders.set("X-Request-ID", upstreamResponse.headers.get("x-request-id") ?? requestId);

  const upstreamContentType = upstreamResponse.headers.get("content-type");
  if (upstreamContentType) {
    responseHeaders.set("Content-Type", upstreamContentType);
  }

  const upstreamDisposition = upstreamResponse.headers.get("content-disposition");
  if (upstreamDisposition) {
    responseHeaders.set("Content-Disposition", upstreamDisposition);
  }

  if (upstreamResponse.status === 204) {
    return new Response(null, {
      status: 204,
      headers: responseHeaders,
    });
  }

  return new Response(upstreamResponse.body, {
    status: upstreamResponse.status,
    headers: responseHeaders,
  });
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  return await handleProxy(request, context);
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  return await handleProxy(request, context);
}

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  return await handleProxy(request, context);
}

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  return await handleProxy(request, context);
}
