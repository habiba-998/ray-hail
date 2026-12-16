-- SATRA operational records (sites, alerts, tasks, inspections, trials). ADDITIVE: creates one new table, changes nothing else.
-- Run once in the Supabase SQL editor, only if the deployment has a [supabase] secret. NOT applied automatically.
create table if not exists satra_records (
  id          text not null,
  ws          text not null,                 -- workspace / organisation
  kind        text not null,                 -- site | alert | task | inspection | photo | trial | measure | event
  payload     jsonb not null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  primary key (ws, id)
);
create index if not exists idx_satra_records on satra_records(ws, kind, created_at desc);
alter table satra_records enable row level security;  -- no public policies: only the server-side service key can read/write
