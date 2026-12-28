create table if not exists public.pokemon_build_presets (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    pokemon_name text not null,
    name text not null check (length(trim(name)) between 1 and 50),
    build jsonb not null check (jsonb_typeof(build) = 'object'),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint pokemon_build_presets_owner_pokemon_name_key
        unique (user_id, pokemon_name, name)
);

alter table public.pokemon_build_presets enable row level security;

drop policy if exists pokemon_build_presets_select_own on public.pokemon_build_presets;
create policy pokemon_build_presets_select_own
    on public.pokemon_build_presets for select to authenticated
    using (auth.uid() = user_id);

drop policy if exists pokemon_build_presets_insert_own on public.pokemon_build_presets;
create policy pokemon_build_presets_insert_own
    on public.pokemon_build_presets for insert to authenticated
    with check (auth.uid() = user_id);

drop policy if exists pokemon_build_presets_update_own on public.pokemon_build_presets;
create policy pokemon_build_presets_update_own
    on public.pokemon_build_presets for update to authenticated
    using (auth.uid() = user_id)
    with check (auth.uid() = user_id);

drop policy if exists pokemon_build_presets_delete_own on public.pokemon_build_presets;
create policy pokemon_build_presets_delete_own
    on public.pokemon_build_presets for delete to authenticated
    using (auth.uid() = user_id);

grant select, insert, update, delete on public.pokemon_build_presets to authenticated;
