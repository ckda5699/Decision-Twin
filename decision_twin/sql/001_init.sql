create extension if not exists pgcrypto;

create table if not exists decision_runs (
    id uuid primary key default gen_random_uuid(),
    status text not null,
    workflow_version text not null,
    model_name text not null,
    role_title text not null,
    scenario_title text,
    error_message text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists decision_inputs (
    run_id uuid primary key references decision_runs(id) on delete cascade,
    payload jsonb not null
);

create table if not exists decision_outputs (
    run_id uuid primary key references decision_runs(id) on delete cascade,
    payload jsonb not null
);

create table if not exists decision_trace_events (
    id bigserial primary key,
    run_id uuid not null references decision_runs(id) on delete cascade,
    stage text not null,
    event_type text not null,
    payload jsonb not null,
    created_at timestamptz not null default now()
);

create index if not exists idx_decision_trace_events_run_id
    on decision_trace_events (run_id, created_at);
