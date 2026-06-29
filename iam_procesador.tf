

resource "aws_iam_role" "lambda_procesador" {
    name = "${var.project_name}-lambda-procesador"

    assume_role_policy = jsonencode({
        Version = "2012-10-17"
        Statement = [
            {
                Action = "sts:AssumeRole"
                Effect = "Allow"
                Principal = {
                    Service = "lambda.amazonaws.com"
                }
            }
        ]
    })
}


resource "aws_iam_role_policy_attachment" "lambda_procesador_logs" {
    role       = aws_iam_role.lambda_procesador.name
    policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}



resource "aws_iam_role_policy" "lambda_procesador_permisos" {
    name = "read-object"
    role = aws_iam_role.lambda_procesador.id
    policy = jsonencode({
        Version = "2012-10-17"
        Statement = [
            {
                Effect = "Allow"
                Action = "s3:GetObject"
                Resource = "${aws_s3_bucket.facturas.arn}/raw/*"
            },
            {
                Effect = "Allow"
                Action = "textract:AnalyzeExpense"
                Resource = "*"
            }
        ]
    })

}