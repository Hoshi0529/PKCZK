-- Nullable columns preserve existing rows and ownership/RLS policies.
BEGIN;
SET LOCAL lock_timeout = '3s';
ALTER TABLE public.messages ADD COLUMN IF NOT EXISTS analysis_data jsonb;
ALTER TABLE public.conversations
    ADD COLUMN IF NOT EXISTS context_summary jsonb,
    ADD COLUMN IF NOT EXISTS summary_position bigint;
COMMIT;
NOTIFY pgrst, 'reload schema';
