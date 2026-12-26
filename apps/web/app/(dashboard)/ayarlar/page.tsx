import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { SettingsView } from "@/components/settings/settings-view";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { getCachedProfile, getCachedUser } from "@/lib/supabase/request-cache";
import { createClient } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Ayarlar — AI Finance Agent",
  description: "Profil tercihleri, KVKK / AI veri işleme onayı ve hesap hakları.",
};

export default async function SettingsPage() {
  if (!hasSupabasePublicEnv()) {
    return null;
  }

  const {
    data: { user },
    error,
  } = await getCachedUser();

  if (error || !user) {
    redirect("/giris?error=oturum_gerekli");
  }

  const supabase = await createClient();
  const [profile, { data: latestConsent }] = await Promise.all([
    getCachedProfile(user.id),
    supabase
      .from("user_consents")
      .select("accepted, accepted_at, version")
      .eq("user_id", user.id)
      .eq("consent_type", "ai_data_processing")
      .order("accepted_at", { ascending: false })
      .limit(1)
      .maybeSingle(),
  ]);

  return (
    <SettingsView
      userEmail={user.email ?? ""}
      initialDisplayName={profile?.display_name ?? ""}
      initialCurrency={profile?.default_currency ?? "TRY"}
      initialTimezone={profile?.timezone ?? "Europe/Istanbul"}
      initialAiConsent={latestConsent?.accepted ?? profile?.ai_consent_accepted ?? false}
      lastConsentAt={latestConsent?.accepted_at ?? null}
      lastConsentVersion={latestConsent?.version ?? null}
    />
  );
}
