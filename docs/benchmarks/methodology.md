# Benchmark methodology

## Environment and safety

I run the benchmark categories sequentially on local Docker and use a disposable kind cluster for Kubernetes. The output records the source commit, architecture, tool and image versions, dataset date and seed, CPU and memory limits, and timestamps. Application images build from the Git tree at that commit. The suite generates temporary credentials, uses an isolated Docker network and a loopback HTTPS entry point, and verifies the temporary TLS certificate in both clients. The backend uses production-mode middleware, default JWT lifetimes, CSRF verification, and Redis-backed rate limiting. Forecasts and paid model calls are outside the local runs.

The preflight samples normal macOS pressure for at least three minutes, allows ≤128 MiB of swap variation and requires ≥20 GiB free disk. It checks Docker VM `MemAvailable` and requires 2,600 MiB for API workloads and 3,000 MiB for multi-image and kind workloads. While running, the monitor stops on critical pressure, warning pressure sustained for 30 seconds, >512 MiB swap growth in a minute, <15 GiB disk, CPU above 90% for a minute, Docker headroom under 10% for 30 seconds, or an observed OOM. It stops k6 on >5% unexpected responses over the sampled 30-second window. Kubernetes fault windows continue to record failed probes subject to the host limits and rollout timeout. Cleanup is limited to the unique run ID.

## GitHub-hosted Linux pilot

The hosted pilot runs on one standard `ubuntu-24.04` x86-64 runner. The environment record captures the actual CPU model and logical count, RAM, architecture, free workspace and Docker disk, runner image version when exposed, and software versions. I record image preparation and stack setup before the warm-up and timed measurements. Native Docker and the load generator share the runner with the application, PostgreSQL, and Redis.

| Linux check              | Threshold                                                                                                                               |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------- |
| Preflight capacity       | At least 2 logical CPUs and 7 GiB physical RAM                                                                                          |
| Preflight memory         | Available memory at least the higher of 2,600 MiB and 25% of actual RAM for the pilot                                                   |
| Preflight stability      | At least 3 minutes of normal pressure, ≤128 MiB swap variation, and no increase in host OOM kills                                       |
| Disk                     | At least 8 GiB free on both workspace and Docker storage at preflight. Stop below 4 GiB on either filesystem                            |
| Immediate runtime stop   | Host or benchmark container OOM, or available memory below the higher of 768 MiB and 8% of RAM                                          |
| Sustained memory warning | Stop after 30 seconds below the higher of 1,024 MiB and 15% of RAM, or with memory PSI `full avg10` at or above 1%                      |
| Other runtime limits     | Stop on >512 MiB swap growth in 1 minute, host CPU >90% for 1 minute, or unexpected API responses >5% over the sampled 30-second window |

Linux memory pressure uses available RAM and the kernel's 10-second average of full memory stalls. The disk gate uses the filesystems observed at runtime and avoids broad cleanup of the runner image. The pilot uses the same four VUs, repetitions, request limits, and application controls as the Mac pilot. The artifact directory is produced from selected structured evidence. It excludes scratch files, container logs, and raw k6 console output.

## Data and API workloads

The generator uses seed 626 and records the date anchor. The pilot seeds 100 users, 10,000 transactions, 100 budgets and 100 goals. The full API uses 1,200 users, 120,000 transactions, 1,200 budgets and 1,200 goals. Each account owns its records and gets exactly 100 transaction rows. The runner verifies ownership and resets data and Redis between comparable repetitions.

k6 runs in a separate container capped at one CPU and 300 MiB. Each open-loop iteration sends one request. The workload walks the synthetic account pool in a fixed order. The account revisit interval exceeds the HTTP timeout on every planned ledger stage. The user quota check includes the shared budget and goal bucket and reserves space for warm-up and setup. The shared IP auth limiter still sees in-flight requests and failed auth attempts. Pilot-only correctness checks verify that the budget and goal routes share both buckets and that a second synthetic user retains its own quota. These checks run outside the timed measurements.

I validate ownership and response fields for every timed operation. Goal and budget updates use distinguishable values and the final successful values are checked against PostgreSQL after the stage. The recorded outcomes distinguish confirmed successes, HTTP 429, other HTTP errors, transport errors, and successful HTTP codes with invalid response data. The request log is reconciled against the k6 HTTP request counter.

| Profile      | Measured interval | Traffic                                                                                  |
| ------------ | ----------------: | ---------------------------------------------------------------------------------------- |
| Baseline     |               60s | 2 requests/s, 4 VUs                                                                      |
| Load         |              180s | 15 requests/s, 8 VUs                                                                     |
| Stress       |   60s per plateau | 10, 25, 50, 75 and 100 requests/s, with 4, 8, 16, 32 and 64 VUs                          |
| Soak         |              900s | At most 15 requests/s and at most 70% of the highest consistently passing stress plateau |
| Transactions |              180s | One mixed read/create request per 10 seconds within the shared IP budget                 |
| Advisor mock |              180s | One mock-provider Advisor request per 10 seconds                                         |

Baseline, load, stress and soak each use the 90/10 read-heavy, 10/90 write-heavy, and 50/50 mixed workload. Each stage gets a 15-second warm-up and three comparable measured repetitions. The warm-up uses a separate generator process and warms the application and dependency state. The measured process establishes its own TLS connections.

The ledger thresholds are read P95 ≤200 ms, write P95 ≤300 ms, and P99 ≤750 ms for each operation, with <1% unexpected responses and ≥99% delivery. The stage outputs include raw k6 JSON points, an aggregate JSON result, per-endpoint and operation P50/P95/P99, counts, throughput, delivery, and persistence evidence. Throughput uses the configured measurement duration. Three-run comparisons use the median and min–max range across repetitions. A repeatable failure with elevated HTTP 429 is rate-policy evidence. Other failures are correlated with PostgreSQL waits and connection use, Redis command statistics and percentiles, Docker CPU and memory, cgroup throttling, and generator usage. If all tested levels pass, the maximum verified rate is the top tested level.

## Kubernetes

The runner uses the existing chart and local values. A dedicated Nginx TLS proxy reaches the backend ClusterIP Service through the kind network, and the host connects through a loopback-bound NodePort mapping. Application Pod replacement leaves the proxy endpoint available. The benchmark measures initial install, each healthy rolling update, each failed deployment, each manual rollback, and each controlled Pod deletion in separate windows. A healthy rollout switches to another immutable local tag with the same build contents, which keeps the code constant during rollout measurement.

Two probe streams run at 2 requests/s each through the same path. One checks `/readyz`, and one checks the status, owner and response shape of an authenticated goal read. I record container and pod timestamps, deployment generations and status, first unready probe event and the controller progress-deadline condition. The request CSV preserves every response and timeout. The case JSON includes the number and maximum consecutive count of failures, disruption windows bracketed by successes, and recovery measured from the action to the first of three subsequent successful probes after the last observed failure. A failed rollout can leave the prior revision serving traffic throughout.

## Containers and CI

The container suite records first usable response, a 30-second idle sample, and resource consumption at a fixed loaded request rate. It repeats the frontend static asset, backend ledger and Cloud Operations mock investigation profiles three times. Image results distinguish Docker's local image size from compressed OCI layer bytes where the exported descriptors provide them. Loaded samples include CPU per successful request, memory, peaks and throughput.

The historical collector uses completed, successful first-attempt `main` push runs. Workflow wall time is creation to last completed job, execution is workflow start to last completed job, and queue timing is creation to workflow start. First-job delay is recorded separately. GitHub's `updated_at` is retained as metadata because it can move well after completion. The critical path follows dependency edges from the last job through the latest-finishing required predecessor. Percentiles use the median for P50 and nearest rank for P95. Cache counts come from job logs, and comparisons account for workflow revision, package-lock and Dockerfile revisions. Expired logs leave cache status unknown.
