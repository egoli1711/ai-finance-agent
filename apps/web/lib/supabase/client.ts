import { createBrowserClient } from "@supabase/ssr";
import { getSupabasePublicEnv } from "./env";
import type { Database } from "./types";

/**
 * Creates a Supabase client strictly for browser (Client Component) usage.
 * Uses only public URL and publishable key with cookie-based SSR session storage.
 */
export function createClient() {
  const { url, publishableKey } = getSupabasePublicEnv();
  return createBrowserClient<Database>(url, publishableKey);
}
