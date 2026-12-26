import { createServerClient } from "@supabase/ssr";
import { type NextRequest, NextResponse } from "next/server";
import { sanitizeRedirectPath } from "@/lib/auth/schemas";
import { getSupabasePublicEnv, hasSupabasePublicEnv } from "./env";
import type { Database } from "./types";

const PROTECTED_ROUTE_PREFIXES: readonly string[] = [
  "/dashboard",
  "/asistan",
  "/islemler",
  "/butce",
  "/raporlar",
  "/ayarlar",
] as const;

function isProtectedRoute(pathname: string): boolean {
  return PROTECTED_ROUTE_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
}

const NO_STORE_HEADERS: readonly [string, string][] = [
  ["Cache-Control", "private, no-cache, no-store, must-revalidate, max-age=0"],
  ["Expires", "0"],
  ["Pragma", "no-cache"],
] as const;

function applyCacheHeaders(response: NextResponse, cacheHeaders: Map<string, string>): void {
  for (const [key, value] of cacheHeaders.entries()) {
    response.headers.set(key, value);
  }
}

function createRedirectWithSession(
  targetUrl: URL,
  sourceResponse: NextResponse,
  cacheHeaders: Map<string, string>,
): NextResponse {
  const redirectResponse = NextResponse.redirect(targetUrl);

  for (const cookie of sourceResponse.cookies.getAll()) {
    redirectResponse.cookies.set(cookie);
  }

  applyCacheHeaders(redirectResponse, cacheHeaders);

  if (!redirectResponse.headers.has("cache-control")) {
    for (const [key, value] of NO_STORE_HEADERS) {
      redirectResponse.headers.set(key, value);
    }
  }

  return redirectResponse;
}

/**
 * Refreshes the Supabase session cookie on every matching request and enforces
 * route-level redirects using verified JWT claims (`getClaims()`).
 *
 * Uses a fresh server client per request to prevent cross-request session leaks.
 */
export async function updateSession(request: NextRequest): Promise<NextResponse> {
  if (!hasSupabasePublicEnv()) {
    return NextResponse.next({ request });
  }

  const { url, publishableKey } = getSupabasePublicEnv();
  let supabaseResponse = NextResponse.next({ request });
  const cacheHeaders = new Map<string, string>();

  const supabase = createServerClient<Database>(url, publishableKey, {
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet, headers) {
        for (const { name, value } of cookiesToSet) {
          request.cookies.set(name, value);
        }

        if (headers) {
          for (const [key, value] of Object.entries(headers)) {
            cacheHeaders.set(key, value);
          }
        }

        supabaseResponse = NextResponse.next({ request });

        for (const { name, value, options } of cookiesToSet) {
          supabaseResponse.cookies.set(name, value, options);
        }

        applyCacheHeaders(supabaseResponse, cacheHeaders);
      },
    },
  });

  // Do not run any code between createServerClient and getClaims().
  const { data } = await supabase.auth.getClaims();
  const claims = data?.claims;

  const { pathname, search } = request.nextUrl;
  const isProtectedDashboard = isProtectedRoute(pathname);
  const isGuestAuthPage = pathname === "/giris" || pathname === "/kayit";

  if (!claims && isProtectedDashboard) {
    const loginUrl = request.nextUrl.clone();
    loginUrl.pathname = "/giris";
    loginUrl.search = "";
    loginUrl.searchParams.set("next", sanitizeRedirectPath(`${pathname}${search}`));
    return createRedirectWithSession(loginUrl, supabaseResponse, cacheHeaders);
  }

  if (claims && isGuestAuthPage) {
    const dashboardUrl = request.nextUrl.clone();
    dashboardUrl.pathname = "/dashboard";
    dashboardUrl.search = "";
    return createRedirectWithSession(dashboardUrl, supabaseResponse, cacheHeaders);
  }

  return supabaseResponse;
}
