-- AI Finance Agent — Idempotent Veritabanı Seed Dosyası (Eğitim / Ücretsiz Katman — ADR-011)
--
-- Kullanım ve Gizlilik Notları:
-- 1. Bu dosya hiçbir gerçek kullanıcı, e-posta, PII veya sahte auth.users kaydı içermez.
-- 2. Eğitim sürümünde (Supabase Free Tier + Google AI Studio Free Tier) yalnızca sentetik/anonim
--    finans verileri kullanılmalıdır.
-- 3. Standart Türkçe sistem kategorileri migration içinde zaten oluşturulur; bu dosya tekrarlı
--    çalıştırmalara karşı tamamen güvenlidir (idempotent) ve kategori bütünlüğünü doğrular.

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

-- Doğrulama: 15 standart gider/borç/tasarruf/diğer kategorisi + 1 gelir-maas kategorisi mevcut olmalıdır.
do $$
declare
  v_missing text[];
  v_expected text[] := array[
    'konut-kira',
    'faturalar',
    'market-gida',
    'restoran-disarida-yemek',
    'ulasim',
    'saglik',
    'egitim',
    'cocuk-aile',
    'giyim-kisisel-bakim',
    'eglence',
    'abonelikler',
    'borc-kredi-odemesi',
    'tasarruf',
    'vergi-resmi-odeme',
    'diger',
    'gelir-maas'
  ];
begin
  select array_agg(expected.slug order by expected.slug)
    into v_missing
  from unnest(v_expected) as expected(slug)
  where not exists (
    select 1
    from public.categories c
    where c.slug = expected.slug
      and c.user_id is null
      and c.is_system = true
  );

  if v_missing is not null then
    raise exception 'Eksik sistem kategorileri tespit edildi: %', array_to_string(v_missing, ', ');
  end if;
end;
$$;
