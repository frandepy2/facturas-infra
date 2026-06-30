import json
import os
import unicodedata
import urllib.error
import urllib.request

import boto3

SUPABASE_PROJECT_URL = os.environ["SUPABASE_PROJECT_URL"]
SUPABASE_SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]

textract = boto3.client("textract")


def _normalizar(texto):
    texto = texto.lower().strip()
    if texto.endswith(":"):
        texto = texto[:-1].strip()
    texto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in texto if not unicodedata.combining(c))


def _top(deteccion):
    try:
        return deteccion["Geometry"]["BoundingBox"]["Top"]
    except (KeyError, TypeError):
        return None


def _extraer_campos(doc):
    """Aplana SummaryFields a una lista simple: tipo, label normalizado,
    valor, y la posicion vertical (Top) del valor en la imagen."""
    entradas = []

    for field in doc["SummaryFields"]:
        tipo = field.get("Type", {}).get("Text", "OTHER")
        valor_det = field.get("ValueDetection", {})
        valor = valor_det.get("Text", "")

        label_det = field.get("LabelDetection", {})
        label_texto = label_det.get("Text", "")
        label_norm = _normalizar(label_texto) if label_texto else None

        entradas.append({
            "tipo": tipo,
            "label": label_norm,
            "valor": valor,
            "top": _top(valor_det),
        })

    return entradas


def _por_tipo(entradas, tipo):
    for e in entradas:
        if e["tipo"] == tipo:
            return e
    return None


def _por_label_contiene(entradas, substring):
    return [e for e in entradas if e["label"] and substring in e["label"]]


def _armar_registro(user_id, bucket, key, response):
    doc = response["ExpenseDocuments"][0]
    entradas = _extraer_campos(doc)

    # Nombre del cliente: el label explicito "Nombre o Razón Social" es mas
    # confiable que el Type de Textract en boletas tipo talonario, donde vimos
    # que NAME/RECEIVER_NAME a veces termina apuntando al vendedor.
    nombre_label = (
        _por_label_contiene(entradas, "razon social")
        or _por_label_contiene(entradas, "nombre")
    )
    nombre_tipo = _por_tipo(entradas, "RECEIVER_NAME") or _por_tipo(entradas, "NAME")

    nombre = nombre_label[0] if nombre_label else nombre_tipo
    nombre_top = nombre["top"] if nombre else None

    # RUC: puede haber 2 (vendedor y cliente) con el mismo label "ruc",
    # sin ningun otro texto que los distinga. Usamos la posicion vertical:
    # el RUC mas cercano (en altura) al nombre del cliente es el suyo.
    rucs = _por_label_contiene(entradas, "ruc")
    ruc_cliente = ruc_vendedor = None

    if len(rucs) >= 2 and nombre_top is not None:
        con_posicion = [r for r in rucs if r["top"] is not None]
        con_posicion.sort(key=lambda r: abs(r["top"] - nombre_top))
        if con_posicion:
            ruc_cliente = con_posicion[0]["valor"]
        if len(con_posicion) > 1:
            ruc_vendedor = con_posicion[1]["valor"]
    elif len(rucs) == 1:
        ruc_cliente = rucs[0]["valor"]

    sucursal = _por_label_contiene(entradas, "sucursal")
    vendor_name = sucursal[0]["valor"] if sucursal else None

    timbrado_campos = _por_label_contiene(entradas, "timbrado")
    timbrado = timbrado_campos[0]["valor"] if timbrado_campos else None

    # Fecha: preferimos el LABEL explicito ("Fecha y hora...") sobre el Type
    # de Textract, porque vimos que Textract puede confundir cual fecha es
    # la de emision cuando el ticket tiene varias (vigencia, emision, etc.)
    fecha_campos = _por_label_contiene(entradas, "fecha")
    tipo_fecha = _por_tipo(entradas, "INVOICE_RECEIPT_DATE")
    fecha = (
        fecha_campos[0]["valor"] if fecha_campos
        else (tipo_fecha["valor"] if tipo_fecha else None)
    )

    # Factura: al reves que la fecha, el Type suele ser confiable aca,
    # así que lo preferimos y solo caemos al label si Textract no lo detecto.
    tipo_factura = _por_tipo(entradas, "INVOICE_RECEIPT_ID")
    factura_campos = _por_label_contiene(entradas, "factura")
    factura_nro = (
        tipo_factura["valor"] if tipo_factura
        else (factura_campos[0]["valor"] if factura_campos else None)
    )

    total = _por_tipo(entradas, "TOTAL")
    impuesto = _por_tipo(entradas, "TAX")

    raw_legible = {
        (e["tipo"] if e["tipo"] != "OTHER" else (e["label"] or "other")): e["valor"]
        for e in entradas
    }

    return {
        "user_id": user_id,
        "ruta_imagen": f"s3://{bucket}/{key}",
        "vendor_name": vendor_name,
        "razon_social": nombre["valor"] if nombre else None,
        "ruc": ruc_vendedor,
        "ruc_cliente": ruc_cliente,
        "timbrado": timbrado,
        "factura_nro": factura_nro,
        "total": total["valor"] if total else None,
        "monto_impuesto": impuesto["valor"] if impuesto else None,
        "fecha": fecha,
        "raw": raw_legible,
    }


def _guardar_en_supabase(registro):
    url = f"{SUPABASE_PROJECT_URL}/rest/v1/facturas"
    body = json.dumps(registro).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
    )

    try:
        with urllib.request.urlopen(req) as resp:
            print(f"Supabase respondió: {resp.status}")
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8")
        print(f"Error de Supabase ({e.code}): {cuerpo}")
        raise


def lambda_handler(event, context):
    record = event["Records"][0]
    bucket = record["s3"]["bucket"]["name"]
    key = record["s3"]["object"]["key"]

    user_id = key.split("/")[1]

    print(f"Procesando: bucket={bucket} key={key} user_id={user_id}")

    response = textract.analyze_expense(
        Document={"S3Object": {"Bucket": bucket, "Name": key}}
    )

    registro = _armar_registro(user_id, bucket, key, response)
    print(f"Registro a insertar: {json.dumps(registro)}")

    _guardar_en_supabase(registro)

    return {"statusCode": 200}