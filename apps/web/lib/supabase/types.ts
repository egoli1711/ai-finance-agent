import type { CurrencyCode } from "@ai-finance/shared-contracts";

export interface Database {
  public: {
    Tables: {
      profiles: {
        Row: {
          id: string;
          display_name: string | null;
          default_currency: CurrencyCode;
          timezone: string;
          ai_consent_accepted: boolean;
          created_at: string;
          updated_at: string;
        };
        Insert: {
          id: string;
          display_name?: string | null;
          default_currency?: CurrencyCode;
          timezone?: string;
          ai_consent_accepted?: boolean;
          created_at?: string;
          updated_at?: string;
        };
        Update: {
          id?: string;
          display_name?: string | null;
          default_currency?: CurrencyCode;
          timezone?: string;
          ai_consent_accepted?: boolean;
          created_at?: string;
          updated_at?: string;
        };
        Relationships: [];
      };
      user_consents: {
        Row: {
          id: string;
          user_id: string;
          consent_type: string;
          version: string;
          accepted: boolean;
          accepted_at: string;
          created_at: string;
        };
        Insert: {
          id?: string;
          user_id: string;
          consent_type: string;
          version: string;
          accepted: boolean;
          accepted_at?: string;
          created_at?: string;
        };
        Update: {
          id?: string;
          user_id?: string;
          consent_type?: string;
          version?: string;
          accepted?: boolean;
          accepted_at?: string;
          created_at?: string;
        };
        Relationships: [];
      };
    };
    Views: Record<string, never>;
    Functions: Record<string, never>;
  };
}

export type ProfileRow = Database["public"]["Tables"]["profiles"]["Row"];
export type UserConsentRow = Database["public"]["Tables"]["user_consents"]["Row"];
