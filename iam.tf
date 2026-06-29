resource "aws_iam_role" "lambda_presigned" {
    name = "${var.project_name}-lambda-presigned"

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


resource "aws_iam_role_policy_attachment" "lambda_presigned_logs" {
    role = aws_iam_role.lambda_presigned.name
    policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}


resource "aws_iam_role_policy" "lambda_presigned_s3" {
    name = "s3-put-object"
    role = aws_iam_role.lambda_presigned.id

    policy = jsonencode({
        Version = "2012-10-17"
        Statement = [
            {
                Effect   = "Allow"
                Action   = "s3:PutObject"
                Resource = "${aws_s3_bucket.facturas.arn}/raw/*"
            }
        ]
    })
}

resource "aws_iam_role" "lambda_confirmar" {
    name = "${var.project_name}-lambda-confirmar"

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

resource "aws_iam_role_policy_attachment" "lambda_confirmar_logs" {
    role       = aws_iam_role.lambda_confirmar.name
    policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}