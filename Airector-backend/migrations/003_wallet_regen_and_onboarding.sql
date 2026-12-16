-- Additive-only migration for Token Regeneration & Onboarding State (003_wallet_regen_and_onboarding.sql)
-- Preserves all existing tables, data, enums, foreign keys, and RLS policies.

-- 1. users: track interactive onboarding tutorial completion
ALTER TABLE public.users
  ADD COLUMN IF NOT EXISTS onboarding_completed boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS onboarding_completed_at timestamp without time zone NULL;

-- 2. token_wallets: persist configurable cooldown regeneration state
ALTER TABLE public.token_wallets
  ADD COLUMN IF NOT EXISTS max_capacity integer NOT NULL DEFAULT 100,
  ADD COLUMN IF NOT EXISTS last_regenerated_at timestamp without time zone NULL,
  ADD COLUMN IF NOT EXISTS regen_interval_seconds integer NOT NULL DEFAULT 3600,
  ADD COLUMN IF NOT EXISTS regen_amount integer NOT NULL DEFAULT 5,
  ADD COLUMN IF NOT EXISTS regen_enabled boolean NOT NULL DEFAULT true;

-- 3. membership_plans: ensure Plus and Pro rows exist (non-destructive)
INSERT INTO public.membership_plans (plan_name, price, monthly_token, max_projects, max_generation_duration, features, is_active)
VALUES
  ('Plus', 399.00, 1400, 10, 30, '{"tier": "plus", "token_regen": {"enabled": true, "max_capacity": 100, "interval_seconds": 3600, "amount": 5}}'::jsonb, true),
  ('Pro', 699.00, 3500, 50, 60, '{"tier": "pro", "token_regen": {"enabled": true, "max_capacity": 100, "interval_seconds": 3600, "amount": 5}}'::jsonb, true)
ON CONFLICT (plan_name) DO NOTHING;

-- Populate configurable token_regen defaults on Free plan if missing
UPDATE public.membership_plans
SET features = COALESCE(features, '{}'::jsonb) || '{"token_regen": {"enabled": true, "max_capacity": 100, "interval_seconds": 3600, "amount": 5}}'::jsonb
WHERE plan_name = 'Free'
  AND NOT (COALESCE(features, '{}'::jsonb) ? 'token_regen');
