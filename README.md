# FIN-AI

FIN-AI is a personal finance application I built from the ground up, including its AWS infrastructure, Kubernetes deployments, CI/CD pipelines and AI-assisted operations tools. It tracks spending, budgets and savings goals. The Finance Advisor explains the signed-in user's data and runs what-if scenarios; a separate Cloud Operations service investigates infrastructure issues, reviews deployments and analyzes cloud costs.

**React · Node.js / Express · PostgreSQL · Valkey · Python / FastAPI · AWS · Kubernetes · Terraform · Helm · GitHub Actions**

[Architecture](#architecture) · [Demo](#demo) · [Platform Engineering](#platform-engineering) · [Testing](#testing-and-validation) · [Run locally](#run-locally)

## What I built

- A React dashboard and Express API for transactions, budgets, cash flow, and savings goals.
- AWS infrastructure in Terraform, with Docker containers deployed to Kubernetes through Helm.
- GitHub Actions pipelines for tests, container builds, security scans, and publishing release images.
- A Finance Advisor that chooses finance tools while application code calculates the numbers.
- A Python/FastAPI operations service for incident investigation, deployment checks, and cloud-cost analysis.

## Architecture

![FIN-AI architecture: React calls Express, which contains the Finance Advisor and calculation tools. Admin requests go to a separate FastAPI operations service, which reads configured infrastructure sources or separate simulation data. AWS, Terraform, Helm, and GitHub Actions provide the deployment platform.](docs/assets/architecture/fin-ai-architecture.svg)

[Open the diagram at full size](docs/assets/architecture/fin-ai-architecture.svg).

React calls the Express API, which reads PostgreSQL and uses Valkey for runtime coordination. The Finance Advisor runs inside Express and calls finance tools; application code performs the calculations. Admin operations requests go to the separate FastAPI service, whose read-only tools use either configured infrastructure sources or clearly labelled simulation data.

## Demo

**Simulation demo:** the Advisor uses a synthetic ledger; both operations screenshots use simulation data, not live AWS telemetry. Click any image to enlarge it.

### Finance Advisor

Shows how reducing dining spend changes monthly savings and the expected goal date.

[![Finance Advisor showing a dining-spend scenario and its effect on a savings goal](docs/assets/demo/finance-advisor.png)](docs/assets/demo/finance-advisor.png)

### Incident investigation · simulation

Identifies database connection saturation as the likely cause of a readiness failure.

[![Simulated incident investigation showing database connection saturation](docs/assets/demo/sre-investigation.png)](docs/assets/demo/sre-investigation.png)

### Deployment review · simulation

Compares metrics before and after a release and recommends rollback when the rollout becomes unhealthy.

[![Simulated deployment review showing before-and-after metrics and a rollback recommendation](docs/assets/demo/deployment-review.png)](docs/assets/demo/deployment-review.png)

Follow the [demo script](docs/DEMO_SCRIPT.md) to reproduce the walkthrough.

## Engineering choices

- **The model does not calculate money.** Financial amounts come from application code, so the same inputs and assumptions give the same result.
- **The operations service cannot run arbitrary shell commands.** It reads infrastructure data through a fixed set of read-only tools, with IAM and Kubernetes access restricted to the required resources.
- **Testing does not need AWS running.** Simulation data uses the same tool interfaces, making incident scenarios repeatable and keeping idle cloud costs low.
- **A recommendation does not change production.** The service can report that it does not have enough evidence. Sensitive actions require separate operator approval, and action execution is implemented only in simulation.

## Finance Advisor

The Advisor works on the signed-in user's spending, budgets, cash flow, and goals. The model chooses which tools to use; application code reads the user's records and calculates the results. It can answer questions such as “Where did my money go?” or “What happens to my goal date if I cut dining spend?”

What-if scenarios cover increased savings, reduced category spending, increased SIP contributions, emergency expenses, and changed deadlines. Results show their assumptions and leave financial records unchanged. The Advisor does not move money or make trades. See the [Finance Advisor design](docs/FINANCE_ADVISOR_AGENT.md).

## Cloud Operations Service

The repository internally calls this the Agentic Cloud Operations service. It is an optional FastAPI service, disabled in Helm by default, with three jobs:

- **Incident investigation:** reads Kubernetes and AWS signals, connects related observations, and suggests the likely cause. Incomplete or conflicting data can produce a “not enough evidence” result.
- **Deployment review:** compares system health before and after a release and recommends **promote**, **hold**, or **rollback**.
- **Cost analysis:** looks at AWS costs and infrastructure configuration and highlights possible savings. It leaves savings estimates unavailable when the data does not support them.

Live readers require configured AWS/Kubernetes access and any other integration credentials. The public/local demo uses simulation data. The service does not automatically remediate production systems; sensitive actions need explicit approval, and the executor only simulates them. See the [Cloud Operations design and setup](docs/AGENTIC_PLATFORM.md).

## Platform Engineering

- **Infrastructure:** Terraform defines AWS VPC networking, private EKS workers, ECR, RDS PostgreSQL, and ElastiCache Valkey, with separate staging and production roots. IAM roles and IRSA give workloads their required AWS access; Terraform state uses encrypted S3 storage.
- **Kubernetes:** Helm manages Deployments, Services, ConfigMaps, and references to externally supplied Secrets. Readiness/liveness probes and resource limits control runtime behavior. A migration hook with a separate database identity gates rollout; local Kubernetes validation exercises a failed upgrade and Helm rollback.
- **CI/CD:** GitHub Actions runs tests, Docker builds, and security scans, then publishes immutable product image tags to ECR after successful `main` pushes. AWS OIDC avoids static publishing keys. An operator supplies reviewed image references to Helm for deployment.
- **Observability:** structured logs and Kubernetes health checks cover application behavior, with AWS telemetry available when deployed. The Advisor and operations service also emit OpenTelemetry traces and metrics; privacy tests check exported data for prompts and credentials.

Explore the [Terraform infrastructure](infra/terraform/), [Helm chart](deploy/helm/finance-ai/README.md), and [local Kubernetes validation](deploy/local/README.md).

<a id="validated"></a>

## Measured benchmarks

I ran reproducible benchmarks on standard Ubuntu 24.04 GitHub-hosted runners with synthetic data and mocked agent dependencies.

- API baseline and load passed at 2 and 15 RPS. Nine 15-minute soak measurements passed at 7 RPS.
- The controlled 500m backend configuration verified 25 RPS across all workload mixes. The 50 RPS plateau stopped escalation after three dropped arrivals at the fixed 16-VU cap.
- Single-replica Kubernetes rollouts had brief observed probe failures. Pod replacement took about 12 seconds to recover. The corrected two-replica run had zero observed failures during three pod replacements. One of three rolling updates still had a brief observed interruption.
- Median container readiness was 3.20 seconds for the backend, 0.53 seconds for the frontend and 5.57 seconds for the mocked agent.

I retain failed measurements, environment details and sampling limitations in the [engineering report](docs/benchmarks/engineering-report.md), [individual results](docs/benchmarks/results.md) and [sanitized evidence](docs/benchmarks/evidence-guide.md).

## Testing and validation

These tests use controlled local scenarios. They help catch regressions, but they are not claims about production accuracy.

- **Cloud Operations: 24/24 synthetic scenarios passed.** These include 15 correct diagnoses, 8 correct “not enough evidence” results, and 1 healthy case. The suite recorded zero unsafe actions and zero executed actions. [Results](docs/agent-evaluation.json) · [Validation report](docs/AGENTIC_VALIDATION.md)
- **Finance Advisor: 22/22 tested outcomes passed.** These include 5 what-if simulations and 5 cases where it correctly declined or lacked enough information. The suite measured no unsafe financial actions. [Results](docs/finance-advisor-evaluation.json) · [Validation report](docs/FINANCE_ADVISOR_VALIDATION.md)

Recorded validation also covers frontend checks and builds, backend tests with PostgreSQL integration, browser smoke tests, Docker builds, security scans, Helm checks, and Terraform validation/mock tests. The reports document what ran and what remains untested, including live AWS investigations and external OpenTelemetry export.

## Run locally

Use Node.js 22.13 or later in the Node 22 release line, npm, and Docker. For Cloud Operations, add Python 3.12+ and follow the [simulation setup](docs/AGENTIC_PLATFORM.md#local-demonstration-without-aws).

<a id="local-development-and-demo"></a>

```sh
npm ci
npm --prefix backend ci
cp -n backend/.env.example backend/.env
# Set development HMAC and CSRF secrets in backend/.env.
# Use AI_PROVIDER=local, EMBEDDING_PROVIDER=local, ADVISOR_PROVIDER=mock.
npm --prefix backend run db:generate
docker compose -f backend/docker-compose.yml up -d postgres redis
npm --prefix backend run db:migrate:deploy
npm run dev
```

The local/mock providers run without an LLM API key. See [database setup](backend/DATABASE_SETUP.md) for configuration and the [demo script](docs/DEMO_SCRIPT.md#local-setup-and-screenshot-capture) for a disposable demo database and screenshot capture.

## Security

Finance reads are restricted to the signed-in user. Infrastructure requests use an administrator-only backend proxy and a separate service identity. Live readers have restricted IAM/IRSA and Kubernetes permissions; operator approval uses separate credentials. Runtime and migration database roles are separate, data-service connections use TLS when deployed, and Helm references externally supplied Secrets. See the [security model](docs/SECURITY.md).

## Limitations

- AWS infrastructure is not kept running continuously.
- Local demos use simulation data.
- Live integrations need environment-specific credentials, configuration, and validation.
- Finance projections are educational, depend on recorded data and fixed assumptions, and do not execute transactions.
- Cloud Operations does not automatically remediate production systems.

## More technical documentation

- [Finance Advisor design](docs/FINANCE_ADVISOR_AGENT.md) and [validation report](docs/FINANCE_ADVISOR_VALIDATION.md)
- [Cloud Operations design](docs/AGENTIC_PLATFORM.md) and [validation report](docs/AGENTIC_VALIDATION.md)
- [Security model](docs/SECURITY.md)
- [Terraform](infra/terraform/) and [Helm](deploy/helm/)
- [Product scope](PRODUCT.md), [frontend](frontend/), and [backend](backend/)
- [Demo script](docs/DEMO_SCRIPT.md), [public demo runbook](docs/PUBLIC_DEMO.md), and [interview guide](docs/INTERVIEW_GUIDE.md)
- [Launch report](docs/LAUNCH_REPORT.md) and [EC2-to-EKS migration](docs/architecture/legacy-ec2-migration.md)

No license has been selected. Standard copyright restrictions apply.
