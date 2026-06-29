variable "project_name" {
    description = "Nombre usado para nombrar los recursos"
    type = string
    default = "facturas"
}

variable "supabase_project_url" {
    description = "URL del proyecto de Supabase (https://xxxx.supabase.co)"
    type        = string
}

variable "supabase_anon_key" {
    description = "Anon/publishable key del proyecto de Supabase"
    type        = string
    sensitive   = true
}


variable "supabase_service_role_key" {
    description = "Service role key de Supabase (acceso completo, ignora RLS)"
    type        = string
    sensitive   = true
}