-- FAZ 3: Finans ve çok ajanlı analiz çekirdek şeması (13 yeni tablo; profiles ile toplam 14 tablo).
-- Güvenlik ilkeleri:
--   - public şemasındaki tüm tablolarda RLS zorunludur.
--   - `revoke all from public, anon, authenticated` ardından en az ayrıcalık (least privilege) grant verilir.
--   - Deprecated `auth.role()` yerine `to authenticated` ve initPlan önbelleklemesi için `(select auth.uid())` kullanılır.
--   - UPDATE politikalarında hem `using` hem `with check` tanımlıdır.
--   - Yabancı anahtar (FK) referanslarında çapraz kullanıcı (cross-tenant) spoofing'i engellemek için RLS `with check` içinde sahiplik doğrulaması yapılır.
--   - Parasal alanlar kayıpsız integer minor unit (`bigint`, örn. TRY için kuruş) olarak saklanır.

-- =============================================================================
-- 1. public.categories
-- =============================================================================
create table if not exists public.categories (
  id uuid primary key default gen_random_uuid(),
  user_id uuid null references auth.users(id) on delete cascade,
  slug text not null
    constraint categories_slug_format_check
    check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  name text not null
    constraint categories_name_nonempty_check
    check (length(trim(name)) > 0),
  kind text not null default 'expense'
    constraint categories_kind_check
    check (kind in ('income', 'expense', 'debt_payment', 'saving', 'both')),
  is_system boolean not null default false,
  is_essential boolean not null default false,
  color_token text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint categories_system_user_check
    check ((is_system = true and user_id is null) or (is_system = false and user_id is not null))
);

comment on table public.categories is
  'Sistem genelinde paylaşılan (is_system=true, user_id=null) ve kullanıcıya özel finans kategorileri.';

create unique index if not exists categories_system_slug_uidx
  on public.categories (slug)
  where user_id is null;

create unique index if not exists categories_user_slug_uidx
  on public.categories (user_id, slug)
  where user_id is not null;

create index if not exists categories_user_id_idx
  on public.categories (user_id)
  where user_id is not null;

alter table public.categories enable row level security;

revoke all on table public.categories from public, anon, authenticated;
grant select, insert, update, delete on table public.categories to authenticated;
grant select, insert, update, delete on table public.categories to service_role;

drop policy if exists "categories_select_system_or_own" on public.categories;
create policy "categories_select_system_or_own"
  on public.categories
  for select
  to authenticated
  using ((is_system = true and user_id is null) or (select auth.uid()) = user_id);

drop policy if exists "categories_insert_own" on public.categories;
create policy "categories_insert_own"
  on public.categories
  for insert
  to authenticated
  with check ((select auth.uid()) = user_id and is_system = false);

drop policy if exists "categories_update_own" on public.categories;
create policy "categories_update_own"
  on public.categories
  for update
  to authenticated
  using ((select auth.uid()) = user_id and is_system = false)
  with check ((select auth.uid()) = user_id and is_system = false);

drop policy if exists "categories_delete_own" on public.categories;
create policy "categories_delete_own"
  on public.categories
  for delete
  to authenticated
  using ((select auth.uid()) = user_id and is_system = false);

drop trigger if exists set_categories_updated_at on public.categories;
create trigger set_categories_updated_at
  before update on public.categories
  for each row
  execute function public.set_updated_at();

-- Standart 15 Türkçe sistem kategorisi + gelir-maas (idempotent seed).
insert into public.categories (user_id, slug, name, kind, is_system, is_essential, color_token)
values
  (null, 'konut-kira', 'Konut / Kira', 'expense', true, true, 'slate'),
  (null, 'faturalar', 'Faturalar', 'expense', true, true, 'sky'),
  (null, 'market-gida', 'Market / Gıda', 'expense', true, true, 'emerald'),
  (null, 'restoran-disarida-yemek', 'Restoran / Dışarıda Yemek', 'expense', true, false, 'amber'),
  (null, 'ulasim', 'Ulaşım', 'expense', true, true, 'indigo'),
  (null, 'saglik', 'Sağlık', 'expense', true, true, 'rose'),
  (null, 'egitim', 'Eğitim', 'expense', true, true, 'violet'),
  (null, 'cocuk-aile', 'Çocuk / Aile', 'expense', true, true, 'pink'),
  (null, 'giyim-kisisel-bakim', 'Giyim / Kişisel Bakım', 'expense', true, false, 'fuchsia'),
  (null, 'eglence', 'Eğlence', 'expense', true, false, 'orange'),
  (null, 'abonelikler', 'Abonelikler', 'expense', true, false, 'purple'),
  (null, 'borc-kredi-odemesi', 'Borç / Kredi Ödemesi', 'debt_payment', true, true, 'red'),
  (null, 'tasarruf', 'Tasarruf', 'saving', true, false, 'teal'),
  (null, 'vergi-resmi-odeme', 'Vergi / Resmi Ödeme', 'expense', true, true, 'stone'),
  (null, 'diger', 'Diğer', 'both', true, false, 'zinc'),
  (null, 'gelir-maas', 'Gelir / Maaş', 'income', true, false, 'green')
on conflict (slug) where user_id is null
do update set
  name = excluded.name,
  kind = excluded.kind,
  is_essential = excluded.is_essential,
  color_token = excluded.color_token
where (
  public.categories.name,
  public.categories.kind,
  public.categories.is_essential,
  public.categories.color_token
) is distinct from (
  excluded.name,
  excluded.kind,
  excluded.is_essential,
  excluded.color_token
);

-- =============================================================================
-- 2. public.financial_accounts
-- =============================================================================
create table if not exists public.financial_accounts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null
    constraint financial_accounts_name_nonempty_check
    check (length(trim(name)) > 0),
  account_type text not null
    constraint financial_accounts_type_check
    check (account_type in ('cash', 'bank_manual', 'credit_card_manual', 'savings_manual')),
  currency char(3) not null default 'TRY'
    constraint financial_accounts_currency_check
    check (currency in ('TRY', 'USD', 'EUR', 'GBP')),
  opening_balance_minor bigint not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.financial_accounts is
  'Kullanıcının manuel tanımladığı nakit/hesap/kart/birikim alanları (banka bağlantısı içermez).';

create index if not exists financial_accounts_user_created_idx
  on public.financial_accounts (user_id, created_at desc);

alter table public.financial_accounts enable row level security;

revoke all on table public.financial_accounts from public, anon, authenticated;
grant select, insert, update, delete on table public.financial_accounts to authenticated;
grant select, insert, update, delete on table public.financial_accounts to service_role;

drop policy if exists "financial_accounts_select_own" on public.financial_accounts;
create policy "financial_accounts_select_own"
  on public.financial_accounts
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "financial_accounts_insert_own" on public.financial_accounts;
create policy "financial_accounts_insert_own"
  on public.financial_accounts
  for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "financial_accounts_update_own" on public.financial_accounts;
create policy "financial_accounts_update_own"
  on public.financial_accounts
  for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "financial_accounts_delete_own" on public.financial_accounts;
create policy "financial_accounts_delete_own"
  on public.financial_accounts
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

drop trigger if exists set_financial_accounts_updated_at on public.financial_accounts;
create trigger set_financial_accounts_updated_at
  before update on public.financial_accounts
  for each row
  execute function public.set_updated_at();

-- =============================================================================
-- 3. public.transactions
-- =============================================================================
create table if not exists public.transactions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  account_id uuid null references public.financial_accounts(id) on delete set null,
  category_id uuid null references public.categories(id) on delete set null,
  type text not null
    constraint transactions_type_check
    check (type in ('income', 'expense', 'debt_payment', 'saving')),
  description text not null
    constraint transactions_description_nonempty_check
    check (length(trim(description)) > 0),
  amount_minor bigint not null
    constraint transactions_amount_nonnegative_check
    check (amount_minor >= 0),
  currency char(3) not null default 'TRY'
    constraint transactions_currency_check
    check (currency in ('TRY', 'USD', 'EUR', 'GBP')),
  occurred_at timestamptz not null,
  is_approximate boolean not null default false,
  source text not null default 'manual'
    constraint transactions_source_check
    check (source in ('manual', 'ai_extraction', 'csv_import')),
  external_hash text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.transactions is
  'Kullanıcının gelir, gider, borç ödemesi ve tasarruf hareketleri (tutarlar bigint minor unit).';

create index if not exists transactions_user_occurred_idx
  on public.transactions (user_id, occurred_at desc);

create index if not exists transactions_user_category_idx
  on public.transactions (user_id, category_id);

create index if not exists transactions_account_id_idx
  on public.transactions (account_id)
  where account_id is not null;

create index if not exists transactions_category_id_idx
  on public.transactions (category_id)
  where category_id is not null;

create unique index if not exists transactions_user_external_hash_uidx
  on public.transactions (user_id, external_hash)
  where external_hash is not null;

alter table public.transactions enable row level security;

revoke all on table public.transactions from public, anon, authenticated;
grant select, insert, update, delete on table public.transactions to authenticated;
grant select, insert, update, delete on table public.transactions to service_role;

drop policy if exists "transactions_select_own" on public.transactions;
create policy "transactions_select_own"
  on public.transactions
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "transactions_insert_own" on public.transactions;
create policy "transactions_insert_own"
  on public.transactions
  for insert
  to authenticated
  with check (
    (select auth.uid()) = user_id
    and (
      account_id is null
      or exists (
        select 1 from public.financial_accounts fa
        where fa.id = account_id and fa.user_id = (select auth.uid())
      )
    )
    and (
      category_id is null
      or exists (
        select 1 from public.categories c
        where c.id = category_id
          and ((c.is_system = true and c.user_id is null) or c.user_id = (select auth.uid()))
      )
    )
  );

drop policy if exists "transactions_update_own" on public.transactions;
create policy "transactions_update_own"
  on public.transactions
  for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check (
    (select auth.uid()) = user_id
    and (
      account_id is null
      or exists (
        select 1 from public.financial_accounts fa
        where fa.id = account_id and fa.user_id = (select auth.uid())
      )
    )
    and (
      category_id is null
      or exists (
        select 1 from public.categories c
        where c.id = category_id
          and ((c.is_system = true and c.user_id is null) or c.user_id = (select auth.uid()))
      )
    )
  );

drop policy if exists "transactions_delete_own" on public.transactions;
create policy "transactions_delete_own"
  on public.transactions
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

drop trigger if exists set_transactions_updated_at on public.transactions;
create trigger set_transactions_updated_at
  before update on public.transactions
  for each row
  execute function public.set_updated_at();

-- =============================================================================
-- 4. public.budgets
-- =============================================================================
create table if not exists public.budgets (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  category_id uuid null references public.categories(id) on delete cascade,
  period_year integer not null
    constraint budgets_period_year_check
    check (period_year between 2000 and 2100),
  period_month integer not null
    constraint budgets_period_month_check
    check (period_month between 1 and 12),
  limit_minor bigint not null
    constraint budgets_limit_nonnegative_check
    check (limit_minor >= 0),
  currency char(3) not null default 'TRY'
    constraint budgets_currency_check
    check (currency in ('TRY', 'USD', 'EUR', 'GBP')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.budgets is
  'Dönem bazlı kategori veya genel (category_id=null) aylık bütçe limitleri.';

create unique index if not exists budgets_user_category_period_uidx
  on public.budgets (user_id, category_id, period_year, period_month, currency)
  where category_id is not null;

create unique index if not exists budgets_user_overall_period_uidx
  on public.budgets (user_id, period_year, period_month, currency)
  where category_id is null;

create index if not exists budgets_user_period_idx
  on public.budgets (user_id, period_year, period_month);

create index if not exists budgets_category_id_idx
  on public.budgets (category_id)
  where category_id is not null;

alter table public.budgets enable row level security;

revoke all on table public.budgets from public, anon, authenticated;
grant select, insert, update, delete on table public.budgets to authenticated;
grant select, insert, update, delete on table public.budgets to service_role;

drop policy if exists "budgets_select_own" on public.budgets;
create policy "budgets_select_own"
  on public.budgets
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "budgets_insert_own" on public.budgets;
create policy "budgets_insert_own"
  on public.budgets
  for insert
  to authenticated
  with check (
    (select auth.uid()) = user_id
    and (
      category_id is null
      or exists (
        select 1 from public.categories c
        where c.id = category_id
          and ((c.is_system = true and c.user_id is null) or c.user_id = (select auth.uid()))
      )
    )
  );

drop policy if exists "budgets_update_own" on public.budgets;
create policy "budgets_update_own"
  on public.budgets
  for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check (
    (select auth.uid()) = user_id
    and (
      category_id is null
      or exists (
        select 1 from public.categories c
        where c.id = category_id
          and ((c.is_system = true and c.user_id is null) or c.user_id = (select auth.uid()))
      )
    )
  );

drop policy if exists "budgets_delete_own" on public.budgets;
create policy "budgets_delete_own"
  on public.budgets
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

drop trigger if exists set_budgets_updated_at on public.budgets;
create trigger set_budgets_updated_at
  before update on public.budgets
  for each row
  execute function public.set_updated_at();

-- =============================================================================
-- 5. public.savings_goals
-- =============================================================================
create table if not exists public.savings_goals (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null
    constraint savings_goals_title_nonempty_check
    check (length(trim(title)) > 0),
  target_minor bigint not null
    constraint savings_goals_target_positive_check
    check (target_minor > 0),
  current_minor bigint not null default 0
    constraint savings_goals_current_nonnegative_check
    check (current_minor >= 0),
  currency char(3) not null default 'TRY'
    constraint savings_goals_currency_check
    check (currency in ('TRY', 'USD', 'EUR', 'GBP')),
  target_date date,
  status text not null default 'active'
    constraint savings_goals_status_check
    check (status in ('active', 'completed', 'paused')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.savings_goals is
  'Kullanıcı tasarruf hedefleri ve birikim ilerlemesi.';

create index if not exists savings_goals_user_status_idx
  on public.savings_goals (user_id, status, target_date);

alter table public.savings_goals enable row level security;

revoke all on table public.savings_goals from public, anon, authenticated;
grant select, insert, update, delete on table public.savings_goals to authenticated;
grant select, insert, update, delete on table public.savings_goals to service_role;

drop policy if exists "savings_goals_select_own" on public.savings_goals;
create policy "savings_goals_select_own"
  on public.savings_goals
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "savings_goals_insert_own" on public.savings_goals;
create policy "savings_goals_insert_own"
  on public.savings_goals
  for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "savings_goals_update_own" on public.savings_goals;
create policy "savings_goals_update_own"
  on public.savings_goals
  for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "savings_goals_delete_own" on public.savings_goals;
create policy "savings_goals_delete_own"
  on public.savings_goals
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

drop trigger if exists set_savings_goals_updated_at on public.savings_goals;
create trigger set_savings_goals_updated_at
  before update on public.savings_goals
  for each row
  execute function public.set_updated_at();

-- =============================================================================
-- 6. public.analysis_jobs
-- =============================================================================
create table if not exists public.analysis_jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  status text not null default 'queued'
    constraint analysis_jobs_status_check
    check (status in ('queued', 'running', 'needs_input', 'completed', 'failed', 'cancelled')),
  input_type text not null default 'free_text'
    constraint analysis_jobs_input_type_check
    check (input_type in ('free_text', 'csv', 'manual')),
  period_start date,
  period_end date,
  currency char(3) not null default 'TRY'
    constraint analysis_jobs_currency_check
    check (currency in ('TRY', 'USD', 'EUR', 'GBP')),
  idempotency_key text,
  workflow_run_id text,
  error_code text,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  completed_at timestamptz,
  updated_at timestamptz not null default now(),
  constraint analysis_jobs_period_order_check
    check (period_start is null or period_end is null or period_end >= period_start)
);

comment on table public.analysis_jobs is
  'Asenkron çok ajanlı finans analiz işlerinin yaşam döngüsü ve durumları.';

create index if not exists analysis_jobs_user_created_idx
  on public.analysis_jobs (user_id, created_at desc);

create index if not exists analysis_jobs_user_status_idx
  on public.analysis_jobs (user_id, status);

create unique index if not exists analysis_jobs_user_idempotency_uidx
  on public.analysis_jobs (user_id, idempotency_key)
  where idempotency_key is not null;

alter table public.analysis_jobs enable row level security;

revoke all on table public.analysis_jobs from public, anon, authenticated;
grant select, insert, update, delete on table public.analysis_jobs to authenticated;
grant select, insert, update, delete on table public.analysis_jobs to service_role;

drop policy if exists "analysis_jobs_select_own" on public.analysis_jobs;
create policy "analysis_jobs_select_own"
  on public.analysis_jobs
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "analysis_jobs_insert_own" on public.analysis_jobs;
create policy "analysis_jobs_insert_own"
  on public.analysis_jobs
  for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "analysis_jobs_update_own" on public.analysis_jobs;
create policy "analysis_jobs_update_own"
  on public.analysis_jobs
  for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "analysis_jobs_delete_own" on public.analysis_jobs;
create policy "analysis_jobs_delete_own"
  on public.analysis_jobs
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

drop trigger if exists set_analysis_jobs_updated_at on public.analysis_jobs;
create trigger set_analysis_jobs_updated_at
  before update on public.analysis_jobs
  for each row
  execute function public.set_updated_at();

-- =============================================================================
-- 7. public.analysis_results
-- =============================================================================
create table if not exists public.analysis_results (
  id uuid primary key default gen_random_uuid(),
  job_id uuid not null unique references public.analysis_jobs(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  summary_json jsonb not null default '{}'::jsonb,
  metrics_json jsonb not null default '{}'::jsonb,
  insights_json jsonb not null default '[]'::jsonb,
  risks_json jsonb not null default '[]'::jsonb,
  critic_status text
    constraint analysis_results_critic_status_check
    check (critic_status in ('approved', 'needs_revision', 'needs_user_clarification')),
  needs_user_review boolean not null default true,
  disclaimer text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.analysis_results is
  'Doğrulanmış deterministik metrikler ve critic onayından geçmiş analiz sonuçları.';

create index if not exists analysis_results_user_created_idx
  on public.analysis_results (user_id, created_at desc);

alter table public.analysis_results enable row level security;

revoke all on table public.analysis_results from public, anon, authenticated;
grant select, insert, update, delete on table public.analysis_results to authenticated;
grant select, insert, update, delete on table public.analysis_results to service_role;

drop policy if exists "analysis_results_select_own" on public.analysis_results;
create policy "analysis_results_select_own"
  on public.analysis_results
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "analysis_results_insert_own" on public.analysis_results;
create policy "analysis_results_insert_own"
  on public.analysis_results
  for insert
  to authenticated
  with check (
    (select auth.uid()) = user_id
    and exists (
      select 1 from public.analysis_jobs j
      where j.id = job_id and j.user_id = (select auth.uid())
    )
  );

drop policy if exists "analysis_results_update_own" on public.analysis_results;
create policy "analysis_results_update_own"
  on public.analysis_results
  for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check (
    (select auth.uid()) = user_id
    and exists (
      select 1 from public.analysis_jobs j
      where j.id = job_id and j.user_id = (select auth.uid())
    )
  );

drop policy if exists "analysis_results_delete_own" on public.analysis_results;
create policy "analysis_results_delete_own"
  on public.analysis_results
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

drop trigger if exists set_analysis_results_updated_at on public.analysis_results;
create trigger set_analysis_results_updated_at
  before update on public.analysis_results
  for each row
  execute function public.set_updated_at();

-- =============================================================================
-- 8. public.agent_runs
-- =============================================================================
create table if not exists public.agent_runs (
  id uuid primary key default gen_random_uuid(),
  job_id uuid not null references public.analysis_jobs(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  agent_name text not null
    constraint agent_runs_agent_name_nonempty_check
    check (length(trim(agent_name)) > 0),
  model_provider text not null,
  model_id text not null,
  status text not null
    constraint agent_runs_status_nonempty_check
    check (length(trim(status)) > 0),
  input_hash text,
  output_json jsonb,
  latency_ms integer
    constraint agent_runs_latency_nonnegative_check
    check (latency_ms is null or latency_ms >= 0),
  token_usage jsonb not null default '{}'::jsonb,
  estimated_cost numeric(12,6)
    constraint agent_runs_cost_nonnegative_check
    check (estimated_cost is null or estimated_cost >= 0),
  created_at timestamptz not null default now()
);

comment on table public.agent_runs is
  'Ajan bazlı çalıştırma telemetrisi (sağlayıcı, model, gecikme, token ve maliyet tahmini).';

create index if not exists agent_runs_user_created_idx
  on public.agent_runs (user_id, created_at desc);

create index if not exists agent_runs_job_id_idx
  on public.agent_runs (job_id, created_at);

alter table public.agent_runs enable row level security;

revoke all on table public.agent_runs from public, anon, authenticated;
grant select, insert on table public.agent_runs to authenticated;
grant select, insert, update, delete on table public.agent_runs to service_role;

drop policy if exists "agent_runs_select_own" on public.agent_runs;
create policy "agent_runs_select_own"
  on public.agent_runs
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "agent_runs_insert_own" on public.agent_runs;
create policy "agent_runs_insert_own"
  on public.agent_runs
  for insert
  to authenticated
  with check (
    (select auth.uid()) = user_id
    and exists (
      select 1 from public.analysis_jobs j
      where j.id = job_id and j.user_id = (select auth.uid())
    )
  );

-- =============================================================================
-- 9. public.recommendations
-- =============================================================================
create table if not exists public.recommendations (
  id uuid primary key default gen_random_uuid(),
  job_id uuid null references public.analysis_jobs(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null
    constraint recommendations_title_nonempty_check
    check (length(trim(title)) > 0),
  rationale text not null,
  action text not null,
  estimated_impact_minor bigint,
  difficulty text
    constraint recommendations_difficulty_check
    check (difficulty in ('easy', 'medium', 'hard')),
  priority integer not null default 3
    constraint recommendations_priority_check
    check (priority between 1 and 5),
  target_date date,
  user_status text not null default 'pending'
    constraint recommendations_user_status_check
    check (user_status in ('pending', 'accepted', 'rejected', 'deferred')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.recommendations is
  'Kullanıcıya sunulan ölçülebilir tasarruf/aksiyon önerileri ve kullanıcı karar durumu.';

create index if not exists recommendations_user_status_priority_idx
  on public.recommendations (user_id, user_status, priority);

create index if not exists recommendations_job_id_idx
  on public.recommendations (job_id)
  where job_id is not null;

alter table public.recommendations enable row level security;

revoke all on table public.recommendations from public, anon, authenticated;
grant select, insert, update, delete on table public.recommendations to authenticated;
grant select, insert, update, delete on table public.recommendations to service_role;

drop policy if exists "recommendations_select_own" on public.recommendations;
create policy "recommendations_select_own"
  on public.recommendations
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "recommendations_insert_own" on public.recommendations;
create policy "recommendations_insert_own"
  on public.recommendations
  for insert
  to authenticated
  with check (
    (select auth.uid()) = user_id
    and (
      job_id is null
      or exists (
        select 1 from public.analysis_jobs j
        where j.id = job_id and j.user_id = (select auth.uid())
      )
    )
  );

drop policy if exists "recommendations_update_own" on public.recommendations;
create policy "recommendations_update_own"
  on public.recommendations
  for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check (
    (select auth.uid()) = user_id
    and (
      job_id is null
      or exists (
        select 1 from public.analysis_jobs j
        where j.id = job_id and j.user_id = (select auth.uid())
      )
    )
  );

drop policy if exists "recommendations_delete_own" on public.recommendations;
create policy "recommendations_delete_own"
  on public.recommendations
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

drop trigger if exists set_recommendations_updated_at on public.recommendations;
create trigger set_recommendations_updated_at
  before update on public.recommendations
  for each row
  execute function public.set_updated_at();

-- =============================================================================
-- 10. public.imports
-- =============================================================================
create table if not exists public.imports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  filename text not null
    constraint imports_filename_nonempty_check
    check (length(trim(filename)) > 0),
  total_rows integer not null default 0
    constraint imports_total_rows_check
    check (total_rows >= 0),
  imported_rows integer not null default 0
    constraint imports_imported_rows_check
    check (imported_rows >= 0),
  duplicate_rows integer not null default 0
    constraint imports_duplicate_rows_check
    check (duplicate_rows >= 0),
  invalid_rows integer not null default 0
    constraint imports_invalid_rows_check
    check (invalid_rows >= 0),
  status text not null default 'previewed'
    constraint imports_status_check
    check (status in ('previewed', 'confirmed', 'cancelled', 'failed')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

comment on table public.imports is
  'CSV içe aktarma geçmişi, mükerrer/geçersiz satır özetleri ve onay durumu.';

create index if not exists imports_user_created_idx
  on public.imports (user_id, created_at desc);

alter table public.imports enable row level security;

revoke all on table public.imports from public, anon, authenticated;
grant select, insert, update, delete on table public.imports to authenticated;
grant select, insert, update, delete on table public.imports to service_role;

drop policy if exists "imports_select_own" on public.imports;
create policy "imports_select_own"
  on public.imports
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "imports_insert_own" on public.imports;
create policy "imports_insert_own"
  on public.imports
  for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

drop policy if exists "imports_update_own" on public.imports;
create policy "imports_update_own"
  on public.imports
  for update
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "imports_delete_own" on public.imports;
create policy "imports_delete_own"
  on public.imports
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

drop trigger if exists set_imports_updated_at on public.imports;
create trigger set_imports_updated_at
  before update on public.imports
  for each row
  execute function public.set_updated_at();

-- =============================================================================
-- 11. public.reports
-- =============================================================================
create table if not exists public.reports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid null references public.analysis_jobs(id) on delete set null,
  title text not null
    constraint reports_title_nonempty_check
    check (length(trim(title)) > 0),
  period_start date,
  period_end date,
  currency char(3) not null default 'TRY'
    constraint reports_currency_check
    check (currency in ('TRY', 'USD', 'EUR', 'GBP')),
  storage_path text,
  snapshot_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  constraint reports_period_order_check
    check (period_start is null or period_end is null or period_end >= period_start)
);

comment on table public.reports is
  'Üretilen raporların değiştirilemez anlık görüntüsü (snapshot) ve private Storage dosya yolu.';

create index if not exists reports_user_created_idx
  on public.reports (user_id, created_at desc);

create index if not exists reports_job_id_idx
  on public.reports (job_id)
  where job_id is not null;

alter table public.reports enable row level security;

revoke all on table public.reports from public, anon, authenticated;
grant select, insert, delete on table public.reports to authenticated;
grant select, insert, update, delete on table public.reports to service_role;

drop policy if exists "reports_select_own" on public.reports;
create policy "reports_select_own"
  on public.reports
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "reports_insert_own" on public.reports;
create policy "reports_insert_own"
  on public.reports
  for insert
  to authenticated
  with check (
    (select auth.uid()) = user_id
    and (
      job_id is null
      or exists (
        select 1 from public.analysis_jobs j
        where j.id = job_id and j.user_id = (select auth.uid())
      )
    )
  );

drop policy if exists "reports_delete_own" on public.reports;
create policy "reports_delete_own"
  on public.reports
  for delete
  to authenticated
  using ((select auth.uid()) = user_id);

-- =============================================================================
-- 12. public.user_consents
-- =============================================================================
create table if not exists public.user_consents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  consent_type text not null
    constraint user_consents_type_nonempty_check
    check (length(trim(consent_type)) > 0),
  version text not null
    constraint user_consents_version_nonempty_check
    check (length(trim(version)) > 0),
  accepted boolean not null,
  accepted_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);

comment on table public.user_consents is
  'KVKK ve AI veri işleme aydınlatma/onay tarihçesi (sadece ekleme yapılır; geri çekme yeni satırla kaydedilir).';

create index if not exists user_consents_user_type_idx
  on public.user_consents (user_id, consent_type, accepted_at desc);

alter table public.user_consents enable row level security;

revoke all on table public.user_consents from public, anon, authenticated;
grant select, insert on table public.user_consents to authenticated;
grant select, insert, update, delete on table public.user_consents to service_role;

drop policy if exists "user_consents_select_own" on public.user_consents;
create policy "user_consents_select_own"
  on public.user_consents
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "user_consents_insert_own" on public.user_consents;
create policy "user_consents_insert_own"
  on public.user_consents
  for insert
  to authenticated
  with check ((select auth.uid()) = user_id);

-- =============================================================================
-- 13. public.audit_events (sadece ekleme / append-only)
-- =============================================================================
create table if not exists public.audit_events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  event_type text not null
    constraint audit_events_type_nonempty_check
    check (length(trim(event_type)) > 0),
  resource_type text,
  resource_id text,
  metadata_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

comment on table public.audit_events is
  'Güvenlik ve kritik işlem denetim izi. authenticated rolü için kesinlikle append-only (UPDATE/DELETE yasak).';

create index if not exists audit_events_user_created_idx
  on public.audit_events (user_id, created_at desc);

alter table public.audit_events enable row level security;

revoke all on table public.audit_events from public, anon, authenticated;
grant select, insert on table public.audit_events to authenticated;
grant select, insert on table public.audit_events to service_role;

drop policy if exists "audit_events_select_own" on public.audit_events;
create policy "audit_events_select_own"
  on public.audit_events
  for select
  to authenticated
  using ((select auth.uid()) = user_id);

drop policy if exists "audit_events_insert_own" on public.audit_events;
create policy "audit_events_insert_own"
  on public.audit_events
  for insert
  to authenticated
  with check ((select auth.uid()) = user_id);
