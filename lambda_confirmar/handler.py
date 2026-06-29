import json
import os
import urllib.error
import urllib.request

import jwt
from jwt import PyJWKClient

SUPABASE_PROJECT_URL = os.environ["SUPABASE_PROJECT_URL"]
SUPABASE_ANON_KEY = os.environ["SUPABASE_ANON_KEY"]
SUPABASE_SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]

JWKS_URL = f"{SUPABASE_PROJECT_URL}/auth/v1/.well-known/jwks.json"
_jwks_client = PyJWKClient(JWKS_URL, cache_keys=True, headers={"apikey": SUPABASE_ANON_KEY})

# Whitelist de que campos puede pisar el cliente al confirmar/corregir.
# Cualquier otra cosa que venga en el body (como el propio user_id) se ignora.
CAMPOS_EDITABLES = {
    "vendor_name", "razon_social", "ruc", "ruc_cliente",
    "timbrado", "factura_nro", "total", "monto_impuesto", "fecha",
}


def _user_id_desde_token(token):
    signing_key = _jwks_client.get_signing_key_from_jwt(token)
    payload = jwt.decode(token, signing_key.key, algorithms=["ES256"], audience="authenticated")
    return payload["sub"]


def _respuesta(status_code, body_dict):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body_dict),
    }


def _actualizar_en_supabase(factura_id, user_id, cambios):
    # Filtramos por id Y por user_id en la query: si alguien intentara
    # confirmar una factura ajena, esto no matchea ninguna fila.
    url = (
        f"{SUPABASE_PROJECT_URL}/rest/v1/facturas"
        f"?id=eq.{factura_id}&user_id=eq.{user_id}"
    )
    body = json.dumps(cambios).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        method="PATCH",
        headers={
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        },
    )

    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def lambda_handler(event, context):
    headers = event.get("headers") or {}
    auth_header = headers.get("authorization") or headers.get("Authorization")

    if not auth_header or not auth_header.startswith("Bearer "):
        return _respuesta(401, {"error": "Falta el header Authorization"})

    token = auth_header.split(" ", 1)[1]

    try:
        user_id = _user_id_desde_token(token)
    except Exception as e:
        print(f"Error validando JWT: {e}")
        return _respuesta(401, {"error": "Token inválido o expirado"})

    body = json.loads(event.get("body") or "{}")
    factura_id = body.get("id")
    if not factura_id:
        return _respuesta(400, {"error": "Falta el id de la factura"})

    cambios = {k: v for k, v in body.items() if k in CAMPOS_EDITABLES}
    cambios["confirmado"] = True

    try:
        resultado = _actualizar_en_supabase(factura_id, user_id, cambios)
    except urllib.error.HTTPError as e:
        print(f"Error de Supabase ({e.code}): {e.read().decode('utf-8')}")
        return _respuesta(502, {"error": "No se pudo actualizar en Supabase"})

    if not resultado:
        return _respuesta(404, {"error": "Factura no encontrada o no te pertenece"})

    return _respuesta(200, {"factura": resultado[0]})