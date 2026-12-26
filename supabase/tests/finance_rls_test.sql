-- FAZ 15 QA: pgTAP RLS, Çapraz Kullanıcı İzolasyonu, FK Spoofing ve Append-Only Doğrulama Testleri
-- Tamamen sentetik, PII içermeyen test verileri kullanır ve ROLLBACK ile geri alınır.
-- Çalıştırma (Supabase CLI / PostgreSQL pgTAP):
--   supabase test db
--   veya psql -v ON_ERROR_STOP=1 -f supabase/tests/finance_rls_test.sql

begin;

select plan(42);

-- 1. Tüm temel finans ve ajan tablolarında RLS etkinleştirme doğrulaması (7)
select ok(
  (select c.relrowsecurity from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relname = 'categories'),
  'public.categories tablosunda RLS etkin olmalıdır'
);
select ok(
  (select c.relrowsecurity from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relname = 'transactions'),
  'public.transactions tablosunda RLS etkin olmalıdır'
);
select ok(
  (select c.relrowsecurity from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relname = 'budgets'),
  'public.budgets tablosunda RLS etkin olmalıdır'
);
select ok(
  (select c.relrowsecurity from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relname = 'savings_goals'),
  'public.savings_goals tablosunda RLS etkin olmalıdır'
);
select ok(
  (select c.relrowsecurity from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relname = 'analysis_jobs'),
  'public.analysis_jobs tablosunda RLS etkin olmalıdır'
);
select ok(
  (select c.relrowsecurity from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relname = 'reports'),
  'public.reports tablosunda RLS etkin olmalıdır'
);
select ok(
  (select c.relrowsecurity from pg_catalog.pg_class c join pg_catalog.pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relname = 'audit_events'),
  'public.audit_events tablosunda RLS etkin olmalıdır'
);

-- Sentetik test kullanıcıları (PII yok)
insert into auth.users (id, email, raw_user_meta_data)
values
  ('11111111-1111-4111-8111-111111111111'::uuid, 'finance-qa-a@example.invalid', '{}'::jsonb),
  ('22222222-2222-4222-8222-222222222222'::uuid, 'finance-qa-b@example.invalid', '{}'::jsonb);

-- 2. `anon` rolü hiçbir tabloyu okuyamamalıdır (7)
set local role anon;
select set_config('request.jwt.claims', '{"role":"anon"}', true);

select throws_ok($$ select id from public.categories $$, '42501', null, 'anon categories okuyamamalıdır');
select throws_ok($$ select id from public.transactions $$, '42501', null, 'anon transactions okuyamamalıdır');
select throws_ok($$ select id from public.budgets $$, '42501', null, 'anon budgets okuyamamalıdır');
select throws_ok($$ select id from public.savings_goals $$, '42501', null, 'anon savings_goals okuyamamalıdır');
select throws_ok($$ select id from public.analysis_jobs $$, '42501', null, 'anon analysis_jobs okuyamamalıdır');
select throws_ok($$ select id from public.reports $$, '42501', null, 'anon reports okuyamamalıdır');
select throws_ok($$ select id from public.audit_events $$, '42501', null, 'anon audit_events okuyamamalıdır');

-- 3. User A (authenticated): kendi verilerini oluşturabilmeli ve yönetebilmelidir (15)
reset role;
set local role authenticated;
select set_config(
  'request.jwt.claims',
  '{"sub":"11111111-1111-4111-8111-111111111111","role":"authenticated"}',
  true
);

select ok(
  (select count(*) >= 16 from public.categories where is_system = true),
  'authenticated kullanıcı 16 standart sistem kategorisini görebilmelidir'
);

select lives_ok(
  $$
    insert into public.categories (id, user_id, slug, name, kind, is_system)
    values (
      'aaaa1111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'ozel-hobi',
      'Özel Hobi A',
      'expense',
      false
    )
  $$,
  'User A kendi özel kategorisini oluşturabilmelidir'
);

select throws_ok(
  $$
    insert into public.categories (user_id, slug, name, kind, is_system)
    values (null, 'sahte-sistem', 'Sahte Sistem', 'expense', true)
  $$,
  '42501',
  null,
  'authenticated kullanıcı sistem kategorisi (is_system=true) ekleyememelidir'
);

select lives_ok(
  $$
    insert into public.financial_accounts (id, user_id, name, account_type, currency, opening_balance_minor)
    values (
      'bbbb1111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'Sentetik Nakit Hesap A',
      'cash',
      'TRY',
      100000
    )
  $$,
  'User A kendi manuel finans hesabını oluşturabilmelidir'
);

select lives_ok(
  $$
    insert into public.transactions (id, user_id, account_id, category_id, type, description, amount_minor, currency, occurred_at)
    values (
      'cccc1111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'bbbb1111-1111-4111-8111-111111111111'::uuid,
      'aaaa1111-1111-4111-8111-111111111111'::uuid,
      'expense',
      'Sentetik Hobi Harcaması',
      250000,
      'TRY',
      '2026-03-15T10:00:00Z'
    )
  $$,
  'User A kendi kategorisi ve hesabıyla işlem oluşturabilmelidir'
);

select results_eq(
  $$ select amount_minor from public.transactions where id = 'cccc1111-1111-4111-8111-111111111111'::uuid $$,
  $$ values (250000::bigint) $$,
  'User A kendi işleminin minor unit tutarını okuyabilmelidir'
);

select lives_ok(
  $$
    insert into public.budgets (id, user_id, category_id, period_year, period_month, limit_minor, currency)
    values (
      'dddd1111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'aaaa1111-1111-4111-8111-111111111111'::uuid,
      2026,
      3,
      500000,
      'TRY'
    )
  $$,
  'User A kendi bütçe limitini oluşturabilmelidir'
);

select lives_ok(
  $$
    insert into public.savings_goals (id, user_id, title, target_minor, current_minor, currency)
    values (
      'eeee1111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'Sentetik Acil Fon A',
      2000000,
      500000,
      'TRY'
    )
  $$,
  'User A kendi tasarruf hedefini oluşturabilmelidir'
);

select lives_ok(
  $$
    insert into public.analysis_jobs (id, user_id, status, input_type, currency)
    values (
      'ffff1111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'completed',
      'free_text',
      'TRY'
    )
  $$,
  'User A kendi analiz işini oluşturabilmelidir'
);

select lives_ok(
  $$
    insert into public.analysis_results (job_id, user_id, summary_json, metrics_json, critic_status, disclaimer)
    values (
      'ffff1111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      '{}'::jsonb,
      '{"net_cashflow_minor": 100000}'::jsonb,
      'approved',
      'Eğitim amaçlıdır.'
    )
  $$,
  'User A kendi analiz sonucunu kaydedebilmelidir'
);

select lives_ok(
  $$
    insert into public.recommendations (job_id, user_id, title, rationale, action, difficulty, priority)
    values (
      'ffff1111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'Abonelik İncelemesi',
      'Düzenli çıkış mevcut.',
      'Kullanılmayanları değerlendirin.',
      'easy',
      2
    )
  $$,
  'User A kendi önerisini oluşturabilmelidir'
);

select lives_ok(
  $$
    insert into public.reports (id, user_id, job_id, title, currency, snapshot_json)
    values (
      '99991111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'ffff1111-1111-4111-8111-111111111111'::uuid,
      'Sentetik Rapor A',
      'TRY',
      '{}'::jsonb
    )
  $$,
  'User A kendi raporunu oluşturabilmelidir'
);

select lives_ok(
  $$
    insert into public.audit_events (id, user_id, event_type, resource_type, resource_id)
    values (
      '88881111-1111-4111-8111-111111111111'::uuid,
      '11111111-1111-4111-8111-111111111111'::uuid,
      'report_created',
      'report',
      '99991111-1111-4111-8111-111111111111'
    )
  $$,
  'User A kendi audit_events kaydını ekleyebilmelidir'
);

select throws_ok(
  $$
    update public.audit_events
    set event_type = 'tampered'
    where id = '88881111-1111-4111-8111-111111111111'::uuid
  $$,
  '42501',
  null,
  'audit_events append-only olmalıdır; authenticated UPDATE reddedilmelidir'
);

select throws_ok(
  $$
    delete from public.audit_events
    where id = '88881111-1111-4111-8111-111111111111'::uuid
  $$,
  '42501',
  null,
  'audit_events append-only olmalıdır; authenticated DELETE reddedilmelidir'
);

-- 4. User B (authenticated): tam çapraz kullanıcı izolasyonu ve FK spoofing reddi (13)
reset role;
set local role authenticated;
select set_config(
  'request.jwt.claims',
  '{"sub":"22222222-2222-4222-8222-222222222222","role":"authenticated"}',
  true
);

select is_empty(
  $$ select id from public.categories where id = 'aaaa1111-1111-4111-8111-111111111111'::uuid $$,
  'User B, User A nın özel kategorisini görememelidir'
);

-- User B güncelleme denemesi -> 0 satır etkilenmeli
update public.categories
set name = 'Yetkisiz Değişiklik'
where id = 'aaaa1111-1111-4111-8111-111111111111'::uuid;

select is_empty(
  $$ select id from public.transactions $$,
  'User B, User A nın işlemlerini görememelidir'
);

select throws_ok(
  $$
    insert into public.transactions (user_id, category_id, type, description, amount_minor, currency, occurred_at)
    values (
      '22222222-2222-4222-8222-222222222222'::uuid,
      'aaaa1111-1111-4111-8111-111111111111'::uuid,
      'expense',
      'Cross-tenant category spoofing',
      1000,
      'TRY',
      '2026-03-15T10:00:00Z'
    )
  $$,
  '42501',
  null,
  'User B, User A nın category_id değeriyle işlem ekleyememelidir (FK spoofing engeli)'
);

select throws_ok(
  $$
    insert into public.transactions (user_id, account_id, type, description, amount_minor, currency, occurred_at)
    values (
      '22222222-2222-4222-8222-222222222222'::uuid,
      'bbbb1111-1111-4111-8111-111111111111'::uuid,
      'expense',
      'Cross-tenant account spoofing',
      1000,
      'TRY',
      '2026-03-15T10:00:00Z'
    )
  $$,
  '42501',
  null,
  'User B, User A nın account_id değeriyle işlem ekleyememelidir (FK spoofing engeli)'
);

select is_empty(
  $$ select id from public.budgets $$,
  'User B, User A nın bütçelerini görememelidir'
);

select throws_ok(
  $$
    insert into public.budgets (user_id, category_id, period_year, period_month, limit_minor, currency)
    values (
      '22222222-2222-4222-8222-222222222222'::uuid,
      'aaaa1111-1111-4111-8111-111111111111'::uuid,
      2026,
      3,
      50000,
      'TRY'
    )
  $$,
  '42501',
  null,
  'User B, User A nın category_id değeriyle bütçe ekleyememelidir'
);

select is_empty(
  $$ select id from public.savings_goals $$,
  'User B, User A nın tasarruf hedeflerini görememelidir'
);

select is_empty(
  $$ select id from public.analysis_jobs $$,
  'User B, User A nın analiz işlerini görememelidir'
);

select is_empty(
  $$ select id from public.reports $$,
  'User B, User A nın raporlarını görememelidir'
);

select throws_ok(
  $$
    insert into public.analysis_results (job_id, user_id, summary_json, metrics_json, critic_status, disclaimer)
    values (
      'ffff1111-1111-4111-8111-111111111111'::uuid,
      '22222222-2222-4222-8222-222222222222'::uuid,
      '{}'::jsonb,
      '{}'::jsonb,
      'approved',
      'Sahte'
    )
  $$,
  '42501',
  null,
  'User B, User A nın job_id değeriyle analysis_results ekleyememelidir'
);

select throws_ok(
  $$
    insert into public.reports (user_id, job_id, title, currency, snapshot_json)
    values (
      '22222222-2222-4222-8222-222222222222'::uuid,
      'ffff1111-1111-4111-8111-111111111111'::uuid,
      'Sahte Rapor',
      'TRY',
      '{}'::jsonb
    )
  $$,
  '42501',
  null,
  'User B, User A nın job_id değeriyle reports ekleyememelidir'
);

select is_empty(
  $$ select id from public.audit_events $$,
  'User B, User A nın audit_events kayıtlarını görememelidir'
);

reset role;
select results_eq(
  $$ select name from public.categories where id = 'aaaa1111-1111-4111-8111-111111111111'::uuid $$,
  $$ values ('Özel Hobi A'::text) $$,
  'User B nin çapraz güncelleme denemesi User A özel kategorisini değiştirmemelidir'
);

select * from finish();

rollback;
