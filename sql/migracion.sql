-- Seguro de correr aunque la tabla ya exista o ya tenga algunas de estas columnas
 
create table if not exists facturas (
  id             bigint generated always as identity primary key,
  user_id        uuid references auth.users(id) on delete cascade,
  ruta_imagen    text,
  vendor_name    text,
  razon_social   text,
  ruc            text,
  ruc_cliente    text,
  timbrado       text,
  factura_nro    text,
  cdc            text,
  total          text,
  monto_impuesto text,
  fecha          text,
  items          jsonb,
  raw            jsonb,
  created_at     timestamptz default now()
);
 
-- Por si la tabla ya existía con un subconjunto de estas columnas
alter table facturas add column if not exists user_id        uuid references auth.users(id) on delete cascade;
alter table facturas add column if not exists razon_social   text;
alter table facturas add column if not exists ruc_cliente    text;
alter table facturas add column if not exists monto_impuesto text;
alter table facturas add column if not exists raw            jsonb;
 
alter table facturas enable row level security;
 
drop policy if exists "select_own_facturas" on facturas;
create policy "select_own_facturas"
  on facturas for select
  using (auth.uid() = user_id);
 
drop policy if exists "insert_own_facturas" on facturas;
create policy "insert_own_facturas"
  on facturas for insert
  with check (auth.uid() = user_id);