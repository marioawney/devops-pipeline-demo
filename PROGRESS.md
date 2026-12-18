# Progress log

A running build log for this project. Newest entry first.

## 18 December 2026

- Updated checkout, Python setup and AWS credentials actions to Node 24-compatible releases after GitHub flagged a Node 20 deprecation. The Test job passed; build, push and deploy remained skipped.
## 17 December 2026

- Created the repository and pushed the 28 project files: the FastAPI app and its tests, the Terraform roots, the Kubernetes manifests, the CI workflow and the README.
- The CI workflow ran on that first push. The tests passed; the deploy job failed because AWS is not configured for this repository yet.
- Gated the deploy job on the `ECR_REPOSITORY` repository variable, so main is green and the deploy path stays intact for when AWS is set up.
- Not deployed to AWS yet. The deploy steps in the README still have to be run against a real account.
