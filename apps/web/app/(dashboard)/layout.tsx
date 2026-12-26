import Link from "next/link";
import { redirect } from "next/navigation";
import { AuthAlert } from "@/components/auth/auth-alert";
import { AppShell } from "@/components/dashboard/app-shell";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { getCachedProfile, getCachedUser } from "@/lib/supabase/request-cache";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

export default async function DashboardLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  if (!hasSupabasePublicEnv()) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-background px-4 py-12">
        <Card className="w-full max-w-lg shadow-sm">
          <CardHeader>
            <h1 className="text-xl font-bold text-foreground">Yapılandırma Gerekli</h1>
            <CardDescription>
              Uygulama panelini görüntülemek için Supabase genel ortam değişkenlerinin tanımlanması
              gerekiyor.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <AuthAlert
              variant="error"
              message="NEXT_PUBLIC_SUPABASE_URL ve NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY tanımlı olmadığı için oturum doğrulaması yapılamadı."
            />
            <Link
              href="/"
              className={cn(buttonVariants({ variant: "default" }), "w-full sm:w-auto")}
            >
              Ana Sayfaya Dön
            </Link>
          </CardContent>
        </Card>
      </div>
    );
  }

  const {
    data: { user },
    error: userError,
  } = await getCachedUser();

  if (userError || !user) {
    redirect("/giris?error=oturum_gerekli");
  }

  const profile = await getCachedProfile(user.id);

  return (
    <AppShell
      userEmail={user.email ?? ""}
      displayName={profile?.display_name ?? null}
      defaultCurrency={profile?.default_currency ?? "TRY"}
    >
      {children}
    </AppShell>
  );
}
