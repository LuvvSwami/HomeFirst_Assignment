-- ─────────────────────────────────────────────────────────────────────────────
-- HomeFirst Vernacular Loan Counselor — Supabase Schema
-- Run this entire file in your Supabase project → SQL Editor → New Query
-- ─────────────────────────────────────────────────────────────────────────────


-- ─── 1. leads ────────────────────────────────────────────────────────────────
-- One row per conversation session. Upserted after every turn.

create table if not exists leads (
    id                   bigserial primary key,
    session_id           uuid not null unique,

    -- Personal info
    customer_name        text,
    phone_number         text,
    city                 text,
    age                  integer,
    language             text,                      -- ENGLISH | HINDI | MARATHI | TAMIL

    -- Financial info
    employment_status    text,                      -- salaried | self_employed | business
    monthly_income       numeric(12, 2),
    property_value       numeric(14, 2),
    loan_amount_requested numeric(14, 2),
    existing_emi         numeric(12, 2) default 0,
    tenure_years         integer default 15,

    -- Flags
    documents_confirmed  boolean default false,
    user_intent_high     boolean default false,
    handoff_triggered    boolean default false,
    turn_count           integer default 0,

    -- Timestamps
    created_at           timestamptz default now(),
    updated_at           timestamptz default now()
);

-- Index for quick lookup by phone number (for RM follow-up queries)
create index if not exists idx_leads_phone    on leads (phone_number);
create index if not exists idx_leads_handoff  on leads (handoff_triggered);
create index if not exists idx_leads_created  on leads (created_at desc);


-- ─── 2. conversation_turns ───────────────────────────────────────────────────
-- Every message in every session — full transcript.

create table if not exists conversation_turns (
    id           bigserial primary key,
    session_id   uuid not null references leads (session_id) on delete cascade,
    turn_number  integer not null,
    role         text not null check (role in ('user', 'bot')),
    text         text not null,
    latency_ms   numeric(10, 2),                    -- bot response time (null for user turns)
    created_at   timestamptz default now()
);

create index if not exists idx_turns_session on conversation_turns (session_id, turn_number);


-- ─── 3. eligibility_results ──────────────────────────────────────────────────
-- Latest eligibility tool result per session.

create table if not exists eligibility_results (
    id                bigserial primary key,
    session_id        uuid not null unique references leads (session_id) on delete cascade,

    eligible          boolean not null,
    approved_amount   numeric(14, 2),
    rejection_code    text,                         -- LOW_INCOME | FOIR_EXCEEDED | AMOUNT_TOO_LOW
    rejection_reason  text,
    interest_rate     numeric(5, 2),
    foir_percentage   numeric(5, 2),
    emi_amount        numeric(12, 2),
    tenure_months     integer,
    full_result_json  jsonb,                        -- complete tool output for audit

    created_at        timestamptz default now()
);

create index if not exists idx_elig_eligible on eligibility_results (eligible);


-- ─── 4. Useful Views ─────────────────────────────────────────────────────────

-- Hot leads: sessions with handoff triggered, ordered by recency
create or replace view hot_leads as
select
    l.session_id,
    l.customer_name,
    l.phone_number,
    l.city,
    l.language,
    l.monthly_income,
    l.loan_amount_requested,
    e.approved_amount,
    e.emi_amount,
    l.handoff_triggered,
    l.turn_count,
    l.created_at,
    l.updated_at
from leads l
left join eligibility_results e using (session_id)
where l.handoff_triggered = true
order by l.updated_at desc;


-- All leads with eligibility summary
create or replace view leads_summary as
select
    l.session_id,
    l.customer_name,
    l.phone_number,
    l.city,
    l.language,
    l.employment_status,
    l.monthly_income,
    l.property_value,
    l.loan_amount_requested,
    e.eligible,
    e.approved_amount,
    e.rejection_code,
    e.emi_amount,
    l.handoff_triggered,
    l.documents_confirmed,
    l.turn_count,
    l.created_at
from leads l
left join eligibility_results e using (session_id)
order by l.created_at desc;


-- ─── 5. Row Level Security (optional but recommended) ────────────────────────
-- Enable RLS so only your service key can write.
-- Uncomment if you want to lock down the tables.

-- alter table leads enable row level security;
-- alter table conversation_turns enable row level security;
-- alter table eligibility_results enable row level security;
