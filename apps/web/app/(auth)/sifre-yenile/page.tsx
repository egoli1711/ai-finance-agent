import type { Metadata } from "next";
import Link from "next/link";
import { AuthAlert } from "@/components/auth/auth-alert";
import { UpdatePasswordForm } from "@/components/auth/update-password-form";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader } from "@/components/ui/card";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Yeni Şifre Belirle — AI Finance Agent",
  description: "Doğrulanmış kurtarma oturumu üzerinden yeni şifrenizi belirleyin.",
};

export default async function UpdatePasswordPage() {
  const envConfigured = hasSupabasePublicEnv();
  let hasVerifiedUser = false;

  if (envConfigured) {
    try {
      const supabase = await createClient();
      const {
        data: { user },
        error,
      } = await supabase.auth.getUser();
      hasVerifiedUser = Boolean(!error && user);
    } catch {
      hasVerifiedUser = false;
    }
  }

  return (
    <Card className="shadow-sm">
      <CardHeader className="space-y-2 pb-4 text-center">
        <h1 className="text-2xl font-bold tracking-tight text-foreground">Yeni Şifre Belirle</h1>
        <CardDescription>
          Hesabınız için en az 8 karakter uzunluğunda güçlü bir şifre oluşturun.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {!envConfigured ? (
          <AuthAlert
            variant="error"
            message="Ortam değişkenleri eksik: NEXT_PUBLIC_SUPABASE_URL ve NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY tanımlanmadan şifre güncellenemez."
          />
        ) : !hasVerifiedUser ? (
          <div className="space-y-4">
            <AuthAlert
              variant="error"
              message="Aktif bir şifre yenileme oturumu bulunamadı veya bağlantının süresi doldu. Lütfen yeni bir sıfırlama bağlantısı talep edin."
            />
            <Link
              href="/sifre-sifirla"
              className={cn(buttonVariants({ variant: "accent", size: "lg" }), "w-full")}
            >
              Yeni Sıfırlama Bağlantısı İste
            </Link>
          </div>
        ) : (
          <UpdatePasswordForm />
        )}
      </CardContent>

      <CardFooter className="justify-center border-t border-border/70 pt-5 text-sm text-muted-foreground">
        <Link
          href="/giris"
          className="font-semibold text-accent underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          Giriş sayfasına dön
        </Link>
      </CardFooter>
    </Card>
  );
}
