variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Prefix used when naming AWS resources"
  type        = string
  default     = "garagelog"
}

variable "mongodb_secret_name" {
  description = "Name of the AWS Secrets Manager secret holding the MongoDB Atlas connection string"
  type        = string
  default     = "garagelog/mongodb-uri"
}
