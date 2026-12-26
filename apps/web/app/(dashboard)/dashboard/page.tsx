import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { DashboardOverview } from "@/components/dashboard/dashboard-overview";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { getCachedProfile, getCachedUser } from "@/lib/supabase/request-cache";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Kontrol Paneli — AI Finance Agent",
  description: "Deterministik kişisel finans özeti, kategori dağılımı ve bütçe grafikleri.",
};

interface DashboardPageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export default async function DashboardPage({ searchParams }: DashboardPageProps) {
  if (!hasSupabasePublicEnv()) {
    return null;
  }

  const params = await searchParams;
  const messageCode = typeof params.mesaj === "string" ? params.mesaj : params.mesaj?.[0];

  const {
    data: { user },
    error,
  } = await getCachedUser();

  if (error || !user) {
    redirect("/giris?error=oturum_gerekli");
  }

  const profile = await getCachedProfile(user.id);

  const greetingName =
    profile?.display_name && profile.display_name.trim().length > 0
      ? profile.display_name.trim()
      : (user.email ?? "Kullanıcı");

  return (
    <DashboardOverview
      greetingName={greetingName}
      initialCurrency={profile?.default_currency ?? "TRY"}
      passwordUpdated={messageCode === "sifre_guncellendi"}
    />
  );
}
