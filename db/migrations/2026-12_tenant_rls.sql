-- SATRA tenant isolation inside the database. ADDITIVE; run AFTER 2026-12_platform_records.sql. NOT applied automatically.
-- Organisation data is then read and written with a short-lived token that names one workspace, under a role that can
-- see only that workspace and cannot delete. Needs [supabase] anon_key and jwt_secret in the app's secrets.
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'satra_app') then
    create role satra_app nologin nosuperuser nocreatedb nocreaterole noinherit nobypassrls;
  end if;
  -- stop here if a role of this name already exists with more power than it should have
  if exists (select 1 from pg_roles where rolname = 'satra_app'
             and (rolbypassrls or rolsuper or rolcanlogin or rolcreaterole or rolcreatedb))
     or exists (select 1 from pg_auth_members m join pg_roles r on r.oid = m.member where r.rolname = 'satra_app') then
    raise exception 'role satra_app exists with extra privileges; refusing to continue';
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticator') then   -- Supabase: let the API switch to the role
    grant satra_app to authenticator;
  end if;
end $$;

create or replace function satra_ws() returns text language sql stable as
$$ select nullif(current_setting('request.jwt.claims', true), '')::json ->> 'ws' $$;

grant usage on schema public to satra_app;
revoke all on satra_records from satra_app;
grant select, insert, update on satra_records to satra_app;
alter table satra_records enable row level security;
drop policy if exists satra_tenant on satra_records;
create policy satra_tenant on satra_records for all to satra_app
  using (ws = satra_ws() and ws like 'org-%')
  with check (ws = satra_ws() and ws like 'org-%');

-- The publishable (anon) key is not a secret, so no SATRA table may answer to it. Tables from db/schema.sql and the
-- earlier version get row-level security with no policy (server key only), including the reference tables that had none.
do $$
declare t text; r text;
begin
  foreach t in array array['satra_records', 'farmer_images', 'field_validations',
      'data_sources', 'crops', 'crop_growth_stages', 'diseases', 'pests', 'disease_images', 'users', 'farms', 'zones', 'satellite_observations', 'weather_observations', 'iot_devices', 'iot_observations', 'analysis_results', 'field_observations'] loop
    if to_regclass('public.' || t) is not null then
      execute format('alter table public.%I enable row level security', t);
      foreach r in array array['anon', 'authenticated'] loop
        if exists (select 1 from pg_roles where rolname = r) then
          execute format('revoke all on public.%I from %I', t, r);
        end if;
      end loop;
    end if;
  end loop;
end $$;
