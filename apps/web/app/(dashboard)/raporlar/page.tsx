import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { ReportsView } from "@/components/reports/reports-view";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Raporlar — AI Finance Agent",
  description: "Türkçe PDF dönem raporları ve yetkili indirme geçmişi.",
};

export default async function ReportsPage() {
  if (!hasSupabasePublicEnv()) {
    return null;
  }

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
    .select("default_currency")
    .eq("id", user.id)
    .maybeSingle();

  return <ReportsView defaultCurrency={profile?.default_currency ?? "TRY"} />;
}
