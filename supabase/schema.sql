-- =============================================================================
-- QA Job Radar & CV Doctor — Supabase Free Cloud Sync Schema (PostgreSQL + RLS)
-- =============================================================================
-- Hướng dẫn bật đồng bộ Đám mây miễn phí (Điện thoại <-> PC):
--   1. Tạo project miễn phí tại https://supabase.com
--   2. Vào SQL Editor -> New query -> dán toàn bộ file này -> bấm Run
--   3. Vào Project Settings -> API -> copy Project URL và anon public key
--   4. Trên web Job Radar -> bấm "👤 Phân vùng" -> tab "☁️ Cloud Sync"
--      -> dán URL + Anon Key -> Đăng ký / Đăng nhập tài khoản -> Push / Pull!
--
-- Bảo mật: Row-Level Security (RLS) cô lập hoàn toàn dữ liệu theo auth.uid().
-- Mỗi tài khoản chỉ đọc/ghi được phân vùng, CV và trạng thái của riêng mình.
-- =============================================================================

-- 1. Workspaces (phân vùng dữ liệu theo người dùng / mục tiêu nghề nghiệp)
create table if not exists public.user_workspaces (
  user_id       uuid not null references auth.users(id) on delete cascade,
  id            text not null,
  display_name  text not null,
  role_headline text not null default '',
  keywords      jsonb not null default '[]'::jsonb,
  skills        jsonb not null default '[]'::jsonb,
  updated_at    timestamptz not null default now(),
  primary key (user_id, id)
);

-- 2. Saved CVs per workspace (Kho CV đã nhồi)
create table if not exists public.user_cvs (
  user_id            uuid not null references auth.users(id) on delete cascade,
  id                 text not null,
  workspace_id       text not null,
  label              text not null,
  filename           text not null default '',
  raw_text           text not null,
  extracted_skills   jsonb not null default '[]'::jsonb,
  extracted_keywords jsonb not null default '[]'::jsonb,
  bullets            jsonb not null default '[]'::jsonb,
  is_active          boolean not null default false,
  updated_at         timestamptz not null default now(),
  primary key (user_id, id)
);

-- 3. Per-workspace job states (status, applied_date, notes, company_notes, purged)
create table if not exists public.user_job_states (
  user_id       uuid not null references auth.users(id) on delete cascade,
  workspace_id  text not null,
  job_id        text not null,
  status        text not null default 'new',
  applied_date  text not null default '',
  notes         text not null default '',
  company_notes text not null default '',
  is_purged     boolean not null default false,
  updated_at    timestamptz not null default now(),
  primary key (user_id, workspace_id, job_id)
);

-- 4. Custom jobs discovered when rescanning for a workspace's uploaded CV
create table if not exists public.user_custom_jobs (
  user_id      uuid not null references auth.users(id) on delete cascade,
  workspace_id text not null,
  job_id       text not null,
  job_json     jsonb not null,
  updated_at   timestamptz not null default now(),
  primary key (user_id, workspace_id, job_id)
);

-- Helpful indexes for workspace-scoped sync queries
create index if not exists idx_user_cvs_ws
  on public.user_cvs (user_id, workspace_id);

create index if not exists idx_user_job_states_ws
  on public.user_job_states (user_id, workspace_id);

create index if not exists idx_user_custom_jobs_ws
  on public.user_custom_jobs (user_id, workspace_id);

-- Enable Row-Level Security (RLS) on all tables
alter table public.user_workspaces  enable row level security;
alter table public.user_cvs         enable row level security;
alter table public.user_job_states  enable row level security;
alter table public.user_custom_jobs enable row level security;

-- Drop-if-exists + recreate strict owner-only policies (idempotent re-run safe)
drop policy if exists "users_manage_own_workspaces" on public.user_workspaces;
create policy "users_manage_own_workspaces"
  on public.user_workspaces
  for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

drop policy if exists "users_manage_own_cvs" on public.user_cvs;
create policy "users_manage_own_cvs"
  on public.user_cvs
  for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

drop policy if exists "users_manage_own_job_states" on public.user_job_states;
create policy "users_manage_own_job_states"
  on public.user_job_states
  for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

drop policy if exists "users_manage_own_custom_jobs" on public.user_custom_jobs;
create policy "users_manage_own_custom_jobs"
  on public.user_custom_jobs
  for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);
