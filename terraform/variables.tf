variable "aws_region" {
  description = "AWS region for every resource."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Name prefix for the resources and for the Kubernetes namespace label."
  type        = string
  default     = "devops-pipeline-demo"
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "public_subnet_cidrs" {
  description = "One public subnet per entry. The k3s node lands in the first one."
  type        = list(string)
  default     = ["10.20.1.0/24", "10.20.2.0/24"]
}

variable "instance_type" {
  description = "k3s node size. t3.micro (1 GB) runs this with a swap file; t3.small (2 GB) is the comfortable choice and costs about 7.60 USD/month more."
  type        = string
  default     = "t3.micro"
}

variable "allowed_api_cidrs" {
  description = "Who may reach the Kubernetes API on port 6443. GitHub-hosted runners have no fixed address, so the default is open. Narrow it to your own IP if you deploy from your laptop, or to GitHub's published runner ranges."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "allowed_app_cidrs" {
  description = "Who may reach the demo app on its NodePort (30080)."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "allowed_ssh_cidrs" {
  description = "Who may SSH in. Empty means no SSH rule at all, which is the default: use SSM Session Manager instead."
  type        = list(string)
  default     = []
}

variable "ssh_public_key" {
  description = "Optional public key to register as an EC2 key pair. Leave empty to rely on SSM Session Manager only."
  type        = string
  default     = ""
}

variable "kubeconfig_ssm_parameter" {
  description = "SSM parameter the node writes its kubeconfig to, so you and the deploy job can fetch it."
  type        = string
  default     = "/devops-pipeline-demo/kubeconfig"
}

variable "app_node_port" {
  description = "NodePort the API is published on."
  type        = number
  default     = 30080
}

variable "github_repository" {
  description = "owner/repo of the GitHub repository allowed to deploy, e.g. marioawney/devops-pipeline-demo. Empty disables the OIDC deploy role."
  type        = string
  default     = ""
}

variable "github_branch" {
  description = "Branch allowed to assume the deploy role."
  type        = string
  default     = "main"
}

variable "github_oidc_provider_arn" {
  description = "Set this if the account already has the GitHub OIDC provider; otherwise leave empty and this config creates it."
  type        = string
  default     = ""
}

variable "root_volume_size_gb" {
  description = "Root EBS volume size in GB. 20 GB gp3 is about 1.60 USD/month."
  type        = number
  default     = 20
}
