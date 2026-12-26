-- FAZ 2 QA: pgTAP RLS & Trigger Doğrulama Test Paketi (`public.profiles`)
-- Tamamen sentetik, PII içermeyen test verileri kullanır ve ROLLBACK ile geri alınır.
-- Çalıştırma (Supabase CLI / PostgreSQL pgTAP):
--   supabase test db
--   veya psql -v ON_ERROR_STOP=1 -f supabase/tests/profiles_rls_test.sql

begin;

select plan(17);

-- 1. RLS etkinleştirme ve şema/fonksiyon güvenliği doğrulaması
select ok(
  (
    select c.relrowsecurity
    from pg_catalog.pg_class c
    join pg_catalog.pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relname = 'profiles'
  ),
  'public.profiles tablosunda Row Level Security (RLS) etkin olmalıdır'
);

select has_trigger(
  'auth',
  'users',
  'on_auth_user_created',
  'auth.users tablosunda on_auth_user_created trigger tanımlı olmalıdır'
);

-- 2. Trigger doğrulaması: auth.users eklemesinde public.profiles otomatik oluşmalıdır
insert into auth.users (id, email, raw_user_meta_data)
values
  (
    '11111111-1111-4111-8111-111111111111'::uuid,
    'user-a-synthetic@example.invalid',
    '{"display_name": "  Sentetik Kullanıcı A  "}'::jsonb
  ),
  (
    '22222222-2222-4222-8222-222222222222'::uuid,
    'user-b-synthetic@example.invalid',
    '{}'::jsonb
  );

select results_eq(
  $$
    select display_name, default_currency::text, timezone, ai_consent_accepted
    from public.profiles
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  $$ values ('Sentetik Kullanıcı A'::text, 'TRY'::text, 'Europe/Istanbul'::text, false) $$,
  'on_auth_user_created trigger User A profilini varsayılan değerlerle ve kırpılmış adla oluşturmalıdır'
);

select results_eq(
  $$
    select display_name, default_currency::text, timezone, ai_consent_accepted
    from public.profiles
    where id = '22222222-2222-4222-8222-222222222222'::uuid
  $$,
  $$ values (null::text, 'TRY'::text, 'Europe/Istanbul'::text, false) $$,
  'on_auth_user_created trigger boş meta veride display_name değerini NULL olarak oluşturmalıdır'
);

-- 3. `anon` rolü tüm işlemleri reddetmelidir
set local role anon;
select set_config('request.jwt.claims', '{"role":"anon"}', true);

select throws_ok(
  $$ select id from public.profiles $$,
  '42501',
  null,
  'anon rolü public.profiles tablosunu okuyamamalıdır'
);

select throws_ok(
  $$
    insert into public.profiles (id, display_name)
    values ('33333333-3333-4333-8333-333333333333'::uuid, 'Anon Deneme')
  $$,
  '42501',
  null,
  'anon rolü public.profiles tablosuna kayıt ekleyememelidir'
);

select throws_ok(
  $$
    update public.profiles
    set display_name = 'Anon Güncelleme'
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  '42501',
  null,
  'anon rolü public.profiles tablosunu güncelleyememelidir'
);

select throws_ok(
  $$
    delete from public.profiles
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  '42501',
  null,
  'anon rolü public.profiles tablosundan kayıt silememelidir'
);

-- 4. User A (authenticated): kendi profilini okuyabilmeli, güncelleyebilmeli, INSERT/DELETE/WITH CHECK engellenmeli
reset role;
set local role authenticated;
select set_config(
  'request.jwt.claims',
  '{"sub":"11111111-1111-4111-8111-111111111111","role":"authenticated"}',
  true
);

select results_eq(
  $$ select id from public.profiles $$,
  $$ values ('11111111-1111-4111-8111-111111111111'::uuid) $$,
  'User A yalnızca kendi profil satırını görebilmelidir'
);

select lives_ok(
  $$
    update public.profiles
    set
      display_name = 'Güncel Sentetik A',
      default_currency = 'EUR',
      timezone = 'UTC',
      ai_consent_accepted = true
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  'User A kendi profilini güncelleyebilmelidir'
);

select results_eq(
  $$
    select display_name, default_currency::text, timezone, ai_consent_accepted
    from public.profiles
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  $$ values ('Güncel Sentetik A'::text, 'EUR'::text, 'UTC'::text, true) $$,
  'User A güncellemesi kalıcı olarak okunabilmelidir'
);

select throws_ok(
  $$
    insert into public.profiles (id, display_name)
    values ('44444444-4444-4444-8444-444444444444'::uuid, 'Yetkisiz Ekleme')
  $$,
  '42501',
  null,
  'authenticated kullanıcı doğrudan INSERT yapamamalıdır'
);

select throws_ok(
  $$
    delete from public.profiles
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  '42501',
  null,
  'authenticated kullanıcı doğrudan DELETE yapamamalıdır'
);

select throws_ok(
  $$
    update public.profiles
    set id = '22222222-2222-4222-8222-222222222222'::uuid
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  '42501',
  null,
  'WITH CHECK politikası User A nın id sütununu User B id siyle değiştirmesini engellemelidir'
);

-- 5. User B (authenticated): kullanıcılar arası (cross-user) tam izolasyon
reset role;
set local role authenticated;
select set_config(
  'request.jwt.claims',
  '{"sub":"22222222-2222-4222-8222-222222222222","role":"authenticated"}',
  true
);

select results_eq(
  $$ select id from public.profiles $$,
  $$ values ('22222222-2222-4222-8222-222222222222'::uuid) $$,
  'User B yalnızca kendi profil satırını listeleyebilmelidir'
);

select is_empty(
  $$
    select id from public.profiles
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  'User B, User A nın profilini ID ile sorguladığında boş sonuç almalıdır'
);

-- User B, User A nın satırını güncellemeyi dener -> RLS nedeniyle 0 satır etkilenmelidir
update public.profiles
set display_name = 'Yetkisiz Değişiklik'
where id = '11111111-1111-4111-8111-111111111111'::uuid;

reset role;
select results_eq(
  $$
    select display_name
    from public.profiles
    where id = '11111111-1111-4111-8111-111111111111'::uuid
  $$,
  $$ values ('Güncel Sentetik A'::text) $$,
  'User B nin çapraz güncelleme denemesi User A profilini değiştirmemelidir'
);

select * from finish();

rollback;
