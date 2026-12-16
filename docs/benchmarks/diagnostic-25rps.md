# Proposed 25 RPS diagnostic experiment

This document preserves the approved experiment plan. The completed outcomes are in the [results report](results.md#completed-cpu-and-vu-diagnostic-experiment).

I will investigate the delivery failure observed in [stress run 49403855377](https://github.com/shashwat0912/FIN-AI/actions/runs/49403855377). Its second read-heavy 25 RPS repetition dropped six iterations. That result remains part of the benchmark evidence. I approved implementation and one execution of this experiment. The first launch stopped during control warm-up preparation, with zero timed measurements. After approval of a fresh launch, the pinned-image Docker inspection passed and all twelve timed measurements completed. The [completed results](results.md#completed-cpu-and-vu-diagnostic-experiment) retain the failed control measurement and the paired comparisons.

| Configuration    | Backend CPU quota | k6 preallocated and maximum VUs |
| ---------------- | ----------------: | ------------------------------: |
| Original control |               0.3 |                               8 |
| Test A           |               0.3 |                              16 |
| Test B           |               0.5 |                              16 |
| Test C           |               1.0 |                              16 |

I propose the original failing read-heavy workload with 90% reads and 10% writes, at 25 RPS for 60 measured seconds after a 15-second warm-up. Each configuration gets three repetitions. I use 1,200 synthetic accounts, 120,000 transactions, deterministic budgets and goals, seed 626 and date anchor `2026-12-14`. Fresh fixtures and Redis state precede each warm-up and measurement pair. Authentication, CSRF, per-user distribution, isolation and final stored-value validation follow the existing suite.

I will run three blocks on three fresh standard `ubuntu-24.04` runners. Every block runs all four configurations sequentially against the same built backend image, with a fresh backend container for each configuration. This yields 12 timed measurements and three repetitions per configuration. Within-block comparisons reduce differences in runner CPU models. I record runner model and image version for every block. A fixed order schedule spreads the control across block positions.

| Runner block | Configuration order                      |
| ------------ | ---------------------------------------- |
| 1            | Original control, Test A, Test B, Test C |
| 2            | Test C, Test B, Test A, Original control |
| 3            | Test A, Original control, Test C, Test B |

The order is recorded before execution. It does not fully balance all possible time and order effects with only three repetitions. I will include that limitation in the interpretation.

The CPU quotas will be temporary benchmark-specific overrides. The application source, security middleware, memory limits, PostgreSQL, Redis, proxy, generator CPU and memory limits, request timeout, safety gates, latency thresholds and fixture policy remain the reviewed values. I approved the requested temporary CPU quotas for this diagnostic experiment. I will verify the effective quotas with Docker inspection before each measurement and retain that metadata.

I will add narrowly selected metrics to the diagnostic evidence collector and validate its sanitization offline before proposing a launch.

- Active and maximum k6 VU samples, plus dropped-iteration timestamps and counts.
- Per-request elapsed time, operation, endpoint category, status class and correctness flag, without request URLs, headers, bodies or tokens.
- Request-duration distributions and P50/P95/P99 by operation, actual k6 elapsed time, nominal and observed requests, successful throughput and delivery.
- Backend and generator cgroup CPU usage, quota, throttled periods and time, memory and OOM counters.
- Host CPU utilization, per-CPU utilization, runnable and blocked tasks, context switches, and CPU, memory and I/O pressure stall information where available. I will record steal time where the runner exposes it.
- PostgreSQL connections, active queries, wait types, commit and rollback counters, I/O timings and temporary bytes.
- Redis operations, memory, evictions and rejected connections. I will query existing command and latency statistics where available, record their availability, and avoid altering server latency settings.

I will keep raw k6 data private on the disposable runner and export only validated fields with UTC timestamps. The exporter will verify metric counts against the stage result and reject sensitive or malformed content. Sanitization failure will upload only the fixed status report. All selected JSON, CSV and Markdown evidence will be preserved in Git after scanning.

A verified configuration must retain zero dropped iterations, no correctness or persistence failures, at least 99% delivery, under 1% unexpected responses, read P95 at most 200 ms, write P95 at most 300 ms and P99 at most 750 ms. A completed performance-gate failure is recorded, and the next preplanned diagnostic configuration may run after the host and cleanup checks pass. A safety, correctness, isolation, persistence, monitoring or sanitization failure stops the diagnostic experiment. Failed measurements are retained and never automatically retried.

I will compare Original control with Test A within each block for an association with generator concurrency. I will compare Test A, Test B and Test C for an association with the backend quota. I will examine variation across blocks, scheduling metrics, VU occupancy and the timing of dropped arrivals alongside backend throttling and request tails. Additional VUs can also hide backend stalls by keeping more requests in flight, so a passing Test A would require that context. These controlled comparisons and three repetitions can show associations, while scheduling, order effects and transient runner behavior still limit causal claims.

The proposed launch will use a separate diagnostic marker, read-only repository permissions, pinned actions, seven-day artifacts, private Docker networking, loopback access, bounded jobs and scoped cleanup. I will not reuse a baseline, stress or soak marker for the diagnostic run.

The estimate is 10–18 minutes per block, or 30–54 runner minutes total, with 30-minute job limits. Compute uses standard public GitHub-hosted runners. The first attempt has no timed measurements and remains documented in the [attempt report](results.md#cpu-and-vu-diagnostic-attempt). The fresh launch completed twelve timed measurements; [its results and next validation proposal](results.md#completed-cpu-and-vu-diagnostic-experiment) are ready for review.
