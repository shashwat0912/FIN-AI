# Hosted API benchmark plan

I run the ledger benchmarks on standard GitHub-hosted `ubuntu-24.04` x86-64 runners. Each job builds the checked-out backend before timing and runs it with PostgreSQL, Redis, a TLS proxy and k6 on the same runner. The app, database and Redis use an isolated Docker network. The host reaches the proxy on loopback. The workflow records actual runner and image versions and uses repository contents read access. The soak plan reads public GitHub run metadata without credentials.

I start every warm-up and measurement pair with 1,200 accounts, 120,000 transactions, 1,200 budgets and 1,200 goals. The seed is 626 and the fixed fixture anchor is `2026-12-14`. Current budget periods still follow the application clock, so I compare runs within the same calendar period. The three read/write mixes are 90/10, 10/90 and 50/50. There are three repetitions of each mix. Each measured stage follows a 15-second warm-up. The suite reseeds the disposable database and resets Redis between pairs, and it checks authentication, CSRF, ownership and both limiter scopes before timing.

| Experiment                           | Measured interval | Jobs                                                   | Estimated runner minutes |
| ------------------------------------ | ----------------- | ------------------------------------------------------ | -----------------------: |
| Baseline at 2 RPS                    | 60 seconds        | 1 job, 9 measurements                                  |                    15–20 |
| Load at 15 RPS                       | 180 seconds       | 1 job, 9 measurements                                  |                    35–42 |
| Stress at 10, 25, 50, 75 and 100 RPS | 60 seconds        | Up to 5 sequential jobs, 9 measurements per job        |        75–100 if all run |
| Soak                                 | 15 minutes        | 1 planning job and 9 measurement jobs, up to 3 at once |                  190–257 |

The full plan is about 315–420 runner minutes before queue time. These estimates include preflight, image preparation, warm-ups, and cleanup. The standard public repository runner compute is free. The job cap is 45 minutes, with 35 minutes for measurement and setup. Load has a 52-minute job cap and a 42-minute measurement step. The soak planner has a five-minute cap. Artifacts expire after seven days.

A stress job must pass all nine measurements and complete cleanup and artifact upload before the next rate can run. It stops after the first failed measurement. Passing requires the existing latency limits of 200 ms read P95, 300 ms write P95, and 750 ms P99 for each operation, under 1% unexpected responses, and at least 99% nominal request delivery. I also require zero dropped iterations and zero response correctness or persistence failures before verifying a hosted plateau. I report the highest verified offered plateau and its measured successful throughput by mix. A passing 100 RPS plateau verifies that tested point.

The soak launches from an empty commit after the stress launch. Between those markers I can update this project's benchmark results file or add evidence under `docs/benchmarks/evidence/`. The planner checks each intervening commit to keep the application, workflow and benchmark inputs identical. It verifies the completed first-attempt stress run and finds the highest contiguous successful plateau across all mixes. It calculates `min(15, floor(0.70 × plateau))`. That is 7 RPS if only 10 RPS passes, and 15 RPS if 25 RPS or higher passes. With no verified plateau, the soak measurement jobs stay blocked.

## Approval and launch

I review the plan before pushing a launch marker. The workflow listens only for branch pushes in this repository and runs a marker only for `shashwat0912` on the first attempt. A normal implementation or documentation commit leaves the benchmark jobs skipped. I wait for the current experiment to finish before pushing another marker.

From the reviewed tip of `perf/reproducible-benchmarks`, I use one command pair per approved experiment. Between the stress and soak markers I limit changes to the results file and evidence directory.

```bash
git switch perf/reproducible-benchmarks

git commit --allow-empty -m 'chore(benchmarks): run Linux API baseline' &&
  git push origin HEAD:refs/heads/perf/reproducible-benchmarks

git commit --allow-empty -m 'chore(benchmarks): run Linux API load' &&
  git push origin HEAD:refs/heads/perf/reproducible-benchmarks

git commit --allow-empty -m 'chore(benchmarks): run Linux API stress' &&
  git push origin HEAD:refs/heads/perf/reproducible-benchmarks

git commit --allow-empty -m 'chore(benchmarks): run Linux API soak' &&
  git push origin HEAD:refs/heads/perf/reproducible-benchmarks
```

## Safety and interpretation

The Linux [preflight and runtime limits](methodology.md#github-hosted-linux-pilot) also apply here. Preflight requires at least 2 logical CPUs, 7 GiB total RAM, available memory at the higher of 2,600 MiB and 25% of RAM, and at least 8 GiB free on the workspace and Docker filesystems. It samples normal pressure for at least three minutes, with at most 128 MiB swap variation and no new OOM kills. The monitor stops on OOM, critical pressure below the higher of 768 MiB and 8% available RAM, or 30 seconds of warning pressure below the higher of 1,024 MiB and 15% available RAM or at least 1% full memory PSI. It also stops below 4 GiB free disk, above 512 MiB swap growth in one minute, above 90% host CPU for one minute, or above 5% unexpected responses in a sampled 30-second window. The workload preserves the app's quotas and resource limits.

The exported CSV includes configured duration, nominally scheduled requests, observed HTTP requests, their difference, and actual elapsed time from the k6 summary. Successful and observed request rates use the actual elapsed time. The JSON also retains the configured-duration rates for comparison with the pilot and Docker process wall time for setup and teardown overhead. Counts reconcile against the request log. Each timed response is checked for expected fields and ownership, and successful updates are checked in PostgreSQL.

I review HTTP 429 separately as rate-policy evidence. I check dropped iterations alongside generator VU limits, CPU, memory and cgroup throttling before attributing a shortfall to the app. I correlate backend throttling and memory with PostgreSQL connection and wait samples and Redis command and latency statistics. Resource samples may miss brief spikes. The backend exposes no direct Node.js event-loop delay or utilization metric, so the report leaves those fields unmeasured.

Each job uploads selected JSON, CSV and Markdown. Raw process output, credentials, environment files and k6 point logs stay on the disposable runner. If sanitization fails, the upload contains only the fixed job status report.
