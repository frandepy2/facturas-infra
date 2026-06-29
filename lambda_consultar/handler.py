import json
import os
import urllib.error
import urllib.parse
import urllib.request

import jwt
from jwt import PyJWKClient

SUPABASE_PROJECT_URL = os.environ["SUPABASE_PROJECT_URL"]
SUPABASE_ANON_KEY = os.environ["SUPABASE_ANON_KEY"]
SUPABASE_SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
BUCKET_NAME = os.environ["BUCKET_NAME"]

JWKS_URL = f"{SUPABASE_PROJECT_URL}/auth/v1/.well-known/jwks.json"
_jwks_client = PyJWKClient(JWKS_URL, cache_keys=True, headers={"apikey": SUPABASE_ANON_KEY})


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


def _buscar_en_supabase(ruta_imagen, user_id):
    # Mismo patron que confirmar: service_role + filtro manual de user_id,
    # en vez de RLS con el JWT del usuario. Mas adelante se puede simplificar
    # usando el JWT del usuario directo (ya que la policy de SELECT lo permite),
    # pero por consistencia con el resto del proyecto lo dejamos asi por ahora.
    filtro = urllib.parse.quote(ruta_imagen, safe="")
    url = (
        f"{SUPABASE_PROJECT_URL}/rest/v1/facturas"
        f"?ruta_imagen=eq.{filtro}&user_id=eq.{user_id}&select=*"
    )
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"apikey": SUPABASE_SERVICE_ROLE_KEY},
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
    key = body.get("key")
    if not key:
        return _respuesta(400, {"error": "Falta el key de la imagen"})

    ruta_imagen = f"s3://{BUCKET_NAME}/{key}"

    try:
        filas = _buscar_en_supabase(ruta_imagen, user_id)
    except urllib.error.HTTPError as e:
        print(f"Error de Supabase ({e.code}): {e.read().decode('utf-8')}")
        return _respuesta(502, {"error": "No se pudo consultar Supabase"})

    if not filas:
        return _respuesta(202, {"status": "procesando"})

    return _respuesta(200, {"status": "listo", "factura": filas[0]})