data "archive_file" "lambda_layer_zip" {
    type = "zip"
    source_dir = "${path.module}/lambda_layer"
    output_path = "${path.module}/build/lambda_layer.zip"
}

resource "aws_lambda_layer_version" "pyjwt" {
    layer_name          = "${var.project_name}-pyjwt-crypto"
    filename            = data.archive_file.lambda_layer_zip.output_path
    source_code_hash    = data.archive_file.lambda_layer_zip.output_base64sha256
    compatible_runtimes = ["python3.12"]
}


data "archive_file" "lambda_presigned_zip" {
    type        = "zip"
    source_dir  = "${path.module}/lambda_presigned"
    output_path = "${path.module}/build/lambda_presigned.zip"
}

resource "aws_lambda_function" "presigned" {
    function_name = "${var.project_name}-presigned"
    role          = aws_iam_role.lambda_presigned.arn
    runtime       = "python3.12"
    handler       = "handler.lambda_handler"

    filename         = data.archive_file.lambda_presigned_zip.output_path
    source_code_hash = data.archive_file.lambda_presigned_zip.output_base64sha256

    layers = [aws_lambda_layer_version.pyjwt.arn]

    timeout = 10

    environment {
        variables = {
        SUPABASE_PROJECT_URL = var.supabase_project_url
        BUCKET_NAME           = aws_s3_bucket.facturas.bucket
        SUPABASE_ANON_KEY     = var.supabase_anon_key
        }
    }
}

resource "aws_lambda_function_url" "presigned" {
    function_name      = aws_lambda_function.presigned.function_name
    authorization_type = "NONE"
}

resource "aws_lambda_permission" "presigned_url_public" {
    statement_id           = "AllowPublicInvokeFunctionUrl"
    action                 = "lambda:InvokeFunctionUrl"
    function_name          = aws_lambda_function.presigned.function_name
    principal              = "*"
    function_url_auth_type = "NONE"
}


resource "aws_lambda_permission" "presigned_invoke_function" {
    statement_id  = "AllowPublicInvokeFunction"
    action        = "lambda:InvokeFunction"
    function_name = aws_lambda_function.presigned.function_name
    principal     = "*"
}


data "archive_file" "lambda_procesador_zip" {
    type        = "zip"
    source_dir  = "${path.module}/lambda_procesador"
    output_path = "${path.module}/build/lambda_procesador.zip"
}

resource "aws_lambda_function" "procesador" {
    function_name = "${var.project_name}-procesador"
    role          = aws_iam_role.lambda_procesador.arn
    runtime       = "python3.12"
    handler       = "handler.lambda_handler"

    filename         = data.archive_file.lambda_procesador_zip.output_path
    source_code_hash = data.archive_file.lambda_procesador_zip.output_base64sha256

    timeout = 30

    environment {
        variables = {
        SUPABASE_PROJECT_URL      = var.supabase_project_url
        SUPABASE_SERVICE_ROLE_KEY = var.supabase_service_role_key
        }
    }
}

resource "aws_lambda_permission" "allow_s3_invoke" {
    statement_id  = "AllowS3Invoke"
    action        = "lambda:InvokeFunction"
    function_name = aws_lambda_function.procesador.function_name
    principal     = "s3.amazonaws.com"
    source_arn    = aws_s3_bucket.facturas.arn
}

resource "aws_s3_bucket_notification" "facturas_trigger" {
    bucket = aws_s3_bucket.facturas.id

    lambda_function {
        lambda_function_arn = aws_lambda_function.procesador.arn
        events              = ["s3:ObjectCreated:*"]
        filter_prefix       = "raw/"
    }

    depends_on = [aws_lambda_permission.allow_s3_invoke]
}



data "archive_file" "lambda_consultar_zip" {
    type        = "zip"
    source_dir  = "${path.module}/lambda_consultar"
    output_path = "${path.module}/build/lambda_consultar.zip"
}

resource "aws_lambda_function" "consultar" {
    function_name = "${var.project_name}-consultar"
    role          =  aws_iam_role.lambda_confirmar.arn   # mismo role, mismos permisos
    runtime       = "python3.12"
    handler       = "handler.lambda_handler"

    filename         = data.archive_file.lambda_consultar_zip.output_path
    source_code_hash = data.archive_file.lambda_consultar_zip.output_base64sha256

    layers  = [aws_lambda_layer_version.pyjwt.arn]
    timeout = 10

    environment {
        variables = {
        SUPABASE_PROJECT_URL      = var.supabase_project_url
        SUPABASE_ANON_KEY         = var.supabase_anon_key
        SUPABASE_SERVICE_ROLE_KEY = var.supabase_service_role_key
        BUCKET_NAME               = aws_s3_bucket.facturas.bucket
        }
    }
}

resource "aws_lambda_function_url" "consultar" {
    function_name      = aws_lambda_function.consultar.function_name
    authorization_type = "NONE"
}

resource "aws_lambda_permission" "consultar_url_public" {
    statement_id            = "AllowPublicInvokeFunctionUrl"
    action                  = "lambda:InvokeFunctionUrl"
    function_name           = aws_lambda_function.consultar.function_name
    principal               = "*"
    function_url_auth_type  = "NONE"
}

resource "aws_lambda_permission" "consultar_invoke_function" {
    statement_id  = "AllowPublicInvokeFunction"
    action        = "lambda:InvokeFunction"
    function_name = aws_lambda_function.consultar.function_name
    principal     = "*"
}


data "archive_file" "lambda_confirmar_zip" {
    type        = "zip"
    source_dir  = "${path.module}/lambda_confirmar"
    output_path = "${path.module}/build/lambda_confirmar.zip"
}

resource "aws_lambda_function" "confirmar" {
    function_name = "${var.project_name}-confirmar"
    role          = aws_iam_role.lambda_confirmar.arn
    runtime       = "python3.12"
    handler       = "handler.lambda_handler"

    filename         = data.archive_file.lambda_confirmar_zip.output_path
    source_code_hash = data.archive_file.lambda_confirmar_zip.output_base64sha256

    layers  = [aws_lambda_layer_version.pyjwt.arn]
    timeout = 10

    environment {
        variables = {
        SUPABASE_PROJECT_URL      = var.supabase_project_url
        SUPABASE_ANON_KEY         = var.supabase_anon_key
        SUPABASE_SERVICE_ROLE_KEY = var.supabase_service_role_key
        }
    }
}

resource "aws_lambda_function_url" "confirmar" {
    function_name      = aws_lambda_function.confirmar.function_name
    authorization_type = "NONE"
}

resource "aws_lambda_permission" "confirmar_url_public" {
    statement_id            = "AllowPublicInvokeFunctionUrl"
    action                  = "lambda:InvokeFunctionUrl"
    function_name           = aws_lambda_function.confirmar.function_name
    principal               = "*"
    function_url_auth_type  = "NONE"
}

resource "aws_lambda_permission" "confirmar_invoke_function" {
    statement_id  = "AllowPublicInvokeFunction"
    action        = "lambda:InvokeFunction"
    function_name = aws_lambda_function.confirmar.function_name
    principal     = "*"
}