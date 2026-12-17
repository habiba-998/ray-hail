-- SATRA tenant isolation inside the database. ADDITIVE; run AFTER 2026-12_platform_records.sql. NOT applied automatically.
-- Organisation data is then read and written with a short-lived token that names one workspace, under a role that can
-- see only that workspace and cannot delete. Needs [supabase] anon_key and jwt_secret in the app's secrets.
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'satra_app') then
    create role satra_app nologin nobypassrls;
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
