import json
import os
import re
import unicodedata
import urllib.error
import urllib.request

import boto3

SUPABASE_PROJECT_URL = os.environ["SUPABASE_PROJECT_URL"]
SUPABASE_SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]

textract = boto3.client("textract")

RE_FACTURA_NRO = re.compile(r"\b\d{3}-\d{3}-\d{7}\b")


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


def _buscar_factura_nro_por_texto(bucket, key):
    """Fallback cuando Textract no etiquetó el número de factura como
    SummaryField (pasa en talonarios donde el numero esta pegado al
    titulo 'FACTURA' sin formato label:valor). Usamos detect_document_text
    y buscamos el patron 3-3-7 digitos en todo el texto detectado."""
    try:
        resp = textract.detect_document_text(
            Document={"S3Object": {"Bucket": bucket, "Name": key}}
        )
    except Exception as exc:
        print(f"No se pudo correr detect_document_text: {exc}")
        return None

    for block in resp.get("Blocks", []):
        if block.get("BlockType") != "LINE":
            continue
        texto = block.get("Text", "")
        match = RE_FACTURA_NRO.search(texto)
        if match:
            return match.group(0)

    return None


def _armar_registro(user_id, bucket, key, response):
    doc = response["ExpenseDocuments"][0]
    entradas = _extraer_campos(doc)

    nombre_label = (
        _por_label_contiene(entradas, "razon social")
        or _por_label_contiene(entradas, "nombre")
    )
    nombre_tipo = _por_tipo(entradas, "RECEIVER_NAME") or _por_tipo(entradas, "NAME")

    nombre = nombre_label[0] if nombre_label else nombre_tipo
    nombre_top = nombre["top"] if nombre else None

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
    vendor_tipo = _por_tipo(entradas, "VENDOR_NAME")
    vendor_name = (
        sucursal[0]["valor"] if sucursal
        else (vendor_tipo["valor"] if vendor_tipo else None)
    )

    timbrado_campos = _por_label_contiene(entradas, "timbrado")
    timbrado = timbrado_campos[0]["valor"] if timbrado_campos else None

    fecha_emision = _por_label_contiene(entradas, "emision")
    fecha_campos = _por_label_contiene(entradas, "fecha")
    tipo_fecha = _por_tipo(entradas, "INVOICE_RECEIPT_DATE")
    fecha = (
        fecha_emision[0]["valor"] if fecha_emision
        else (fecha_campos[0]["valor"] if fecha_campos
              else (tipo_fecha["valor"] if tipo_fecha else None))
    )

    tipo_factura = _por_tipo(entradas, "INVOICE_RECEIPT_ID")
    factura_campos = _por_label_contiene(entradas, "factura")
    factura_nro = (
        tipo_factura["valor"] if tipo_factura
        else (factura_campos[0]["valor"] if factura_campos else None)
    )
    if not factura_nro:
        factura_nro = _buscar_factura_nro_por_texto(bucket, key)

    total_campo = _por_tipo(entradas, "TOTAL")
    subtotal_campo = _por_tipo(entradas, "SUBTOTAL")
    total_valor = total_campo["valor"] if total_campo else None
    if not total_valor and subtotal_campo:
        total_valor = subtotal_campo["valor"]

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
        "total": total_valor,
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