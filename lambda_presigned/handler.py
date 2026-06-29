import json
import os
import uuid


import boto3
import jwt
from jwt import PyJWKClient


SUPABASE_PROJECT_URL = os.environ["SUPABASE_PROJECT_URL"]
SUPABASE_ANON_KEY = os.environ["SUPABASE_ANON_KEY"]
BUCKET_NAME = os.environ["BUCKET_NAME"]

AWS_REGION = os.environ.get("AWS_REGION", "us-east-2")

JWSK_URL = f"{SUPABASE_PROJECT_URL}/auth/v1/.well-known/jwks.json"
_jwks_client = PyJWKClient(JWSK_URL, cache_keys=True, headers={"apikey": SUPABASE_ANON_KEY})

s3 = boto3.client(
    "s3",
    region_name=AWS_REGION,
    endpoint_url=f"https://s3.{AWS_REGION}.amazonaws.com",
)


def _user_id_desde_token(token):
    signing_key = _jwks_client.get_signing_key_from_jwt(token)
    payload = jwt.decode(
        token,
        signing_key.key,
        algorithms=["ES256"],
        audience="authenticated",
    )
    return payload["sub"]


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
    extension = body.get("extension", "jpg")
    key = f"raw/{user_id}/{uuid.uuid4()}.{extension}"

    url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": BUCKET_NAME, "Key": key},
        ExpiresIn=300,
    )

    return _respuesta(200, {"upload_url": url, "key": key})


def _respuesta(status_code, body_dict):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body_dict),
    }


