import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { TransactionsView } from "@/components/transactions/transactions-view";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "İşlemler — AI Finance Agent",
  description: "Manuel gelir/gider kayıtları ve önizleme onaylı CSV içe aktarma.",
};

export default async function TransactionsPage() {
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

  return <TransactionsView defaultCurrency={profile?.default_currency ?? "TRY"} />;
}
