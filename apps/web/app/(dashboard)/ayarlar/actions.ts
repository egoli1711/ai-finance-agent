"use server";

import { revalidatePath } from "next/cache";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

export interface ConsentActionState {
  status: "idle" | "error" | "success";
  accepted?: boolean;
  message?: string;
}

const CONSENT_TYPE = "ai_data_processing";
const CONSENT_VERSION = "1.0-free-tier-synthetic";

export async function updateAiConsentAction(
  _prevState: ConsentActionState,
  formData: FormData,
): Promise<ConsentActionState> {
  const accepted = formData.get("accepted") === "true";

  if (!hasSupabasePublicEnv()) {
    return {
      status: "error",
      message: "Kimlik doğrulama servisi yapılandırılmadı.",
    };
  }

  try {
    const supabase = await createClient();
    const {
      data: { user },
      error: userError,
    } = await supabase.auth.getUser();

    if (userError || !user) {
      return {
        status: "error",
        message: "Oturumunuz doğrulanamadı. Lütfen tekrar giriş yapın.",
      };
    }

    const { error: consentError } = await supabase.from("user_consents").insert({
      user_id: user.id,
      consent_type: CONSENT_TYPE,
      version: CONSENT_VERSION,
      accepted,
    });

    if (consentError) {
      return {
        status: "error",
        message: "AI veri işleme onay kaydı oluşturulamadı. Lütfen tekrar deneyin.",
      };
    }

    const { error: profileError } = await supabase
      .from("profiles")
      .update({ ai_consent_accepted: accepted })
      .eq("id", user.id);

    if (profileError) {
      return {
        status: "error",
        message: "Onay tercihiniz profilinize işlenemedi. Lütfen sayfayı yenileyip tekrar deneyin.",
      };
    }
  } catch {
    return {
      status: "error",
      message: "Onay tercihi kaydedilirken beklenmeyen bir sorun oluştu.",
    };
  }

  revalidatePath("/ayarlar");
  revalidatePath("/dashboard");
  revalidatePath("/asistan");

  return {
    status: "success",
    accepted,
    message: accepted
      ? "AI veri işleme aydınlatma ve sentetik veri onayınız kaydedildi."
      : "AI veri işleme onayınız geri çekildi. Yeni onay verilene kadar AI analizi çalıştırmanız önerilmez.",
  };
}
