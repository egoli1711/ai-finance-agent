import type { Metadata } from "next";
import Link from "next/link";
import { AuthAlert } from "@/components/auth/auth-alert";
import { SignInForm } from "@/components/auth/sign-in-form";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
} from "@/components/ui/card";
import { sanitizeRedirectPath } from "@/lib/auth/schemas";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";

export const metadata: Metadata = {
  title: "Giriş Yap — AI Finance Agent",
  description: "AI Finance Agent hesabınıza güvenli çerez tabanlı oturum ile giriş yapın.",
};

const ERROR_MESSAGES: Record<string, string> = {
  dogrulama_basarisiz:
    "E-posta veya oturum doğrulama bağlantısı geçersiz ya da süresi dolmuş. Lütfen tekrar giriş yapın veya yeni bağlantı talep edin.",
  yapilandirma_eksik:
    "Supabase genel ortam değişkenleri henüz tanımlanmadığı için kimlik doğrulama devre dışı.",
  oturum_gerekli: "Bu sayfaya erişmek için lütfen giriş yapın.",
};

const STATUS_MESSAGES: Record<string, string> = {
  cikis_yapildi: "Oturumunuz güvenli şekilde kapatıldı.",
  sifre_guncellendi: "Şifreniz güncellendi. Yeni şifrenizle giriş yapabilirsiniz.",
  kayit_basarili: "Hesabınız oluşturuldu. Doğrulama sonrası giriş yapabilirsiniz.",
};

function readSingleParam(value: string | string[] | undefined): string | undefined {
  return typeof value === "string" ? value : value?.[0];
}

interface SignInPageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export default async function SignInPage({ searchParams }: SignInPageProps) {
  const params = await searchParams;
  const nextPath = sanitizeRedirectPath(readSingleParam(params.next));
  const errorCode = readSingleParam(params.error);
  const messageCode = readSingleParam(params.mesaj) ?? readSingleParam(params.message);

  const errorBanner =
    errorCode && Object.hasOwn(ERROR_MESSAGES, errorCode) ? ERROR_MESSAGES[errorCode] : undefined;
  const infoBanner =
    messageCode && Object.hasOwn(STATUS_MESSAGES, messageCode)
      ? STATUS_MESSAGES[messageCode]
      : undefined;
  const envConfigured = hasSupabasePublicEnv();

  return (
    <Card className="shadow-sm">
      <CardHeader className="space-y-2 pb-4 text-center">
        <h1 className="text-2xl font-bold tracking-tight text-foreground">Giriş Yap</h1>
        <CardDescription>
          Kişisel finans kontrol panelinize erişmek için e-posta ve şifrenizi girin.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {!envConfigured ? (
          <AuthAlert
            variant="error"
            message="Ortam değişkenleri eksik: NEXT_PUBLIC_SUPABASE_URL ve NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY tanımlanana kadar giriş işlemi çalışmayacaktır."
          />
        ) : null}

        {errorBanner ? <AuthAlert variant="error" message={errorBanner} /> : null}
        {!errorBanner && infoBanner ? <AuthAlert variant="success" message={infoBanner} /> : null}

        <SignInForm nextPath={nextPath} />
      </CardContent>

      <CardFooter className="flex flex-col gap-2 border-t border-border/70 pt-5 text-center text-sm text-muted-foreground">
        <p>
          Henüz hesabınız yok mu?{" "}
          <Link
            href="/kayit"
            className="font-semibold text-accent underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            Ücretsiz Kayıt Ol
          </Link>
        </p>
      </CardFooter>
    </Card>
  );
}
