data "aws_caller_identity" "current" {}


resource "aws_s3_bucket" "facturas" {
    bucket = "${var.project_name}-${data.aws_caller_identity.current.account_id}"
}

