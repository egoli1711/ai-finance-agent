-- FAZ 2 Track 1B: profiles tablosu, strict RLS politikaları ve auth.users senkronizasyon trigger'ı
-- Not: FAZ 3 tabloları (transactions, categories, budgets, savings_goals) bu migration kapsamında değildir.

-- Exposed olmayan private şema (security definer fonksiyonları public içinde tutulmaz).
create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

-- Kullanıcı profil tablosu: auth.users ile bire bir (1:1) eşleşir.
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text,
  default_currency char(3) not null default 'TRY'
    constraint profiles_default_currency_check
    check (default_currency in ('TRY', 'USD', 'EUR', 'GBP')),
  timezone text not null default 'Europe/Istanbul',
  ai_consent_accepted boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.profiles is
  'Kullanıcı profil ayarları; auth.users(id) ile 1:1 bağlıdır ve RLS ile korunur.';
comment on column public.profiles.ai_consent_accepted is
  'Kullanıcının AI analiz veri işleme aydınlatma/onay tercihini tutar.';

-- RLS zorunlu: Data API'ye açık public şemasındaki her kullanıcı tablosu korunmalıdır.
alter table public.profiles enable row level security;

-- En az ayrıcalık (least privilege): anon erişimi ve istemci insert/delete tamamen kapalıdır.
revoke all on table public.profiles from public, anon, authenticated;
grant select, update on table public.profiles to authenticated;
grant select, insert, update, delete on table public.profiles to service_role;

-- Ayrı RLS politikaları: deprecated auth.role() yerine `to authenticated`,
-- initPlan önbellekleme için `(select auth.uid())` kullanılır.
drop policy if exists "profiles_select_own" on public.profiles;
create policy "profiles_select_own"
  on public.profiles
  for select
  to authenticated
  using ((select auth.uid()) = id);

drop policy if exists "profiles_update_own" on public.profiles;
create policy "profiles_update_own"
  on public.profiles
  for update
  to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id);

-- Yeni auth.users kaydında profil satırı oluşturur (security definer yalnızca private şemada).
-- display_name kullanıcı tarafından düzenlenebilir raw_user_meta_data içinden yalnızca kozmetik
-- başlangıç değeri olarak alınır; ASLA yetkilendirme amacıyla kullanılmaz.
create or replace function private.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, display_name)
  values (
    new.id,
    nullif(trim(coalesce(new.raw_user_meta_data ->> 'display_name', '')), '')
  )
  on conflict (id) do nothing;

  return new;
end;
$$;

revoke execute on function private.handle_new_user() from public, anon, authenticated;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row
  execute function private.handle_new_user();

-- Saf security invoker zaman damgası güncelleyici; yetki yükseltmesi yapmaz.
create or replace function public.set_updated_at()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists set_profiles_updated_at on public.profiles;
create trigger set_profiles_updated_at
  before update on public.profiles
  for each row
  execute function public.set_updated_at();
