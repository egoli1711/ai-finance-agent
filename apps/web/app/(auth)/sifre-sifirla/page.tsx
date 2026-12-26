import type { Metadata } from "next";
import Link from "next/link";
import { AuthAlert } from "@/components/auth/auth-alert";
import { ResetPasswordForm } from "@/components/auth/reset-password-form";
import { Card, CardContent, CardDescription, CardFooter, CardHeader } from "@/components/ui/card";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";

export const metadata: Metadata = {
  title: "Şifre Sıfırla — AI Finance Agent",
  description: "AI Finance Agent hesabınız için şifre sıfırlama bağlantısı talep edin.",
};

export default function ResetPasswordPage() {
  const envConfigured = hasSupabasePublicEnv();

  return (
    <Card className="shadow-sm">
      <CardHeader className="space-y-2 pb-4 text-center">
        <h1 className="text-2xl font-bold tracking-tight text-foreground">Şifre Sıfırlama</h1>
        <CardDescription>
          Kayıtlı e-posta adresinizi girin; güvenli yenileme bağlantısını size gönderelim.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {!envConfigured ? (
          <AuthAlert
            variant="error"
            message="Ortam değişkenleri eksik: NEXT_PUBLIC_SUPABASE_URL ve NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY tanımlanana kadar şifre sıfırlama çalışmayacaktır."
          />
        ) : null}

        <ResetPasswordForm />
      </CardContent>

      <CardFooter className="justify-center border-t border-border/70 pt-5 text-sm text-muted-foreground">
        <Link
          href="/giris"
          className="font-semibold text-accent underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          Giriş ekranına geri dön
        </Link>
      </CardFooter>
    </Card>
  );
}
