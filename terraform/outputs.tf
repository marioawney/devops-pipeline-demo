output "api_url" {
  description = "Public URL of the demo API once the app is deployed."
  value       = "http://${aws_eip.node.public_ip}:${var.app_node_port}"
}

output "ecr_repository_url" {
  description = "Push images here. Use as the ECR_REPOSITORY GitHub repository variable."
  value       = aws_ecr_repository.api.repository_url
}

output "instance_id" {
  description = "EC2 instance id, for SSM Session Manager."
  value       = aws_instance.node.id
}

output "public_ip" {
  description = "Elastic IP attached to the k3s node."
  value       = aws_eip.node.public_ip
}

output "kubeconfig_parameter" {
  description = "SSM parameter holding the kubeconfig. Fetch it with the command below."
  value       = var.kubeconfig_ssm_parameter
}

output "kubeconfig_fetch_command" {
  description = "Run this to write kubeconfig.yaml for the cluster."
  value       = "aws ssm get-parameter --region ${var.aws_region} --name ${var.kubeconfig_ssm_parameter} --with-decryption --query Parameter.Value --output text > kubeconfig.yaml"
}

output "kubeconfig_secret_command" {
  description = "Run this after the fetch to get the value for the KUBECONFIG_B64 GitHub secret."
  value       = "base64 -w0 kubeconfig.yaml   # macOS: base64 -i kubeconfig.yaml"
}

output "ssm_session_command" {
  description = "Shell on the node without an SSH key."
  value       = "aws ssm start-session --region ${var.aws_region} --target ${aws_instance.node.id}"
}

output "github_actions_role_arn" {
  description = "Value for the AWS_ROLE_ARN GitHub secret. Empty when github_repository was not set."
  value       = local.github_enabled ? one(aws_iam_role.github_deploy[*].arn) : ""
}
