import type { Metadata } from "next";
import Link from "next/link";
import { AuthAlert } from "@/components/auth/auth-alert";
import { SignUpForm } from "@/components/auth/sign-up-form";
import { Card, CardContent, CardDescription, CardFooter, CardHeader } from "@/components/ui/card";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";

export const metadata: Metadata = {
  title: "Kayıt Ol — AI Finance Agent",
  description: "Ücretsiz eğitim ortamında AI Finance Agent hesabı oluşturun.",
};

export default function SignUpPage() {
  const envConfigured = hasSupabasePublicEnv();

  return (
    <Card className="shadow-sm">
      <CardHeader className="space-y-2 pb-4 text-center">
        <h1 className="text-2xl font-bold tracking-tight text-foreground">Hesap Oluştur</h1>
        <CardDescription>
          0 TL / ücretsiz katmanda kendi izole profilinizle (RLS korumalı) başlayın.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {!envConfigured ? (
          <AuthAlert
            variant="error"
            message="Ortam değişkenleri eksik: NEXT_PUBLIC_SUPABASE_URL ve NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY tanımlanana kadar kayıt işlemi çalışmayacaktır."
          />
        ) : null}

        <AuthAlert
          variant="info"
          message="Kayıt sırasında e-posta doğrulaması istenir. Eğitim amaçlı test hesabınızda gerçek finansal verilerinizi paylaşmayın."
        />

        <SignUpForm />
      </CardContent>

      <CardFooter className="justify-center border-t border-border/70 pt-5 text-sm text-muted-foreground">
        <p>
          Zaten hesabınız var mı?{" "}
          <Link
            href="/giris"
            className="font-semibold text-accent underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            Giriş Yap
          </Link>
        </p>
      </CardFooter>
    </Card>
  );
}
