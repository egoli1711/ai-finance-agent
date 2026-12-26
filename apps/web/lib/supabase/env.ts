export interface SupabasePublicEnv {
  url: string;
  publishableKey: string;
}

function readPublicEnv(): { url: string | undefined; publishableKey: string | undefined } {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL?.trim();
  const publishableKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY?.trim();

  return {
    url: url && url.length > 0 ? url : undefined,
    publishableKey: publishableKey && publishableKey.length > 0 ? publishableKey : undefined,
  };
}

/**
 * Returns true when both public Supabase environment variables are configured.
 * Only reads publishable NEXT_PUBLIC_* variables — never secret or service-role keys.
 */
export function hasSupabasePublicEnv(): boolean {
  const { url, publishableKey } = readPublicEnv();
  return Boolean(url && publishableKey);
}

/**
 * Returns validated public Supabase client configuration or throws a clear error
 * if required environment variables are missing.
 */
export function getSupabasePublicEnv(): SupabasePublicEnv {
  const { url, publishableKey } = readPublicEnv();

  if (!url || !publishableKey) {
    throw new Error(
      "Supabase genel ortam değişkenleri eksik. NEXT_PUBLIC_SUPABASE_URL ve NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY tanımlanmalıdır.",
    );
  }

  return { url, publishableKey };
}
