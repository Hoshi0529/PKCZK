alter table public.conversations
    add column if not exists pokemon_context jsonb;
