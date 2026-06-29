output "presigned_url_endpoint" {
    value = aws_lambda_function_url.presigned.function_url
}

output "consultar_url_endpoint" {
    value = aws_lambda_function_url.consultar.function_url
}

output "confirmar_url_endpoint" {
    value = aws_lambda_function_url.confirmar.function_url
}