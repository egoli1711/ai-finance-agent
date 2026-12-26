import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { getSupabasePublicEnv } from "./env";
import type { Database } from "./types";

/**
 * Creates a fresh Supabase server client per request (never cached at module scope)
 * to prevent cross-request session leaks on Fluid Compute.
 *
 * Always use `supabase.auth.getUser()` in protected Server Components and Server
 * Actions, or `supabase.auth.getClaims()` in `proxy.ts`. Never call `getSession()`
 * on the server for authorization decisions.
 */
export async function createClient() {
  const { url, publishableKey } = getSupabasePublicEnv();
  const cookieStore = await cookies();

  return createServerClient<Database>(url, publishableKey, {
    cookies: {
      getAll() {
        return cookieStore.getAll();
      },
      setAll(cookiesToSet) {
        try {
          for (const { name, value, options } of cookiesToSet) {
            cookieStore.set(name, value, options);
          }
        } catch {
          // Called from a Server Component where response cookies are read-only.
          // proxy.ts is responsible for persisting refreshed session cookies.
        }
      },
    },
  });
}
