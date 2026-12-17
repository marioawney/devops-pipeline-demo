# Shortcuts for the commands in the README.

.PHONY: help test build compose-up compose-down tf-fmt tf-validate bootstrap up kubeconfig secrets deploy smoke destroy

ECR_REPOSITORY ?= $(shell cd terraform && terraform output -raw ecr_repository_url 2>/dev/null)
TAG ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo local)
NAMESPACE ?= devops-demo

help:
	@echo 'make test          run the app tests'
	@echo 'make build         build the container image locally'
	@echo 'make compose-up    API + Postgres locally on :8000'
	@echo 'make bootstrap     create the S3 state bucket and lock table (once)'
	@echo 'make up            create the AWS side: VPC, ECR, k3s node'
	@echo 'make kubeconfig    fetch the kubeconfig from SSM into ./kubeconfig.yaml'
	@echo 'make secrets       create the Kubernetes secrets (run once per cluster)'
	@echo 'make deploy        build, push and roll out the current commit'
	@echo 'make smoke         hit the public URL'
	@echo 'make destroy       remove everything Terraform created'

test:
	cd app && python -m pytest -q

build:
	docker build -t devops-pipeline-demo-api:$(TAG) ./app

compose-up:
	docker compose up --build

compose-down:
	docker compose down -v

tf-fmt:
	cd terraform && terraform fmt -recursive

tf-validate:
	cd terraform && terraform init -backend=false && terraform validate

bootstrap:
	cd terraform/bootstrap && terraform init && terraform apply

up:
	cd terraform && terraform init && terraform apply

kubeconfig:
	aws ssm get-parameter --name /devops-pipeline-demo/kubeconfig --with-decryption --query Parameter.Value --output text > kubeconfig.yaml
	@echo 'wrote kubeconfig.yaml; export KUBECONFIG=$$PWD/kubeconfig.yaml'

secrets:
	@set -e; \
	PG_PASS=$$(openssl rand -hex 16); \
	kubectl -n $(NAMESPACE) create secret generic postgres-credentials \
	  --from-literal=POSTGRES_USER=app --from-literal=POSTGRES_PASSWORD=$$PG_PASS --from-literal=POSTGRES_DB=appdb; \
	kubectl -n $(NAMESPACE) create secret generic app-secrets \
	  --from-literal=DATABASE_URL=postgresql://app:$$PG_PASS@postgres:5432/appdb
	@echo 'secrets created'

deploy:
	@test -n '$(ECR_REPOSITORY)' || (echo 'run make up first: ECR repository is unknown'; exit 1)
	docker build -t $(ECR_REPOSITORY):$(TAG) ./app
	aws ecr get-login-password | docker login --username AWS --password-stdin $${ECR_REPOSITORY%%/*}
	docker push $(ECR_REPOSITORY):$(TAG)
	sed -i.bak 's|IMAGE_PLACEHOLDER|$(ECR_REPOSITORY):$(TAG)|g; s|IMAGE_TAG_PLACEHOLDER|$(TAG)|g' k8s/app.yaml && rm -f k8s/app.yaml.bak
	kubectl apply -k k8s/
	kubectl -n $(NAMESPACE) rollout status deployment/api --timeout=180s

smoke:
	./scripts/smoke-test.sh $(shell cd terraform && terraform output -raw api_url)

destroy:
	cd terraform && terraform destroy
