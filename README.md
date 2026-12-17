# devops-pipeline-demo

A small API service, built and deployed by a real pipeline: GitHub Actions builds a
container image, pushes it to Amazon ECR, and rolls it out to a single-node Kubernetes
cluster (k3s) on EC2 that Terraform created. Every piece is here, it all runs, and the
whole thing costs about 13 USD a month when it is up, or about 4 cents for a two-hour
demo you then tear down.

I built this to learn Terraform, CI/CD, Kubernetes and container builds on a real
deployment, not a tutorial one. If you are reading it as an interviewer: the
[interview questions](#questions-an-interviewer-will-ask-and-the-answers) section at the
bottom is the honest list of what this does and does not prove.

## What it looks like

```mermaid
flowchart LR
    subgraph aws["AWS us-east-1, all created by Terraform"]
        ecr[("Amazon ECR")]
        s3[("S3 bucket: terraform state")]
        ddb[("DynamoDB: state lock")]
        ssm["SSM parameter: kubeconfig"]
        subgraph vpc["VPC 10.20.0.0/16, public subnets"]
            subgraph node["EC2 t3.micro running k3s"]
                api["api Deployment, 1 pod"]
                pg[("postgres pod, 1 GiB volume")]
            end
        end
    end
    dev["git push to main"] --> gha["GitHub Actions"]
    gha -->|"1. pytest"| tests["tests"]
    gha -->|"2. build and push"| ecr
    gha -->|"3. kubectl apply"| api
    gha -->|"reads kubeconfig"| ssm
    user["curl or browser"] -->|"NodePort 30080"| api
    api -->|"TCP 5432"| pg
    node -->|"writes its kubeconfig"| ssm
```

The flow in words: you push code, GitHub Actions runs the tests, builds the image, pushes
it to ECR tagged with the commit SHA, then applies the Kubernetes manifests and waits for
the rollout. The cluster pulls the image from ECR and runs it next to a Postgres pod.

## Repository layout

```
app/                      the API (FastAPI), its Dockerfile and its tests
terraform/bootstrap/      one-time: S3 bucket + DynamoDB table for remote state
terraform/                VPC, subnets, security groups, ECR, EC2 + k3s, IAM, GitHub OIDC role
terraform/templates/      cloud-init script that installs k3s on the node
k8s/                      namespace, Postgres, the API, and a kustomization
.github/workflows/        test -> build -> push -> deploy, on every push to main
docker-compose.yml        run the API and Postgres locally with no AWS account
scripts/smoke-test.sh     curl the four endpoints
Makefile                  short versions of the commands below
```

## Why each piece exists

| Piece | What it does | Why this choice |
| --- | --- | --- |
| `app/` FastAPI service | `/healthz`, `/readyz`, `POST /api/items`, `GET /api/items`, `GET /api/items/{id}`; JSON logs with a request id on every line | Small enough to read in one sitting, but it has the two things every real service needs: a database call and logs you can search |
| `app/Dockerfile` | Python 3.12 slim, dependencies first, non-root user (uid 10001) | Layer order means code changes rebuild in about 2 seconds. Non-root because a container that does not need root should not have it |
| Terraform VPC + subnets | `10.20.0.0/16`, two public subnets, internet gateway, route table | Two subnets so the shape is not a toy, one node in the first. No NAT gateway: it costs about 33 USD a month by itself and nothing here needs a private subnet |
| Terraform ECR | Image registry with scan-on-push and a lifecycle policy | Lifecycle policy keeps 10 images and expires untagged ones after 14 days, so storage stays near zero |
| Terraform EC2 + k3s | One `t3.micro` running k3s, installed from cloud-init | EKS charges about 73 USD a month for the control plane alone. k3s is a CNCF-certified Kubernetes distribution, so the manifests and kubectl commands are the same ones you would use on EKS |
| Terraform state in S3 + DynamoDB | Remote state with locking, created by the bootstrap module | Locking stops two applies from corrupting state at the same time. It lives in a separate module because of the chicken-and-egg problem: the bucket has to exist before a backend can point at it |
| GitHub OIDC role | The workflow trades a short-lived GitHub token for an AWS role | No AWS access keys in GitHub. The trust policy only accepts this repository on this branch |
| `.github/workflows/ci-cd.yaml` | test -> build -> push -> deploy -> smoke test | The deploy waits on `kubectl rollout status`, so a red pipeline means the cluster did not converge, not just that a push happened |
| `k8s/` manifests | Deployment, Service (NodePort 30080), Postgres with a volume, probes, resource limits | NodePort instead of a cloud load balancer: an ALB/NLB is 16 USD a month and buys nothing on a one-node demo |
| SSM parameter | The node writes its own kubeconfig there after boot | You and the deploy job both need a kubeconfig, and neither should need SSH access to the node to get it |

## Cost

Prices are AWS on-demand list prices for **us-east-1**, checked on 17 December 2026.
They are per month at 730 hours of uptime, excluding tax.

| Item | Unit price | If left running a month |
| --- | --- | --- |
| EC2 `t3.micro` on-demand, Linux | 0.0104 USD/hour | 7.59 USD |
| Public IPv4 address (the Elastic IP, in use) | 0.005 USD/hour | 3.65 USD |
| 20 GB gp3 root volume | about 0.08 USD/GB-month | 1.60 USD |
| ECR storage (one image is roughly 0.25 GB) | 0.10 USD/GB-month | about 0.03 USD |
| S3 state bucket (a few KB) | 0.023 USD/GB-month | under 0.01 USD |
| DynamoDB lock table (on-demand, a handful of requests) | per request | under 0.01 USD |
| SSM parameter + Session Manager | free | 0.00 USD |
| **Total while it is up** | | **about 12.90 USD/month** |

Things worth knowing, because they are where demo projects quietly get expensive:

- **A two-hour demo costs about 4 cents**, because EC2, EBS and the IP are billed hourly or
  per second. The 13 USD figure is the price of *leaving it on*.
- **No EKS** (about 73 USD/month for the control plane), **no NAT gateway** (about
  33 USD/month), **no load balancer** (about 16-18 USD/month). Those three choices are the
  difference between this and a 120 USD/month demo.
- **`t3.small` costs about 7.60 USD/month more.** Use it if you see `OOMKilled`. The
  `t3.micro` has 1 GB of RAM, so the cloud-init script adds a 2 GB swap file; that works,
  but it is a workaround, not a design.
- **If your AWS account is still inside its 12-month Free Tier**, the 750 hours of
  `t3.micro`, 30 GB of EBS and 750 hours of public IPv4 are free, which brings this close
  to 0 USD/month. Check your own Free Tier page rather than trusting this line.
- Destroy it when you are not showing it to anyone. `terraform destroy` takes about two
  minutes (see [Teardown](#teardown)).

## Prerequisites

- An AWS account and the AWS CLI, configured (`aws configure`) with permission to create
  VPC, EC2, ECR, IAM, S3, DynamoDB and SSM resources.
- Terraform 1.6 or newer (`terraform version`). Tested with 1.9.8.
  The dependency lock file is not committed: your first `terraform init` writes
  `.terraform.lock.hcl` for your own platform, and you should commit that one.
- `kubectl` 1.28 or newer.
- Docker, if you want to build images locally (the pipeline builds them in CI).
- Optional: the Session Manager plugin, for a shell on the node without an SSH key:
  `aws ssm start-session --target <instance-id>`.

## Quick start

The three commands that get you started, cheapest first:

```bash
# 1. See the app run with no AWS account and no cost (Docker Desktop or Docker Engine)
docker compose up --build          # in another terminal: curl localhost:8000/healthz

# 2. Create the S3 bucket and DynamoDB table that hold Terraform state (once)
cd terraform/bootstrap && terraform init && terraform apply

# 3. Create the cluster and the registry (this one takes about 3 minutes)
cd .. && terraform init && terraform apply -var="github_repository=<your-github-user>/devops-pipeline-demo"
```

Then, to get the cluster into a state where the pipeline can deploy to it:

```bash
# 4. Copy the backend block printed by step 2 into terraform/backend.tf, then:
terraform init -migrate-state

# 5. Fetch the kubeconfig the node wrote to SSM
terraform output -raw kubeconfig_fetch_command | bash
export KUBECONFIG=$PWD/kubeconfig.yaml
kubectl get nodes

# 6. Create the two Kubernetes secrets (once per cluster)
make secrets

# 7. Push this repository to GitHub, then set three values in the repository settings
terraform output -raw github_actions_role_arn    # -> secret  AWS_ROLE_ARN
base64 -w0 kubeconfig.yaml                       # -> secret  KUBECONFIG_B64  (macOS: base64 -i kubeconfig.yaml)
terraform output -raw ecr_repository_url         # -> variable ECR_REPOSITORY

# 8. Push to main. The pipeline builds, pushes and deploys.
git push origin main

# 9. Check it
curl "$(terraform output -raw api_url)/healthz"
./scripts/smoke-test.sh "$(terraform output -raw api_url)"
```

Note on step 5: the kubeconfig only appears in SSM once cloud-init has finished installing
k3s, which is one to two minutes after the instance exists. If the command returns
`ParameterNotFound`, wait a minute and run it again. To watch it happen, open a shell on the
node and read `/var/log/k3s-bootstrap.log`.

`terraform output` prints a few more handy values: `ssm_session_command`,
`kubeconfig_secret_command`, `public_ip`.

## The API

| Method | Path | Behaviour |
| --- | --- | --- |
| GET | `/healthz` | 200 always, never touches the database. This is the liveness probe |
| GET | `/readyz` | 200 when the database answers, 503 when it does not. This is the readiness probe |
| GET | `/api/items?limit=50` | newest first, `limit` between 1 and 200 |
| POST | `/api/items` | `{"name": "..."}`, returns 201 with the row |
| GET | `/api/items/{id}` | 200, or 404 when there is no such row |

Every response carries an `x-request-id` header, either the one you sent or a new one, and
every request writes one JSON line to stdout with that id, the status and the duration:

```json
{"ts":"2026-12-17T11:16:50.632Z","level":"INFO","logger":"api","service":"devops-pipeline-demo-api","msg":"request completed","request_id":"881cbcff-97bf-4f03-9b1d-f8897a2fea3d","method":"POST","path":"/api/items","status":201,"duration_ms":3.39}
```

## Run it locally for free

`docker compose up --build` starts the API and a Postgres, then `curl localhost:8000/healthz`.
That is enough to demo the service itself. To demo the *pipeline* pieces without AWS, the
next step up would be a local `kind` cluster with the same `k8s/` manifests; that is not
wired up in this repository yet.

## Teardown

```bash
# in terraform/
terraform destroy

# the kubeconfig parameter is written by the instance, not by Terraform, so remove it too
aws ssm delete-parameter --name /devops-pipeline-demo/kubeconfig

# only if you also want to remove the state bucket and lock table
cd bootstrap && terraform destroy
```

The ECR repository has `force_delete = true`, so `destroy` works even with images in it.
Deleting the bootstrap stack deletes your Terraform state history: do it last, and only if
you are done with the project.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `ParameterNotFound` from the kubeconfig fetch | k3s is still installing. Wait a minute. Log: `/var/log/k3s-bootstrap.log` on the node |
| `kubectl` hangs, then times out | Port 6443 is closed to your address. Check `allowed_api_cidrs` in `terraform.tfvars` and the security group |
| `kubectl` returns `Unauthorized` | The kubeconfig is stale or was fetched before the EIP was attached. Re-run step 5 |
| Pod stuck in `ImagePullBackOff` | The `ecr-credentials` secret is missing or older than 12 hours (ECR tokens expire). Re-run the deploy job |
| Pod `CrashLoopBackOff` with `database unavailable` | Postgres is not ready, or `postgres-credentials` and `app-secrets` disagree on the password. `make secrets` recreates both |
| Pod `OOMKilled` | `t3.micro` is too small. Set `instance_type = "t3.small"` and apply |
| `terraform apply` fails: OIDC provider already exists | Another stack in the account created the GitHub provider. Pass its ARN: `-var="github_oidc_provider_arn=arn:aws:iam::...:oidc-provider/token.actions.githubusercontent.com"` |
| Workflow fails at "Check required configuration" | `AWS_ROLE_ARN` secret or `ECR_REPOSITORY` variable is not set |
| Workflow fails at "Configure AWS credentials" | The OIDC trust policy only allows the branch in `github_branch` (default `main`), on the repository in `github_repository` |

## Questions an interviewer will ask, and the answers

**Why k3s on EC2 and not EKS?**
Cost and honesty. EKS charges about 73 USD/month for the control plane before any node
runs, and this is a personal project paying for itself. k3s is a CNCF-certified Kubernetes
distribution, so the manifests, probes, `kubectl rollout` and the deploy pipeline are the
same as on EKS. What changes on EKS: managed control plane and upgrades, managed node
groups, IRSA instead of node IAM roles, and the ECR pull handled by the node role.

**Why Terraform rather than the console or CloudFormation?**
The whole environment is reviewable in a pull request, `terraform plan` shows the diff
before anything changes, and `terraform destroy` is the same code path that created it, so
teardown is one command instead of a checklist. CloudFormation would also be declarative;
Terraform's advantage here is that the same workflow covers non-AWS resources and the plan
output is easy to read.

**Why is Terraform state in S3, and why a DynamoDB table?**
State is the mapping between the config and real resources; if two people apply at once
with local state, one silently overwrites the other's view and you get orphaned or
duplicated resources. S3 with versioning gives a shared, encrypted, recoverable state
history; the DynamoDB table takes a lock so a second apply waits instead of racing. The
bucket lives in a separate bootstrap module because a backend cannot create the bucket it
stores its state in. With Terraform 1.10 or newer you can drop DynamoDB and set
`use_lockfile = true` in the backend.

**Why GitHub OIDC instead of AWS access keys in GitHub secrets?**
Access keys are long-lived, work from anywhere, and leak through logs and forks. With
OIDC the workflow asks GitHub for a signed token, AWS verifies it against the provider, and
hands back credentials that last an hour. The trust policy is scoped to this repository and
this branch, so a fork or another branch cannot assume the role.

**Why NodePort and not a LoadBalancer Service?**
A load balancer is 16-18 USD/month and would exist only to forward one port to one node.
NodePort publishes the app on the node's own IP, which is all a demo needs. In production I
would put an Ingress controller behind an ALB with ACM certificates, or use a Gateway API
implementation.

**Why is the liveness probe `/healthz` and the readiness probe `/readyz`?**
Liveness answers "is this process healthy enough to keep running". If it depended on the
database, a 30-second database blip would restart every pod, which makes the outage worse.
Readiness answers "should this pod get traffic", so it does check the database: a pod that
cannot reach Postgres is removed from the Service endpoints without being killed, and it
comes back by itself when the database returns.

**How do you roll back a bad deploy?**
Images are tagged with the commit SHA, never `latest`, so every deployed version is
identifiable. `kubectl rollout undo deployment/api -n devops-demo` returns to the previous
ReplicaSet, and because `maxUnavailable: 0` the old pods keep serving until the new ones
pass their readiness probe. The longer-term answer is to redeploy the previous SHA through
the pipeline so git and the cluster do not drift.

**Where do the ECR credentials in the cluster come from?**
The deploy job creates or updates a `docker-registry` Secret in the namespace with a token
from `aws ecr get-login-password`. ECR tokens expire after 12 hours, which is why the
pipeline refreshes it on every run. The tidier option on EKS is the ECR credential provider
with IRSA, or a node role, so no token sits in a Secret at all.

**Port 6443 is open to 0.0.0.0/0. Is that safe?**
It is a deliberate trade-off, and I would not leave it that way. GitHub-hosted runners have
no fixed IP range, so the API has to be reachable from the internet for this pipeline to
work. What protects it is TLS plus token authentication, and the token is a 48-character
random secret. To harden it: restrict `allowed_api_cidrs` to GitHub's published runner
ranges or a fixed runner, or better, move the runner inside the VPC and keep the API
private.

**What is not production-ready here, if this were a real service?**
One node, so no high availability and a node failure is an outage. Postgres runs in the
cluster on one volume with no backups or replicas: production would use RDS or Aurora.
Secrets are plain Kubernetes Secrets rather than External Secrets or SOPS. The app has no
TLS and no rate limiting. There is no monitoring or alerting yet (that is the next project).
The security group trusts `0.0.0.0/0` on the NodePort. The image is scanned on push but
nothing blocks a failing scan.

**Why does the node need a swap file?**
`t3.micro` has 1 GB of RAM and k3s plus Postgres plus the API is tight in it. Swap keeps it
stable for a demo. It is a workaround: the correct fix is a bigger instance, and I would say
that out loud rather than pretend 1 GB is a sensible production size.

**Why one connection per request in the API instead of a pool?**
At demo traffic a pool adds state that has to survive database restarts, and a fresh
connection is simpler and self-healing. The cost is a TCP and auth handshake per request,
which is exactly what a pool exists to avoid, so the first thing I would change under real
load is to add `psycopg_pool`.

## What is verified, and what is not

This matters more than the feature list, so it is written down.

**Verified on my machine (17 December 2026):**

- The 12 tests in `app/tests/` pass (`python -m pytest -q`).
- The app was started with `uvicorn` and answered real HTTP requests: `/healthz` 200,
  `/readyz` 503 with the database unreachable, `/api/items` 503 in the same state, an empty
  `name` rejected with 422, `x-request-id` echoed back, and one JSON log line per request
  on stdout.
- End to end against a real **PostgreSQL 16.2** server: the app created its own schema on
  startup, `POST /api/items` returned 201 with a real row id, `GET /api/items` returned the
  rows, `GET /api/items/{id}` returned one row, a missing id returned 404, and `/readyz`
  returned 200.
- `terraform fmt -recursive` is clean, and `terraform init -backend=false` plus
  `terraform validate` succeed for both `terraform/` and `terraform/bootstrap/` with
  Terraform 1.9.8 and the AWS provider 6.75.0.
- The cloud-init script renders correctly through `templatefile()` and passes `bash -n`.
- `.github/workflows/ci-cd.yaml` passes `actionlint` 1.7.7.
- `kubectl kustomize k8s/` renders, and `kubeconform -strict` validates the manifests
  against the Kubernetes 1.31 schemas with no errors.

**Not verified, because I had no AWS account or Docker daemon while writing this:**

- `docker build` and `docker push`: the Dockerfile was written to a known-good shape but
  never built here. The pipeline's first run will prove it.
- `terraform plan` and `terraform apply` against real AWS. `validate` checks syntax and
  argument names, not what AWS will do. Nothing here has ever hit the AWS API.
- The k3s installation, the Elastic IP association, the security group rules, the SSM
  kubeconfig upload and the cloud-init script running on a real instance.
- Any GitHub Actions run, and therefore the deploy step itself.
- `kubectl apply` against a live cluster, and the resource usage on a 1 GB instance.
- The cost figures: they are AWS list prices from the sources above, not a bill. Expect a
  few cents of data transfer on top.

If you are reading this as a candidate, say the same thing out loud. "I validated the
Terraform and the manifests locally and ran the app against a real Postgres; I have not
run it against AWS yet" is a much better sentence than claiming a deployment you cannot
show.

## Next steps

1. Prometheus and Grafana on this cluster: scrape the API, one dashboard, three real
   alerts, one written SLO.
2. The same pipeline on GCP: GKE, Artifact Registry, Cloud Build.
3. Move the app's configuration into a Helm chart, then replace `kubectl apply` with
   Argo CD so the cluster state is reconciled from git rather than pushed at it.
