import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AiAssistantView } from "@/components/assistant/ai-assistant-view";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "AI Finans Asistanı — AI Finance Agent",
  description: "Çok ajanlı Türkçe finans analizi, netleştirme akışı ve onaylı işlem çıkarımı.",
};

interface AssistantPageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export default async function AssistantPage({ searchParams }: AssistantPageProps) {
  if (!hasSupabasePublicEnv()) {
    return null;
  }

  const params = await searchParams;
  const initialJobId = typeof params.job === "string" ? params.job : params.job?.[0];

  const supabase = await createClient();
  const {
    data: { user },
    error,
  } = await supabase.auth.getUser();

  if (error || !user) {
    redirect("/giris?error=oturum_gerekli");
  }

  const { data: profile } = await supabase
    .from("profiles")
    .select("default_currency, ai_consent_accepted")
    .eq("id", user.id)
    .maybeSingle();

  return (
    <AiAssistantView
      defaultCurrency={profile?.default_currency ?? "TRY"}
      aiConsentAccepted={profile?.ai_consent_accepted ?? false}
      initialJobId={initialJobId}
    />
  );
}
