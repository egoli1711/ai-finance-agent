import { cache } from "react";
import { createClient } from "./server";

/**
 * Per-request React.cache() helpers to deduplicate Supabase Auth and profile
 * lookups across Server Component layouts and pages within the same request.
 *
 * Uses strictly per-request memoization (zero module-level mutable state), so
 * it is safe for concurrent requests on Vercel Fluid Compute.
 */
export const getCachedUser = cache(async () => {
  const supabase = await createClient();
  return supabase.auth.getUser();
});

export const getCachedProfile = cache(async (userId: string) => {
  const supabase = await createClient();
  const { data } = await supabase
    .from("profiles")
    .select("display_name, default_currency, timezone, ai_consent_accepted")
    .eq("id", userId)
    .maybeSingle();
  return data;
});
