# Paired A/B validation at 25 RPS

I approved 18 timed measurements comparing A at 0.3 backend CPU with B at 0.5 backend CPU. Both configurations use 384 MiB backend memory and 16 k6 VUs. I use the existing diagnostic workload, instrumentation, fixture seed 626, anchor `2026-12-14`, 1,200 accounts and 120,000 transactions. Every measurement follows a 15-second warm-up and runs for 60 seconds at 25 offered requests/s.

Each standard `ubuntu-24.04` runner block tests both configurations for all three workloads. The backend image stays identical within a block. Every configuration gets a fresh backend container, freshly seeded fixtures, the original security validation, effective quota and VU inspection, and cgroup snapshots immediately before and after generator execution.

| Block | Fixed execution order                                                      |
| ----- | -------------------------------------------------------------------------- |
| 1     | A read-heavy, B read-heavy, B write-heavy, A write-heavy, A mixed, B mixed |
| 2     | A write-heavy, B write-heavy, B mixed, A mixed, B read-heavy, A read-heavy |
| 3     | A mixed, B mixed, A read-heavy, B read-heavy, B write-heavy, A write-heavy |

The workload positions rotate across blocks. Each workload has both A-first and B-first pairs. Across nine pairs, A runs first five times and B four times. Three repetitions cannot balance nine pairs equally, so I retain the order as a limitation when interpreting differences.

The branch-scoped launch marker is `chore(benchmarks): run Linux A B validation`. Only the repository owner's first-attempt push with that exact marker runs the workflow. Jobs run sequentially and retain read-only contents permissions, pinned actions, private Docker networking, fail-closed artifact sanitization, scoped cleanup and seven-day artifacts. The existing host, correctness, persistence, isolation and performance gates apply, including zero dropped iterations. Completed performance failures are retained and the next preplanned case may run after safety and cleanup checks. Safety, correctness, persistence, isolation, monitoring or sanitization failures stop the experiment. There are no automatic retries.

I report individual results and min, median and max values by workload and configuration. Each A/B pair uses the same runner and backend image. I calculate used CPU as the cgroup usage delta divided by the boundary interval, and compare it with the allocated CPU. The report retains operation P50/P95/P99, actual elapsed throughput, VU gauges, reconstructed HTTP occupancy, dropped-arrival timestamps, PostgreSQL and Redis observations, and the paired latency and throttling differences.

The estimated total is 40–60 runner minutes on standard public GitHub-hosted runners. Each block has a 30-minute job limit and a 22-minute execution step. The validation informed the subsequently approved [configuration B stress experiment](results.md#configuration-b-progressive-stress-benchmark).

## Completed validation

I completed all 18 timed measurements in [run 49558228725](https://github.com/shashwat0912/FIN-AI/actions/runs/49558228725). Both configurations passed all three workloads across the three runner blocks. Timed dropped iterations, HTTP errors, rate-limit responses, correctness failures and persistence mismatches were zero. The [results report](results.md#paired-cpu-allocation-validation-across-workload-mixes) records every measurement, variation, paired differences, runner specifications and limitations. I preserved [sanitized evidence](evidence-guide.md#linux-ab-validation-49558228725) beyond the seven-day artifact retention.

B reduced read and write P99 and throttling in every paired comparison. A remains the lowest tested passing allocation at 25 RPS; B provides observed burst headroom without materially higher average CPU consumption. I subsequently tested 500m CPU, 384 MiB backend memory and 16 k6 VUs in the final stress experiment. The 25 RPS plateau passed and the 50 RPS plateau stopped escalation on dropped arrivals. The results report also retains the completed Kubernetes experiments.
