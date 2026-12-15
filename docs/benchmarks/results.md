# FIN-AI benchmark results

## Mac pilot status

I retried the pilot on December 14, 2026, against application commit `e92e0944956d65f18dfcd72b28f61b82f74e338b`. Preflight passed all 37 samples over 3m40s. Memory pressure stayed normal, swap stayed at 48 MiB, and disk had 42.77 GiB free. The four Docker VM samples showed 3,450–3,486 MiB available out of 3,916 MiB.

The safety monitor stopped the run during backend-image preparation, before the isolated stack started. Warning-level pressure lasted 30.16 seconds across the observed samples. At the stop sample, swap had increased from 48 MiB to 622.69 MiB over 40.21 seconds, also above the 512 MiB-per-minute stop limit. Sampled host CPU was 16–32%, and free disk reached 41.38 GiB. The runner verified cleanup. The preflight and setup samples are saved under `raw/pilot-2026-12-14/`.

The planned pilot load is nine minutes of authenticated measurements plus two minutes and 15 seconds of warm-up. It requires at least 2,600 MiB available in Docker, 20 GiB of free disk, and three minutes of normal macOS pressure with stable swap before setup. This attempt establishes that the Mac also needs enough memory headroom to complete image preparation within the runtime limits. The minimum extra Mac headroom and peak Mac demand under traffic remain unmeasured.

| Measurement                                                        | Evidence                                                     |
| ------------------------------------------------------------------ | ------------------------------------------------------------ |
| Mac pilot latency, throughput, errors, correctness and persistence | Unmeasured. The safety stop occurred before k6 sent traffic. |
| Mac pilot PostgreSQL, Redis and container resources under load     | Unmeasured. The run ended before the isolated stack started. |
| Hosted API baseline and load                                       | Measured at 2 and 15 requests/s on Linux                     |
| Hosted stress                                                      | 10 RPS passed, 25 RPS stopped on dropped iterations          |
| Hosted soak                                                        | Measured at 7 RPS across nine 15-minute stages               |
| Container startup, image sizes and resource consumption            | Pending approved local execution                             |
| Kubernetes rollout, rollback and service disruption                | Pending approved local kind execution                        |
| Historical cloud billing and deployment projections                | No billing export or approved API retrieval in this phase    |
| Historical GitHub Actions timing                                   | Measured from GitHub metadata and available job logs         |

## GitHub-hosted Linux pilot

The [preserved pilot JSON and CSV](evidence/linux-pilot-49368351420/) retain the measured values and environment metadata after the Actions artifact expires. The [hosted API results](#hosted-api-baseline-and-load) are below.

I ran the approved pilot on a standard Linux x86-64 GitHub-hosted `ubuntu-24.04` runner on December 15, 2026, local time. The [Actions run](https://github.com/shashwat0912/FIN-AI/actions/runs/49368351420) completed successfully at source commit `8a842a191ada25509a7da531d8caddd547331748`. The [seven-day sanitized artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49368351420/artifacts/16800755713) contains the structured JSON, measurement CSV and Markdown report. The local copy under `raw/linux-pilot-49368351420/` remains ignored by Git.

The runner reported an AMD EPYC 9V45 processor, four logical CPUs, 15.61 GiB RAM and x86-64 architecture. It used Ubuntu 24.04.5 LTS, runner image `ubuntu24` version `20261129.29.1`, Docker 28.0.4, Compose 2.38.2, Python 3.12.3, Node 22.24.0, PostgreSQL 15.20, Redis 7.4.12 and k6 image `grafana/k6:2.1.0`. Both workspace and Docker storage had 84.75 GiB free at the start. Application image preparation finished before the timed traffic.

Preflight passed 37 samples over 3m36s. Pressure remained normal, swap and swap activity remained zero, the lowest available host memory was 14,988 MiB, and no OOM kill occurred. The Linux safety thresholds stayed at 3m of normal pressure, at least 3,996 MiB available on this runner, at least 8 GiB free disk, and at most 128 MiB swap variation. The runtime monitor recorded 101 samples. Its lowest available memory was 14,377 MiB, peak sampled host CPU was 84.09% during image preparation and 13.96% during timed measurements, and minimum free disk was 82.40 GiB. Swap stayed at zero, maximum memory PSI full average was 0.14%, and there was no safety stop or OOM.

I measured three 60-second repetitions at each offered rate. Each repetition had a 15-second warm-up, authenticated reads and writes, and a fresh deterministic dataset. Values below are medians of the three repetition summaries; latency values are in milliseconds.

| Offered requests/s | Successful requests/s | Read P50/P95/P99 | Write P50/P95/P99 | Error rate |
| -----------------: | --------------------: | ---------------: | ----------------: | ---------: |
|                  2 |                 2.017 |           6/8/11 |            7/9/22 |         0% |
|                  5 |                 5.017 |           5/8/22 |            6/8/17 |         0% |
|                 10 |                10.017 |           5/7/39 |            6/8/16 |         0% |

Across the nine timed stages, k6 recorded 3,067 requests and 3,067 successful HTTP 200 responses, with zero HTTP 429, other HTTP errors, correctness failures, transport errors or dropped iterations. The request log matched the k6 request counter in every stage. There were 3,060 nominally scheduled requests and seven additional observed requests. Throughput divides the observed successful requests by each configured 60-second interval. I checked the final stored values of 990 record-stage updates across the nine stages and found zero mismatches.

The fixture contained 100 accounts, 10,000 transactions, 100 budgets and 100 goals, with no ownership or per-account count errors. Missing and malformed JWTs returned 401, a missing CSRF token returned 403, cross-user reads and writes returned 404, and an authorized write returned 200 with a persisted value of 321. The shared IP authentication limiter processed 100 unauthorized requests with HTTP 401 before returning HTTP 429. The per-user ledger limiter allowed 100 successful requests before returning HTTP 429. A second user retained access after the first user's quota was exhausted. These deliberate limiter probes ran outside the timed measurements.

Sampled container peaks were 50.14 MiB and 8.74% CPU for the backend, 46.04 MiB and 24.61% CPU for PostgreSQL, 8.03 MiB and 4.23% CPU for Redis, and 15.00 MiB and 1.73% CPU for k6. PostgreSQL showed at most two connections, no sampled active benchmark connection, no temporary bytes and no rollback increase. Redis reached 1.35 MiB peak allocated memory with no rejected connection or eviction. The backend cgroup recorded a 63.43 MiB memory peak and no OOM kill. These are sampled or cgroup-specific figures and should not be added to infer total host demand.

This runner's four CPUs, 15.61 GiB RAM and at least 82.40 GiB observed free disk were sufficient for the approved pilot. I have not tested a smaller runner, higher rates, a soak period or Kubernetes reliability, so these results do not establish their resource needs or a saturation point. The generator and application shared one runner, and periodic sampling can miss short peaks. No paid runner or cloud resource was used.

## Hosted API baseline and load

On December 15, 2026, I tested authenticated budget and goal reads and writes with 1,200 synthetic accounts, 120,000 transactions, 1,200 budgets and 1,200 goals. I used seed 626 and the fixed fixture anchor `2026-12-14`. Each workload had three 60-second repetitions at 2 RPS and three 180-second repetitions at 15 RPS. I used a 15-second warm-up and a fresh dataset for each pair. Both launch commits used the same source tree.

| Job      | Actions run                                                                        | Sanitized artifact                                                                                | Preserved evidence                                      |
| -------- | ---------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Baseline | [Run 49385132607](https://github.com/shashwat0912/FIN-AI/actions/runs/49385132607) | [Artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49385132607/artifacts/16805874401) | [JSON and CSV](evidence/linux-api-baseline-49385132607) |
| Load     | [Run 49389577097](https://github.com/shashwat0912/FIN-AI/actions/runs/49389577097) | [Artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49389577097/artifacts/16812231381) | [JSON and CSV](evidence/linux-api-load-49389577097)     |

### Runner configuration

| Job      | Processor and architecture              | Logical CPUs |       RAM | Initial free workspace and Docker disk | Runner image           | Source commit  |
| -------- | --------------------------------------- | -----------: | --------: | -------------------------------------: | ---------------------- | -------------- |
| Baseline | AMD EPYC 9V45 96-Core Processor, x86_64 |            4 | 15.61 GiB |                      84.75 / 84.75 GiB | ubuntu24 20261129.29.1 | `bcd692403738` |
| Load     | AMD EPYC 9V74 80-Core Processor, x86_64 |            4 | 15.61 GiB |                      84.75 / 84.75 GiB | ubuntu24 20261129.29.1 | `eb507c41de79` |

Both jobs used Ubuntu 24.04.5 LTS, kernel `7.0.0-1020-azure`, Docker 28.0.4, Compose 2.38.2, Python 3.12.3, Node 22.24.0, PostgreSQL 15.20, Redis 7.4.12, and `grafana/k6:2.1.0`. The support image digests matched across both jobs. The CPU models differed, so the request rate alone cannot explain latency differences.

I built the backend separately on each runner. The resulting image IDs differed. The checked-out source tree matched across the two runs.

### Throughput, timing and correctness

Throughput uses actual k6 elapsed time. Brackets show the minimum and maximum across repetitions. The latency table uses the same median and range notation for each percentile.

| Job      | Workload    | Passing repetitions | k6 elapsed seconds        | Nominal / observed requests | Successful requests/s     | Error rate        | Dropped iterations |
| -------- | ----------- | ------------------: | ------------------------- | --------------------------: | ------------------------- | ----------------- | -----------------: |
| Baseline | read-heavy  |                 3/3 | 60.001 [60.001–60.006]    |                   360 / 361 | 2.0000 [2.0000–2.0165]    | 0.00 [0.00–0.00]% |                  0 |
| Baseline | write-heavy |                 3/3 | 60.006 [60.001–60.006]    |                   360 / 362 | 2.0165 [2.0000–2.0165]    | 0.00 [0.00–0.00]% |                  0 |
| Baseline | mixed       |                 3/3 | 60.006 [60.001–60.007]    |                   360 / 362 | 2.0164 [2.0000–2.0165]    | 0.00 [0.00–0.00]% |                  0 |
| Load     | read-heavy  |                 3/3 | 180.008 [180.007–180.009] |               8,100 / 8,103 | 15.0049 [15.0048–15.0050] | 0.00 [0.00–0.00]% |                  0 |
| Load     | write-heavy |                 3/3 | 180.008 [180.001–180.008] |               8,100 / 8,102 | 15.0049 [14.9999–15.0049] | 0.00 [0.00–0.00]% |                  0 |
| Load     | mixed       |                 3/3 | 180.008 [180.001–180.008] |               8,100 / 8,102 | 15.0049 [14.9999–15.0049] | 0.00 [0.00–0.00]% |                  0 |

| Job      | Workload    | Read P50 (ms) | Read P95 (ms) | Read P99 (ms) | Write P50 (ms) | Write P95 (ms) | Write P99 (ms) |
| -------- | ----------- | ------------- | ------------- | ------------- | -------------- | -------------- | -------------- |
| Baseline | read-heavy  | 6 [6–6]       | 9 [8–10]      | 16 [9–36]     | 7 [7–7]        | 13 [10–15]     | 13 [10–15]     |
| Baseline | write-heavy | 6 [5–7]       | 7 [7–17]      | 7 [7–17]      | 7 [7–7]        | 9 [9–10]       | 18 [11–32]     |
| Baseline | mixed       | 6 [6–6]       | 8 [7–8]       | 17 [9–29]     | 7 [6–7]        | 9 [9–10]       | 12 [10–15]     |
| Load     | read-heavy  | 6 [6–6]       | 9 [9–23]      | 61 [59–63]    | 7 [7–7]        | 10 [10–11]     | 66 [57–98]     |
| Load     | write-heavy | 6 [6–6]       | 8 [8–13]      | 46 [22–70]    | 7 [7–7]        | 10 [9–10]      | 47 [40–56]     |
| Load     | mixed       | 6 [6–6]       | 8 [8–8]       | 33 [28–69]    | 7 [7–7]        | 9 [9–10]       | 60 [38–63]     |

Baseline recorded 1,085 requests against 1,080 nominally scheduled across 540.034 seconds of k6 elapsed time. It confirmed 1,085 successful responses (1,085 HTTP 200) and checked 541 final record values after writes, with 0 mismatches.

Load recorded 24,307 requests against 24,300 nominally scheduled across 1,620.058 seconds of k6 elapsed time. It confirmed 24,307 successful responses (24,307 HTTP 200) and checked 9,866 final record values after writes, with 0 mismatches.

Both jobs verified fixture ownership, authentication, CSRF, cross-user read and write isolation, and both limiter scopes. The deliberate rate-limit checks were outside the timed workload. All 18 warm-ups completed with zero response errors, dropped iterations, or persistence mismatches.

### Resource observations

| Job      | Preflight duration | Peak host CPU, setup and traffic / timed | Minimum available RAM, setup and traffic / timed | Minimum free workspace disk | Peak sampled swap |
| -------- | ------------------ | ---------------------------------------: | -----------------------------------------------: | --------------------------: | ----------------: |
| Baseline | 216.1 s            |                           77.89% / 5.76% |                          14,376 MiB / 14,682 MiB |                   81.96 GiB |             0 MiB |
| Load     | 216.1 s            |                          75.39% / 22.76% |                          14,480 MiB / 14,666 MiB |                   82.16 GiB |             0 MiB |

The table below uses resource samples within the recorded measurement start and end times. Container CPU and memory are the values sampled from Docker stats.

| Job      | Backend / PostgreSQL / Redis / k6 peak CPU | Backend / PostgreSQL / Redis / k6 peak memory | PostgreSQL connections / active | Redis peak ops/s |
| -------- | ------------------------------------------ | --------------------------------------------- | ------------------------------: | ---------------: |
| Baseline | 6.63% / 4.55% / 2.36% / 0.85%              | 50.50 MiB / 117.00 MiB / 4.75 MiB / 13.97 MiB |                           3 / 1 |               20 |
| Load     | 16.90% / 15.12% / 3.90% / 2.63%            | 58.20 MiB / 123.30 MiB / 8.45 MiB / 20.11 MiB |                           6 / 1 |              109 |

During baseline, PostgreSQL sampled wait types were Client, IO, with 0 temporary bytes and 0 additional rollbacks across the timed samples. Redis reported 0 evictions and 0 rejected connections. The backend recorded 120 throttled periods across 3,179 elapsed cgroup periods after the first sample. The largest sampled k6 throttling counter for an individual container was 0 periods.

During load, PostgreSQL sampled wait types were Client, with 0 temporary bytes and 0 additional rollbacks across the timed samples. Redis reported 0 evictions and 0 rejected connections. The backend recorded 843 throttled periods across 17,730 elapsed cgroup periods after the first sample. The largest sampled k6 throttling counter for an individual container was 0 periods.

Baseline recorded 9 of 9 measurements. The monitor recorded no safety stop. Scoped cleanup was verified.

Load recorded 9 of 9 measurements. The monitor recorded no safety stop. Scoped cleanup was verified.

Container sampling includes the monitoring workload and can miss short spikes. Node.js event-loop delay and utilization were unavailable. I verified 15 offered RPS for all three workload mixes on the reported load runner. The benchmark does not establish a saturation point. Kubernetes reliability was measured later in the [hosted reliability experiment](#hosted-kubernetes-reliability-benchmark).

## Hosted stress benchmark

I ran the stress launch once on December 15, 2026, at commit `50b12f2fd4b30d1f928ab2fc669c5055ef407f46`. The 10 RPS plateau passed all nine measurements. The 25 RPS job stopped after its second read-heavy repetition recorded six dropped iterations. The dependent 50, 75 and 100 RPS jobs were skipped. I retained the zero-drop verification requirement and made no benchmark parameter changes during execution.

The highest verified stress plateau across all three mixes is 10 offered RPS. The earlier load run separately verified 15 offered RPS. These measurements leave the stress capacity above 10 RPS unresolved.

[Actions run](https://github.com/shashwat0912/FIN-AI/actions/runs/49403855377). The successful and failed job artifacts are preserved below.

| Plateau | Job outcome | Measurements | Artifact                                                                                          | Preserved evidence                                                |
| ------: | ----------- | ------------ | ------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
|      10 | success     | 9/9 passing  | [Artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49403855377/artifacts/16815343858) | [JSON, CSV and report](evidence/linux-api-stress-49403855377-10/) |
|      25 | failure     | 1/2 passing  | [Artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49403855377/artifacts/16817486187) | [JSON, CSV and report](evidence/linux-api-stress-49403855377-25/) |

### Runner and fixture

Both jobs reported four logical CPUs on an AMD EPYC 9V74 80-Core Processor, x86-64, 15.61 GiB RAM, and 84.75 GiB initial free space on both workspace and Docker storage. Both used Ubuntu 24.04.5 LTS, kernel `7.0.0-1020-azure`, runner image `ubuntu24 20261129.29.1`, Docker 28.0.4, Compose 2.38.2, Python 3.12.3, Node 22.24.0, PostgreSQL 15.20, Redis 7.4.12, and `grafana/k6:2.1.0`. The per-job environment records retain all image IDs and support-image digests.

I used 1,200 accounts, 120,000 transactions, 1,200 budgets and 1,200 goals, seed 626 and anchor `2026-12-14`. Both jobs passed fixture ownership, JWT, CSRF, cross-user isolation and shared IP and per-user limiter checks. Each measured stage followed a 15-second warm-up and fresh deterministic fixtures. The 10 RPS job used four VUs and the 25 RPS job used eight VUs, as configured.

### Individual measurements

Successful throughput uses observed successful requests divided by k6 elapsed time. Each row is one 60-second repetition. Latency values are milliseconds.

| RPS | Workload    | Repetition | Pass  | Elapsed s | Nominal / observed | Successful RPS | Read P50/P95/P99 | Write P50/P95/P99 | Drops |
| --: | ----------- | ---------: | ----- | --------: | -----------------: | -------------: | ---------------- | ----------------- | ----: |
|  10 | read-heavy  |          1 | True  | 60.005388 |          600 / 601 |      10.015767 | 6/8/49           | 7/10/54           |     0 |
|  10 | read-heavy  |          2 | True  | 60.004817 |          600 / 601 |      10.015863 | 5/7/58           | 6/8/12            |     0 |
|  10 | read-heavy  |          3 | True  | 60.005067 |          600 / 601 |      10.015821 | 5/7/33           | 6/8/36            |     0 |
|  10 | write-heavy |          1 | True  | 60.006399 |          600 / 601 |      10.015598 | 5/7/17           | 6/8/79            |     0 |
|  10 | write-heavy |          2 | True  | 60.005598 |          600 / 601 |      10.015732 | 5/7/140          | 6/8/37            |     0 |
|  10 | write-heavy |          3 | True  | 60.001100 |          600 / 600 |       9.999817 | 5/6/18           | 6/8/23            |     0 |
|  10 | mixed       |          1 | True  | 60.000992 |          600 / 600 |       9.999835 | 5/7/19           | 6/8/23            |     0 |
|  10 | mixed       |          2 | True  | 60.000982 |          600 / 600 |       9.999836 | 5/6/8            | 6/8/13            |     0 |
|  10 | mixed       |          3 | True  | 60.005404 |          600 / 601 |      10.015765 | 5/6/8            | 6/8/37            |     0 |
|  25 | read-heavy  |          1 | True  | 60.009096 |        1500 / 1501 |      25.012875 | 5/8/58           | 6/14/98           |     0 |
|  25 | read-heavy  |          2 | False | 60.007059 |        1500 / 1495 |      24.913736 | 4/10/164         | 5/50/128          |     6 |

### Variation across repetitions

Values below are min / median / max. The 25 RPS summaries cover only two completed read-heavy repetitions, including the failed repetition. The remaining 25 RPS repetitions and workloads are unmeasured.

| RPS | Workload    |   n | Successful RPS                    | Read P50        | Read P95         | Read P99             | Write P50       | Write P95          | Write P99            |
| --: | ----------- | --: | --------------------------------- | --------------- | ---------------- | -------------------- | --------------- | ------------------ | -------------------- |
|  10 | read-heavy  |   3 | 10.015767 / 10.015821 / 10.015863 | 5.0 / 5.0 / 6.0 | 7.0 / 7.0 / 8.0  | 33.0 / 49.0 / 58.0   | 6.0 / 6.0 / 7.0 | 8.0 / 8.0 / 10.0   | 12.0 / 36.0 / 54.0   |
|  10 | write-heavy |   3 | 9.999817 / 10.015598 / 10.015732  | 5.0 / 5.0 / 5.0 | 6.0 / 7.0 / 7.0  | 17.0 / 18.0 / 140.0  | 6.0 / 6.0 / 6.0 | 8.0 / 8.0 / 8.0    | 23.0 / 37.0 / 79.0   |
|  10 | mixed       |   3 | 9.999835 / 9.999836 / 10.015765   | 5.0 / 5.0 / 5.0 | 6.0 / 6.0 / 7.0  | 8.0 / 8.0 / 19.0     | 6.0 / 6.0 / 6.0 | 8.0 / 8.0 / 8.0    | 13.0 / 23.0 / 37.0   |
|  25 | read-heavy  |   2 | 24.913736 / 24.963305 / 25.012875 | 4.0 / 4.5 / 5.0 | 8.0 / 9.0 / 10.0 | 58.0 / 111.0 / 164.0 | 5.0 / 5.5 / 6.0 | 14.0 / 32.0 / 50.0 | 98.0 / 113.0 / 128.0 |

All 8,402 completed timed requests returned correct HTTP 200 responses. There were zero timed 429s, other HTTP errors or transport errors. PostgreSQL final values matched 3,002 successful record-stage write checks. All eleven completed warm-ups had zero response errors, dropped iterations and persistence mismatches.

At 10 RPS, 5,406 requests were observed against 5,400 nominally scheduled, with no dropped iterations. At 25 RPS, the two repetitions observed 1,501 and 1,495 requests against 1,500 nominally scheduled each. The second delivered 99.667% of nominal requests and k6 exited 0, while the hosted verification gate failed on six dropped iterations. The k6 counter and correctness log agreed in every completed measurement. The preserved CSV includes elapsed time and the observed-minus-scheduled count.

### P99 and resource correlation

Each resource window below includes samples whose host timestamp fell within the repetition start and end timestamps. The monitoring commands run sequentially, so the samples are not instantaneous. There were seven or eight samples per timed repetition.

| RPS | Workload    | Rep | Read / write P99 ms | Host CPU peak | Backend CPU peak | Throttled periods / periods | Throttled time s | PG connections / active | Redis ops/s peak | k6 CPU peak |
| --: | ----------- | --: | ------------------- | ------------: | ---------------: | --------------------------- | ---------------: | ----------------------- | ---------------: | ----------: |
|  10 | read-heavy  |   1 | 49 / 54             |         5.56% |           14.18% | 12 / 487                    |            1.161 | 2 / 0                   |               74 |       1.56% |
|  10 | read-heavy  |   2 | 58 / 12             |        17.56% |            6.79% | 14 / 567                    |            1.022 | 2 / 0                   |               73 |       1.57% |
|  10 | read-heavy  |   3 | 33 / 36             |         5.03% |            4.84% | 8 / 486                     |            0.410 | 2 / 0                   |               74 |       1.73% |
|  10 | write-heavy |   1 | 17 / 79             |         8.06% |            5.07% | 15 / 486                    |            2.054 | 2 / 1                   |               74 |       1.64% |
|  10 | write-heavy |   2 | 140 / 37            |        17.90% |           13.96% | 17 / 567                    |            1.461 | 2 / 0                   |               74 |       1.61% |
|  10 | write-heavy |   3 | 18 / 23             |         4.51% |           11.35% | 15 / 539                    |            0.680 | 3 / 1                   |               72 |       1.30% |
|  10 | mixed       |   1 | 19 / 23             |         3.77% |            4.50% | 12 / 486                    |            0.618 | 2 / 0                   |               74 |       1.59% |
|  10 | mixed       |   2 | 8 / 13              |         3.51% |            6.13% | 13 / 561                    |            0.834 | 3 / 1                   |               74 |       1.50% |
|  10 | mixed       |   3 | 8 / 37              |         2.26% |            7.65% | 10 / 486                    |            0.785 | 2 / 0                   |               72 |       1.31% |
|  25 | read-heavy  |   1 | 58 / 98             |         8.04% |           13.85% | 32 / 490                    |            3.053 | 5 / 0                   |              181 |       3.37% |
|  25 | read-heavy  |   2 | 164 / 128           |        19.85% |           15.32% | 48 / 570                    |            6.917 | 5 / 0                   |              178 |       3.23% |

In the two 25 RPS read-heavy repetitions, read P99 rose from 58 to 164 ms and write P99 from 98 to 128 ms. Backend throttling rose from 32/490 sampled cgroup periods to 48/570, with throttled time increasing from 3.053 to 6.917 seconds. Backend sampled CPU peaked at 13.85% and 15.32% of one CPU against its 0.3 CPU quota. This associates the longer tail with greater backend throttling in that repetition. The samples cannot establish a request-level causal relationship.

The failed repetition had a 19.85% sampled host CPU peak and at least 14,683 MiB available RAM. PostgreSQL showed at most five connections, zero sampled active benchmark connections and only Client wait samples. Block read time increased by 0.066 ms across those samples, with zero rollback increase. Redis reached 178 ops/s with zero evictions or rejected connections. Its INFO output supplied no command-latency or percentile fields in these runs, so Redis latency cannot be correlated directly.

k6 had eight configured VUs, six dropped iterations, a sampled CPU peak of 3.23%, about 18.95 MiB sampled memory, and zero sampled cgroup throttling. Dropped iterations show that k6 could not start all arrivals. The artifact has no active-VU time series or per-request timing points, so I cannot establish whether all eight VUs were occupied at the drop times. Backend stalls, runner scheduling and the fixed generator limits remain possible contributors. There is no timed rate-limit response, sampled host memory pressure or sustained host CPU safety breach to explain the stop. The evidence verifies a workload delivery failure and backend throttling without establishing application or hardware saturation.

At 10 RPS, write-heavy repetition two already showed a 140 ms read P99 with only 60 read responses. Its host CPU peaked at 17.90%, and backend throttling was 17/567 sampled periods. The same mix in repetition one had a 17 ms read P99 despite greater cumulative throttled time. P99 therefore varied within a plateau as well as between plateaus. I have not attributed all tail growth to one resource.

The 10 RPS monitor recorded a brief 96.74% host CPU sample during setup and traffic sampling, with no sustained-CPU stop. Minimum available RAM was 14,377 MiB and minimum disk was 81.96 GiB. At 25 RPS, those figures were 54.94%, 14,360 MiB and 82.23 GiB. Both jobs kept zero swap, normal memory pressure, and zero host OOM counter increases. Scoped cleanup was verified for both jobs. The failure was the dropped-iteration performance gate, and the safety monitor recorded no stop.

### Stress-to-soak evidence

I retained this report and both job artifacts under the results file and evidence directory accepted by the soak source check. The stress run has a successful 10 RPS predecessor and a failed 25 RPS job. Its highest contiguous passing plateau is therefore 10 RPS, which would select 7 RPS for a separately approved soak. Later sections record the completed container and Kubernetes experiments.

## Hosted soak benchmark

I ran the existing soak workflow once on December 15, 2026, at source commit `62467fa8233948d69b0feea657e403e6bf08bf91`. Its eligibility check selected 7 RPS from the highest passing 10 RPS stress plateau in run 49403855377. All nine 15-minute measurements passed, covering three repetitions of each workload. The original failed 25 RPS stress measurements remain valid and preserved.

[Soak Actions run](https://github.com/shashwat0912/FIN-AI/actions/runs/49523943243). [Preserved per-job artifacts](evidence/linux-api-soak-49523943243/).

I retained seed 626, fixture date `2026-12-14`, 1,200 synthetic accounts, 120,000 transactions, deterministic budgets and goals, 12 k6 VUs, and a 15-second warm-up before every 900-second measurement. The application, security middleware, resource limits and safety thresholds were the reviewed values. Every job verified dataset ownership, JWT authentication, CSRF, cross-user read and write isolation and both limiter scopes.

### Individual jobs

Latency values are milliseconds. Successful throughput uses actual k6 elapsed time. Each job used a standard `ubuntu-24.04` x86-64 GitHub-hosted runner.

| Workload    | Rep | CPU model                       | Logical CPUs | RAM GiB | Initial workspace / Docker free GiB | Runner image  | Successful requests / nominal |  Elapsed s | Successful RPS | Read P50/P95/P99 | Write P50/P95/P99 |
| ----------- | --: | ------------------------------- | -----------: | ------: | ----------------------------------- | ------------- | ----------------------------- | ---------: | -------------: | ---------------- | ----------------- |
| mixed       |   1 | AMD EPYC 9V45 96-Core Processor |            4 |   15.61 | 84.75 / 84.75                       | 20261129.29.1 | 6300 / 6300                   | 900.000695 |       6.999995 | 5/7/20           | 6/8/18            |
| mixed       |   2 | AMD EPYC 9V45 96-Core Processor |            4 |   15.61 | 84.75 / 84.75                       | 20261129.29.1 | 6301 / 6300                   | 900.004384 |       7.001077 | 4/6/11           | 4/7/12            |
| mixed       |   3 | AMD EPYC 7763 64-Core Processor |            4 |   15.61 | 84.75 / 84.75                       | 20261129.29.1 | 6300 / 6300                   | 900.000394 |       6.999997 | 6/9/58           | 7/10/60           |
| read-heavy  |   1 | AMD EPYC 7763 64-Core Processor |            4 |   15.61 | 84.83 / 84.83                       | 20261129.29.1 | 6301 / 6300                   | 900.008300 |       7.001047 | 6/11/58          | 7/11/57           |
| read-heavy  |   2 | INTEL(R) XEON(R) PLATINUM 8573C |            4 |   15.61 | 84.75 / 84.75                       | 20261129.29.1 | 6301 / 6300                   | 900.007876 |       7.001050 | 7/10/49          | 8/11/51           |
| read-heavy  |   3 | AMD EPYC 7763 64-Core Processor |            4 |   15.61 | 84.75 / 84.75                       | 20261129.29.1 | 6301 / 6300                   | 900.008107 |       7.001048 | 6/11/65          | 8/12/59           |
| write-heavy |   1 | Intel(R) Xeon(R) 6975P-C        |            4 |   15.33 | 87.95 / 87.95                       | 20261129.29.1 | 6301 / 6300                   | 900.009405 |       7.001038 | 5/7/26           | 6/8/15            |
| write-heavy |   2 | AMD EPYC 9V74 80-Core Processor |            4 |   15.61 | 84.75 / 84.75                       | 20261129.29.1 | 6301 / 6300                   | 900.006856 |       7.001058 | 5/7/27           | 6/9/89            |
| write-heavy |   3 | AMD EPYC 9V74 80-Core Processor |            4 |   15.61 | 84.83 / 84.83                       | 20261129.29.1 | 6301 / 6300                   | 900.006899 |       7.001057 | 5/7/24           | 6/9/48            |

The environment JSON for every job records its kernel, Ubuntu, Docker, Compose, Python, OpenSSL, backend Node.js, PostgreSQL and Redis versions, source commit and all measured image IDs and digests. CPU models varied between jobs, which limits attribution of cross-run latency differences.

### Variation across repetitions

Values are min / median / max across three repetitions.

| Workload    | Successful RPS                 | Read P50 ms | Read P95 ms  | Read P99 ms  | Write P50 ms | Write P95 ms | Write P99 ms |
| ----------- | ------------------------------ | ----------- | ------------ | ------------ | ------------ | ------------ | ------------ |
| read-heavy  | 7.001047 / 7.001048 / 7.001050 | 6 / 6 / 7   | 10 / 11 / 11 | 49 / 58 / 65 | 7 / 8 / 8    | 11 / 11 / 12 | 51 / 57 / 59 |
| write-heavy | 7.001038 / 7.001057 / 7.001058 | 5 / 5 / 5   | 7 / 7 / 7    | 24 / 26 / 27 | 6 / 6 / 6    | 8 / 9 / 9    | 15 / 48 / 89 |
| mixed       | 6.999995 / 6.999997 / 7.001077 | 4 / 5 / 6   | 6 / 7 / 9    | 11 / 20 / 58 | 4 / 6 / 7    | 7 / 8 / 10   | 12 / 18 / 60 |

I observed 56,707 timed requests against 56,700 nominally scheduled, across 8,100.052917 seconds of actual k6 elapsed time. All completed requests passed the response checks. Timed HTTP 429, other HTTP errors, transport errors, dropped iterations and persistence mismatches were all zero. I checked 15,480 final record-stage values. All nine warm-ups also had zero response errors, dropped iterations and persistence mismatches.

### Resource and safety observations

These are periodic samples within each measurement window. Backend memory start and end are the first and last Docker samples, which can miss short-lived peaks.

| Workload    | Rep | Samples | Host CPU peak | Host available RAM minimum MiB | Backend CPU peak | Backend memory start / end | Backend throttled periods / total | PG connections peak | Redis ops/s peak | k6 CPU peak |
| ----------- | --: | ------: | ------------: | -----------------------------: | ---------------: | -------------------------- | --------------------------------- | ------------------: | ---------------: | ----------: |
| mixed       |   1 |     112 |         5.54% |                          14681 |            9.48% | 48.18MiB / 51.41MiB        | 150 / 8893                        |                   2 |               55 |       1.99% |
| mixed       |   2 |     113 |         5.03% |                          14680 |            8.59% | 44.3MiB / 50.1MiB          | 177 / 8926                        |                   3 |               55 |       1.14% |
| mixed       |   3 |     109 |         9.85% |                          14673 |           12.53% | 46.48MiB / 50.09MiB        | 284 / 8895                        |                   3 |               53 |       1.87% |
| read-heavy  |   1 |     108 |         9.52% |                          14667 |           14.46% | 46.95MiB / 50.36MiB        | 294 / 8905                        |                   4 |               55 |       2.19% |
| read-heavy  |   2 |     110 |         7.29% |                          14671 |           13.18% | 46.54MiB / 49.92MiB        | 242 / 8956                        |                   3 |               54 |       2.02% |
| read-heavy  |   3 |     108 |         8.82% |                          14666 |           23.73% | 46.98MiB / 50.16MiB        | 343 / 8916                        |                   4 |               55 |       2.16% |
| write-heavy |   1 |     113 |         5.53% |                          14440 |           10.17% | 42.84MiB / 50.36MiB        | 183 / 8955                        |                   2 |               54 |       1.78% |
| write-heavy |   2 |     111 |         6.77% |                          14666 |           10.17% | 46.97MiB / 50.07MiB        | 219 / 8916                        |                   4 |               55 |       1.71% |
| write-heavy |   3 |     111 |         6.31% |                          14672 |           13.70% | 46.81MiB / 50.2MiB         | 221 / 8919                        |                   2 |               54 |       1.64% |

Across setup and traffic samples, host CPU peaked at 96.98%, available memory stayed at or above 14,247 MiB, and free workspace disk stayed at or above 82.27 GiB. All jobs passed preflight, recorded no safety stop, and verified cleanup. Maximum sampled swap use was 0 MiB. PostgreSQL peak sampled connections were 4, and Redis reported no evictions or rejected connections.

The 15-minute stages passed the existing performance and correctness gates on these runners. Periodic resource samples and three repetitions limit conclusions about rare stalls, memory leaks or longer-term stability. Direct event-loop metrics, active-VU time series and Redis latency distributions were unavailable in the approved soak methodology. The proposed 25 RPS diagnostic plan describes the additional instrumentation and controlled configurations for approval.

[Proposed diagnostic experiment](diagnostic-25rps.md).

## CPU and VU diagnostic attempt

I launched the approved three-block experiment once on December 15, 2026, at source commit `57518538bc5c57591a8c5646d94664a73953dc5d`. Block 1 stopped during preparation of the original control's warm-up. Blocks 2 and 3 were skipped. I completed zero of the twelve planned timed measurements and did not retry the failed run.

[Actions run](https://github.com/shashwat0912/FIN-AI/actions/runs/49537359280). [Sanitized artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49537359280/artifacts/16879585605). [Preserved failure evidence](evidence/linux-cpu-diagnostic-49537359280/).

The artifact records a RuntimeError before the warm-up generator started, with no safety stop. It retains the interrupted warm-up timestamps but no specific exception message. The runner passed its three-minute preflight, fixture ownership, JWT, CSRF, cross-user isolation and limiter checks. Initial backend quota verification also completed before the warm-up call. Cleanup and artifact sanitization succeeded.

The runner was a standard `ubuntu-24.04` x86-64 GitHub-hosted runner with an Intel Xeon 6975P-C, four logical CPUs, 15.33 GiB RAM, 87.95 GiB initial free workspace and Docker disk, and runner image `20261129.29.1`. Setup resource samples showed at least 14,257 MiB available RAM, zero swap, an 82.58% host CPU peak and at least 85.48 GiB free disk. The environment JSON retains software versions and the backend image ID.

The diagnostic inspection command had omitted `--include-system-env-vars`. I reproduced the failure offline with the official k6 2.1.0 binary. Without that flag, `k6 inspect` cannot read the fixture path supplied through the environment and fails during script initialization. With the flag, inspection succeeds without sending requests. That offline check also found that k6 renders a 60-second duration as `1m0s`; I corrected the duration comparison as well. A regression check now inspects both VU limits and both stage durations using the same flags as the runner. I also added fixed preparation progress codes to future sanitized evidence.

This attempt supplies no paired performance comparisons, request-stall correlation or consistently passing CPU allocation. The original failed 25 RPS stress result and the completed soak evidence remain valid and preserved. The failure here is in diagnostic preparation and does not measure application capacity.

### Proposal after the first diagnostic attempt

The corrected twelve-measurement experiment was subsequently approved, completed and recorded below. Its results establish the within-block comparisons. Zero drops and the existing correctness, persistence, latency, error and safety gates remain required.

If those measurements identify a consistently passing configuration, I propose testing the lowest verified CPU allocation and its VU limit across all three workload mixes at 25 RPS, with three 60-second repetitions per mix. A passing result could then support a separately approved progressive stress validation with the original plateaus and stop rules. If no configuration passes consistently, I will use the new request, VU, throttling and scheduling timelines to propose a narrower follow-up. The later sizing and stress sections record the subsequently approved measurements.

## Completed CPU and VU diagnostic experiment

I completed one approved fresh diagnostic launch on December 15, 2026. All twelve timed measurements ran in the predefined order. Eleven passed the verification gates. The original control failed in block 2 on two dropped iterations. All completed responses passed correctness checks, and no safety, isolation, persistence or sanitization failure occurred. Across the twelve timed stages, I observed 18,009 successful HTTP 200 responses against 18,000 nominally scheduled, over 720.073142 seconds of actual k6 elapsed time. Timed HTTP errors, 429 responses and persistence mismatches were zero. I checked 1,798 final record-stage values after successful writes.

[Diagnostic run](https://github.com/shashwat0912/FIN-AI/actions/runs/49540485460). [Pinned-image inspection run](https://github.com/shashwat0912/FIN-AI/actions/runs/49540251212). [Preserved evidence](evidence/linux-cpu-diagnostic-49540485460/).

Before the diagnostic launch, all eight inspection combinations passed in the original pinned Linux amd64 k6 image, with zero HTTP iterations. The validation used the shared command builder, the same environment values, UID, private network, resource limits, and fixture, certificate, script and output mounts. The image ID was `sha256:9ea12698143c8ac6fbbfc578df4977c136d5baffd434305d080555b1b2cf6c06`. The inspection evidence is preserved separately.

The measured source commit was `94904658fb80b2f3822314bed8f8c1216b623467`. Each block used one backend image for all four configurations, with fresh backend containers and verified effective CPU quotas. I retained 1,200 accounts, 120,000 transactions, seed 626, anchor `2026-12-14`, the read-heavy 90/10 mix, 25 offered RPS, 15-second warm-ups and 60-second measurements. Authentication, CSRF, per-user distribution, resource memory limits and acceptance thresholds followed the approved experiment.

### Runner specifications

All three jobs used standard `ubuntu-24.04` Linux x86-64 GitHub-hosted runners with four logical CPUs, about 15.61 GiB RAM and runner image `ubuntu24 20261129.29.1`.

| Block | CPU model                       | Initial workspace / Docker free GiB | Configuration order | Artifact                                                                                         |
| ----: | ------------------------------- | ----------------------------------- | ------------------- | ------------------------------------------------------------------------------------------------ |
|     1 | AMD EPYC 9V45 96-Core Processor | 84.74 / 84.74                       | control → A → B → C | [Block 1](https://github.com/shashwat0912/FIN-AI/actions/runs/49540485460/artifacts/16879434410) |
|     2 | AMD EPYC 7763 64-Core Processor | 84.74 / 84.74                       | C → B → A → control | [Block 2](https://github.com/shashwat0912/FIN-AI/actions/runs/49540485460/artifacts/16881856554) |
|     3 | AMD EPYC 9V45 96-Core Processor | 84.74 / 84.74                       | A → control → C → B | [Block 3](https://github.com/shashwat0912/FIN-AI/actions/runs/49540485460/artifacts/16881524075) |

Per-block environment records retain the kernel, Ubuntu, Docker, Compose, Python, Node.js, PostgreSQL, Redis and image versions. The image ID in every stage verification matches its block image.

### Individual measurements and paired observations

Successful throughput uses actual k6 elapsed time. P95 and P99 are milliseconds. CPU and throttling deltas use the snapshots immediately surrounding generator execution. Those intervals include Docker start/exit transport overhead and are about 60.23–60.37 seconds. The configured CPU limit is a fraction of one CPU.

| Block | Config  | CPU / VUs | Pass  | Successful RPS | Read P95/P99 | Write P95/P99 | Timed drops | Backend used CPU | Throttled periods / total | Throttled time s |
| ----: | ------- | --------- | ----- | -------------: | ------------ | ------------- | ----------: | ---------------: | ------------------------- | ---------------: |
|     1 | Control | 0.3 / 8   | True  |      25.014775 | 6 / 18       | 7 / 61        |           0 |            0.096 | 23 / 604                  |            1.626 |
|     1 | A       | 0.3 / 16  | True  |      25.012624 | 6 / 45       | 8 / 17        |           0 |            0.098 | 21 / 603                  |            1.914 |
|     1 | B       | 0.5 / 16  | True  |      25.014636 | 6 / 11       | 8 / 22        |           0 |            0.092 | 3 / 603                   |            0.319 |
|     1 | C       | 1 / 16    | True  |      25.014488 | 6 / 8        | 7 / 16        |           0 |            0.090 | 0 / 602                   |            0.000 |
|     2 | C       | 1 / 16    | True  |      24.999858 | 8 / 15       | 9 / 46        |           0 |            0.138 | 1 / 603                   |            0.009 |
|     2 | B       | 0.5 / 16  | True  |      25.013846 | 9 / 49       | 9 / 28        |           0 |            0.140 | 16 / 603                  |            1.155 |
|     2 | A       | 0.3 / 16  | True  |      25.014007 | 20 / 65      | 19 / 135      |           0 |            0.138 | 54 / 603                  |            4.675 |
|     2 | Control | 0.3 / 8   | False |      24.980192 | 30 / 91      | 32 / 168      |           2 |            0.140 | 56 / 604                  |            5.386 |
|     3 | A       | 0.3 / 16  | True  |      25.013810 | 7 / 26       | 8 / 9         |           0 |            0.114 | 21 / 603                  |            1.862 |
|     3 | Control | 0.3 / 8   | True  |      25.014054 | 7 / 38       | 9 / 72        |           0 |            0.122 | 29 / 602                  |            1.790 |
|     3 | C       | 1 / 16    | True  |      25.013478 | 7 / 10       | 8 / 12        |           0 |            0.124 | 0 / 602                   |            0.000 |
|     3 | B       | 0.5 / 16  | True  |      25.013744 | 7 / 10       | 8 / 13        |           0 |            0.111 | 4 / 602                   |            0.367 |

| Configuration | Passing timed repetitions | Successful RPS min / median / max | Read P99 min / median / max ms | Write P99 min / median / max ms |
| ------------- | ------------------------: | --------------------------------- | ------------------------------ | ------------------------------- |
| Control       |                       2/3 | 24.980192 / 25.014054 / 25.014775 | 18 / 38 / 91                   | 61 / 72 / 168                   |
| A             |                       3/3 | 25.012624 / 25.013810 / 25.014007 | 26 / 45 / 65                   | 9 / 17 / 135                    |
| B             |                       3/3 | 25.013744 / 25.013846 / 25.014636 | 10 / 11 / 49                   | 13 / 22 / 28                    |
| C             |                       3/3 | 24.999858 / 25.013478 / 25.014488 | 8 / 10 / 15                    | 12 / 16 / 46                    |

Within block 1, changing control to A retained zero drops while read P99 increased from 18 to 45 ms and write P99 fell from 61 to 17 ms. Within block 2, A had zero drops compared with two for the control, and read/write P99 fell from 91/168 to 65/135 ms. Within block 3, both passed and A reduced read/write P99 from 38/72 to 26/9 ms. Extra VUs were useful in the block with the observed delivery failure, but the latency response was not uniform across all pairs.

Comparing A with B at the same 16 VUs, read P99 fell from 45 to 11 ms, 65 to 49 ms, and 26 to 10 ms in blocks 1, 2 and 3. Backend throttled periods fell from 21 to 3, 54 to 16, and 21 to 4. Write P99 moved from 17 to 22 ms, 135 to 28 ms and 9 to 13 ms. At C, throttling was zero in two blocks and one period in block 2. These are paired associations under the approved order schedule, with only three runner blocks.

### VU occupancy, dropped arrivals and request stalls

| Block | Configuration | k6 VU gauge sampled min–max | Verified VU cap | Peak reconstructed HTTP in flight | Requests at least 100 ms | Those overlapping a throttle sample interval |
| ----: | ------------- | --------------------------- | --------------: | --------------------------------: | -----------------------: | -------------------------------------------: |
|     1 | Control       | 0–1                         |               8 |                                 4 |                        2 |                                            2 |
|     1 | A             | 0–1                         |              16 |                                 4 |                        2 |                                            2 |
|     1 | B             | 0–1                         |              16 |                                 2 |                        0 |                                            0 |
|     1 | C             | 0–0                         |              16 |                                 2 |                        0 |                                            0 |
|     2 | C             | 0–0                         |              16 |                                 2 |                        0 |                                            0 |
|     2 | B             | 0–1                         |              16 |                                 2 |                        0 |                                            0 |
|     2 | A             | 0–1                         |              16 |                                 6 |                        9 |                                            9 |
|     2 | Control       | 0–2                         |               8 |                                 8 |                       13 |                                           13 |
|     3 | A             | 0–1                         |              16 |                                 3 |                        1 |                                            1 |
|     3 | Control       | 0–2                         |               8 |                                 4 |                        2 |                                            2 |
|     3 | C             | 0–0                         |              16 |                                 2 |                        0 |                                            0 |
|     3 | B             | 0–0                         |              16 |                                 2 |                        0 |                                            0 |

k6 VU gauges were emitted about once per second and missed short occupancy peaks. I reconstructed HTTP occupancy from recorded request end timestamps and wall durations. It estimates request concurrency and excludes other JavaScript work, and millisecond rounding limits timing precision. The preserved metrics also include VU cap gauges, timestamped drop counters and HTTP duration, wait, blocked, connect and TLS distributions.

In block 2 control, k6 dropped arrivals at `2026-12-15T12:53:36.174470130Z` and `2026-12-15T12:53:36.254917677Z`. Eight reconstructed requests were in flight at each instant, matching the verified eight-VU cap. Nearby backend samples recorded consecutive throttled periods. Between 12:53:36.169 and 12:53:36.269 UTC, throttled time increased by 368,897 microseconds. The concurrent requests included several 161–428 ms responses. The sample at 12:53:36.169 had one runnable host task, zero blocked tasks and CPU PSI some avg10 of 8.93%. Cumulative cgroup throttled time can aggregate across CPU runqueues and should not be read as a single wall-clock pause.

The block 2 control warm-up also dropped five iterations, delivered 370 of 375 nominal requests, and recorded read/write P99 of 353/471 ms. That completed performance failure was preserved. The preplanned timed measurement followed, without any parameter adjustment or retry. All other warm-ups passed.

Across the 0.3 CPU configurations, all 29 requests lasting at least 100 ms overlapped a roughly 100 ms interval in which backend throttling increased. B and C had no requests of at least 100 ms. Interval overlap is coarser than request tracing and does not prove that throttling caused each delay. The observations support an association among quota throttling, longer request occupancy and the observed VU-cap delivery failure. They do not establish a sole application root cause or rule out scheduling and order effects.

### Host scheduling and dependency observations

| Block | Config  | Mean host busy | Peak runnable tasks | Peak CPU PSI some avg10 | Mean steal time |
| ----: | ------- | -------------: | ------------------: | ----------------------: | --------------: |
|     1 | Control |          7.00% |                   9 |                   7.85% |           0.00% |
|     1 | A       |          6.95% |                  13 |                   8.89% |           0.00% |
|     1 | B       |          6.61% |                  12 |                   8.61% |           0.00% |
|     1 | C       |          6.49% |                   8 |                   7.64% |           0.00% |
|     2 | C       |         10.13% |                   9 |                   9.60% |           0.00% |
|     2 | B       |         10.15% |                  10 |                  13.63% |           0.00% |
|     2 | A       |         10.19% |                  14 |                  16.85% |           0.00% |
|     2 | Control |         10.33% |                  11 |                  14.64% |           0.00% |
|     3 | A       |          7.70% |                  10 |                  24.05% |           0.00% |
|     3 | Control |          8.06% |                  12 |                  10.08% |           0.00% |
|     3 | C       |          8.20% |                   9 |                   8.72% |           0.00% |
|     3 | B       |          7.56% |                  12 |                   8.21% |           0.00% |

Host busy time uses differences in the aggregate /proc/stat counters between boundary snapshots, excluding idle and iowait from busy time. The high-frequency samples retain per-CPU counters, runnable and blocked tasks, context switches, and CPU, memory and I/O PSI. Block 2 used an EPYC 7763 and consumed about 0.14 backend CPUs, compared with roughly 0.09–0.12 CPUs in the other blocks. The four configurations share a runner within each block, but runner model and transient scheduler differences remain factors across blocks. Average host CPU and zero sampled steal time do not exclude short scheduling stalls.

Within timed windows, PostgreSQL had at most five sampled connections and only Client wait samples. The Redis evalsha P99 values observed in those windows were about 53–64 microseconds. These Redis histograms are cumulative server-side command statistics, not per-request network latency measurements. Sampled k6 CPU peaks were at most 3.33% of one CPU. The available dependency and host evidence does not show sustained host or database saturation at this offered rate.

All three jobs passed resource preflight, preserved their configured limits and verified cleanup. Their boundary and sample data show no resource safety stop. Selected JSON, CSV and Markdown evidence has been retained beyond the seven-day artifacts. The large request, metric and scheduler JSON files are stored as deterministic gzip files. The manifest records the original SHA-256 hashes and retained paths.

### Sizing conclusion and next validation

The lowest tested backend CPU allocation that passed all three timed repetitions and warm-ups was 0.3 CPU with 16 k6 VUs, configuration A. The 0.3 CPU / 8-VU control passed only two of three timed repetitions. B and C also passed all repetitions and showed substantially less backend throttling. This conclusion applies to the diagnostic read-heavy 25 RPS workload with 384 MiB backend memory and the recorded runners. It does not establish a production resource minimum or higher-rate capacity. The original failed stress result, the first failed diagnostic preparation attempt and all soak evidence remain preserved.

I recommend a separately approved 25 RPS validation comparing A (0.3 CPU / 16 VUs) with B (0.5 CPU / 16 VUs) across read-heavy, write-heavy and mixed workloads. Three repetitions per configuration and mix would give 18 timed measurements, with paired comparisons on each runner, the same instrumentation, fresh fixtures and unchanged zero-drop and safety gates. A would validate the lowest passing CPU allocation across more workloads; B would quantify the latency and throttling headroom from its higher quota. Higher stress plateaus would need their own approval after that validation. No additional stress, soak or Kubernetes run was launched.

## Paired CPU allocation validation across workload mixes

I completed the approved 18 timed measurements on December 15, 2026, comparing A (300m backend CPU) with B (500m). Both retained 384 MiB backend memory, 16 k6 VUs, the same application source, fixtures and security controls. This is a separate experiment; I retain the original stress failure, diagnostic attempts and soak measurements unchanged.

[Validation run](https://github.com/shashwat0912/FIN-AI/actions/runs/49558228725). [Preserved sanitized evidence](evidence/linux-ab-validation-49558228725/). [Counterbalanced schedule](ab-validation.md). Sanitized artifacts: [block 1](https://github.com/shashwat0912/FIN-AI/actions/runs/49558228725/artifacts/16889446654), [block 2](https://github.com/shashwat0912/FIN-AI/actions/runs/49558228725/artifacts/16892477611), [block 3](https://github.com/shashwat0912/FIN-AI/actions/runs/49558228725/artifacts/16892559909).

18/18 timed measurements passed. I recorded 27,010 successful responses from 27,010 observed requests against 27,000 nominally scheduled, over 1080.170727 seconds of actual k6 elapsed time. Timed dropped iterations total 0. Unexpected HTTP errors, timed 429 responses, response correctness failures and persistence mismatches were zero. I verified 12,634 final record-stage values after successful writes. All 18 warm-ups passed, and no safety, isolation, cleanup or sanitization failure occurred.

Each case used 25 offered RPS, a 15-second warm-up and a 60-second measurement. The deterministic dataset contained 1,200 synthetic accounts, 120,000 transactions and 1,200 budgets and goals, seed 626 and anchor `2026-12-14`. Read-heavy, write-heavy and mixed used 90/10, 10/90 and 50/50 read/write ratios. Each paired case had fresh fixtures and a fresh backend container. Within each block all six cases used the same backend image. The measured source was `9cee1a3cc22aef7949fe32c95fb8f1da535cfaee`.

### Runner specifications and safety

| Block | Actual CPU model                | Logical CPUs | RAM GiB | Initial free disk GiB | Runner image           |
| ----- | ------------------------------- | -----------: | ------: | --------------------: | ---------------------- |
| 1     | AMD EPYC 9V45 96-Core Processor |            4 |   15.61 |                 84.82 | ubuntu24 20261129.29.1 |
| 2     | INTEL(R) XEON(R) PLATINUM 8573C |            4 |   15.61 |                 84.82 | ubuntu24 20261129.29.1 |
| 3     | Intel(R) Xeon(R) 6975P-C        |            4 |   15.33 |                 88.02 | ubuntu24 20261129.29.1 |

These are Linux x86-64 measurements on standard free `ubuntu-24.04` GitHub-hosted runners. Per-block environment records retain kernel, distribution, Docker, Compose, Python, Node.js, PostgreSQL, Redis and image versions. I verified effective 300m/500m CPU quotas, 384 MiB backend memory and the 16-VU preallocated/maximum limit before all warm-up and timed stages. Image preparation remained outside timed measurements.

Across the run, minimum sampled available host/Docker memory was 14,181 MiB, minimum free disk was 81.80 GiB, and peak sampled host CPU was 86.36%. Swap use peaked at 0 MiB. No OOM kill or sustained pressure stop occurred. Timed backend cgroup memory peaks were at most 60.39 MiB, below the unchanged 384 MiB allocation.

The original safety gates remained in force: three minutes of normal preflight pressure and stable swap (at most 128 MiB variation), at least 7 GiB RAM, two CPUs, 8 GiB free disk and at least 2,600 MiB planned headroom. The capacity-based available-memory preflight floors were 3,926–3,996 MiB on these runners. Runtime stops include critical memory pressure, warning pressure for 30 seconds, swap growth above 512 MiB in a minute, disk below 4 GiB, host CPU above 90% for a minute, OOM, correctness, isolation, persistence or monitoring failures. Performance verification still requires zero drops, at least 99% delivery, less than 1% unexpected errors, read/write P95 at most 200/300 ms and P99 at most 750 ms. No defaults or security middleware were changed.

### All individual measurements

Latency columns are P50/P95/P99 in milliseconds. Successful RPS divides completed successes by actual k6 elapsed time, including any completion tail. Used CPU is the immediate before/after cgroup usage delta divided by its boundary interval. These intervals were 60.206–60.376 seconds and include Docker start/exit transport overhead. Allocation use divides used CPU by the verified quota. Throttled seconds are cumulative cgroup counter deltas and can aggregate across runqueues.

| Block | Case          | Actual elapsed s | Successful RPS | Drops | Read latency ms | Write latency ms | Used CPU | Allocation use | Throttled periods/total | Throttled s |
| ----- | ------------- | ---------------: | -------------: | ----: | --------------- | ---------------- | -------: | -------------: | ----------------------- | ----------: |
| 1     | A-read-heavy  |        60.000368 |      24.999847 |     0 | 4/7/47          | 4/8/50           |   0.1031 |          34.4% | 24/603                  |    1.900411 |
| 1     | B-read-heavy  |        60.005506 |      25.014371 |     0 | 4/6/9           | 5/8/9            |   0.1139 |          22.8% | 3/602                   |    0.088400 |
| 1     | B-write-heavy |        60.009414 |      25.012742 |     0 | 4/6/9           | 5/8/10           |   0.1150 |          23.0% | 3/602                   |    0.241601 |
| 1     | A-write-heavy |        60.005408 |      25.014412 |     0 | 4/8/21          | 5/8/58           |   0.1270 |          42.3% | 29/602                  |    2.058143 |
| 1     | A-mixed       |        60.103676 |      24.973514 |     0 | 4/7/46          | 5/10/87          |   0.1216 |          40.5% | 34/603                  |    2.967552 |
| 1     | B-mixed       |        60.000880 |      24.999633 |     0 | 3/6/9           | 4/7/10           |   0.1024 |          20.5% | 5/603                   |    0.325241 |
| 2     | A-write-heavy |        60.001130 |      24.999529 |     0 | 7/29/107        | 8/50/138         |   0.1762 |          58.7% | 69/603                  |    6.896619 |
| 2     | B-write-heavy |        60.000903 |      24.999624 |     0 | 6/10/33         | 8/11/33          |   0.1770 |          35.4% | 13/603                  |    0.895296 |
| 2     | B-mixed       |        60.000403 |      24.999832 |     0 | 6/10/37         | 8/11/49          |   0.1706 |          34.1% | 12/603                  |    1.046859 |
| 2     | A-mixed       |        60.010109 |      25.012453 |     0 | 6/29/93         | 8/32/75          |   0.1711 |          57.0% | 62/603                  |    5.913256 |
| 2     | B-read-heavy  |        60.001158 |      24.999517 |     0 | 6/9/20          | 8/13/74          |   0.1652 |          33.0% | 14/603                  |    0.909834 |
| 2     | A-read-heavy  |        60.009355 |      25.012767 |     0 | 7/35/139        | 8/47/262         |   0.1715 |          57.2% | 61/603                  |    6.714412 |
| 3     | A-mixed       |        60.000148 |      24.999938 |     0 | 4/5/13          | 4/6/34           |   0.1017 |          33.9% | 22/602                  |    1.405552 |
| 3     | B-mixed       |        60.004768 |      25.014679 |     0 | 4/5/6           | 4/6/8            |   0.1025 |          20.5% | 4/603                   |    0.210373 |
| 3     | A-read-heavy  |        60.001167 |      24.999514 |     0 | 4/5/39          | 4/7/76           |   0.0987 |          32.9% | 20/602                  |    1.957694 |
| 3     | B-read-heavy  |        60.005855 |      25.014226 |     0 | 4/5/7           | 4/6/6            |   0.1002 |          20.0% | 4/602                   |    0.205021 |
| 3     | B-write-heavy |        60.005298 |      25.014458 |     0 | 4/6/8           | 5/7/8            |   0.1167 |          23.3% | 7/602                   |    0.284722 |
| 3     | A-write-heavy |        60.005182 |      25.014506 |     0 | 4/7/39          | 5/8/42           |   0.1183 |          39.4% | 22/602                  |    2.087035 |

The nominal schedule is 1,500 arrivals per measurement. The preserved result files retain observed counts and signed count differences; the CSV also retains scheduled and observed counts. An arrival at the scheduling boundary can produce one additional request; completion tails can lower actual throughput below 25 RPS despite full delivery. I report both counts and actual elapsed time rather than treating configured duration as observed time.

### Variation across three repetitions

Each cell below is min / median / max across the three runner blocks, without pooling operation percentiles.

| Case          | Successful RPS                    | Read P50 ms | Read P95 ms | Read P99 ms   | Write P50 ms | Write P95 ms | Write P99 ms  | Used CPU                 | Throttled s           |
| ------------- | --------------------------------- | ----------- | ----------- | ------------- | ------------ | ------------ | ------------- | ------------------------ | --------------------- |
| A-read-heavy  | 24.999514 / 24.999847 / 25.012767 | 4 / 4 / 7   | 5 / 7 / 35  | 39 / 47 / 139 | 4 / 4 / 8    | 7 / 8 / 47   | 50 / 76 / 262 | 0.0987 / 0.1031 / 0.1715 | 1.900 / 1.958 / 6.714 |
| B-read-heavy  | 24.999517 / 25.014226 / 25.014371 | 4 / 4 / 6   | 5 / 6 / 9   | 7 / 9 / 20    | 4 / 5 / 8    | 6 / 8 / 13   | 6 / 9 / 74    | 0.1002 / 0.1139 / 0.1652 | 0.088 / 0.205 / 0.910 |
| A-write-heavy | 24.999529 / 25.014412 / 25.014506 | 4 / 4 / 7   | 7 / 8 / 29  | 21 / 39 / 107 | 5 / 5 / 8    | 8 / 8 / 50   | 42 / 58 / 138 | 0.1183 / 0.1270 / 0.1762 | 2.058 / 2.087 / 6.897 |
| B-write-heavy | 24.999624 / 25.012742 / 25.014458 | 4 / 4 / 6   | 6 / 6 / 10  | 8 / 9 / 33    | 5 / 5 / 8    | 7 / 8 / 11   | 8 / 10 / 33   | 0.1150 / 0.1167 / 0.1770 | 0.242 / 0.285 / 0.895 |
| A-mixed       | 24.973514 / 24.999938 / 25.012453 | 4 / 4 / 6   | 5 / 7 / 29  | 13 / 46 / 93  | 4 / 5 / 8    | 6 / 10 / 32  | 34 / 75 / 87  | 0.1017 / 0.1216 / 0.1711 | 1.406 / 2.968 / 5.913 |
| B-mixed       | 24.999633 / 24.999832 / 25.014679 | 3 / 4 / 6   | 5 / 6 / 10  | 6 / 9 / 37    | 4 / 4 / 8    | 6 / 7 / 11   | 8 / 10 / 49   | 0.1024 / 0.1025 / 0.1706 | 0.210 / 0.325 / 1.047 |

### Paired differences within each runner

Differences below are B minus A; negative latency and throttling values favor B. Workload position rotates across blocks, with both A-first and B-first pairs for every mix. Nine pairs allow five A-first and four B-first comparisons, so execution order is not perfectly balanced.

| Block | Workload    | Read ΔP50/P95/P99 ms | Write ΔP50/P95/P99 ms | Δ used CPU | Δ throttled periods | Δ throttled s |
| ----- | ----------- | -------------------- | --------------------- | ---------: | ------------------: | ------------: |
| 1     | read-heavy  | +0/-1/-38            | +1/+0/-41             |    +0.0108 |                 -21 |     -1.812011 |
| 1     | write-heavy | +0/-2/-12            | +0/+0/-48             |    -0.0120 |                 -26 |     -1.816542 |
| 1     | mixed       | -1/-1/-37            | -1/-3/-77             |    -0.0192 |                 -29 |     -2.642311 |
| 2     | read-heavy  | -1/-26/-119          | +0/-34/-188           |    -0.0063 |                 -47 |     -5.804578 |
| 2     | write-heavy | -1/-19/-74           | +0/-39/-105           |    +0.0008 |                 -56 |     -6.001323 |
| 2     | mixed       | +0/-19/-56           | +0/-21/-26            |    -0.0005 |                 -50 |     -4.866397 |
| 3     | read-heavy  | +0/+0/-32            | +0/-1/-70             |    +0.0015 |                 -16 |     -1.752673 |
| 3     | write-heavy | +0/-1/-31            | +0/-1/-34             |    -0.0016 |                 -15 |     -1.802313 |
| 3     | mixed       | +0/+0/-7             | +0/+0/-26             |    +0.0008 |                 -18 |     -1.195179 |

### VU occupancy and scheduling evidence

| Block | Case          | Sampled active VUs min–max | Reconstructed mean / peak HTTP occupancy | Requests ≥100 ms / overlapping throttle interval | Mean host busy | Peak runnable tasks | Peak CPU PSI avg10 |
| ----- | ------------- | -------------------------- | ---------------------------------------: | ------------------------------------------------ | -------------: | ------------------: | -----------------: |
| 1     | A-read-heavy  | 0–1                        |                                0.121 / 4 | 2 / 2                                            |          7.23% |                   7 |             19.25% |
| 1     | B-read-heavy  | 0–0                        |                                0.111 / 1 | 0 / 0                                            |          7.98% |                   7 |              8.76% |
| 1     | B-write-heavy | 0–1                        |                                0.120 / 2 | 0 / 0                                            |          7.85% |                  10 |              8.92% |
| 1     | A-write-heavy | 0–2                        |                                0.166 / 6 | 6 / 6                                            |          8.46% |                  12 |             10.25% |
| 1     | A-mixed       | 0–1                        |                                0.167 / 6 | 10 / 10                                          |          8.12% |                  12 |             10.56% |
| 1     | B-mixed       | 0–0                        |                                0.102 / 1 | 0 / 0                                            |          6.97% |                  15 |              8.44% |
| 2     | A-write-heavy | 0–1                        |                                0.313 / 6 | 23 / 23                                          |         11.40% |                  11 |             13.00% |
| 2     | B-write-heavy | 0–1                        |                                0.200 / 2 | 0 / 0                                            |         11.37% |                  14 |             12.20% |
| 2     | B-mixed       | 0–1                        |                                0.195 / 3 | 1 / 1                                            |         11.20% |                  11 |             10.89% |
| 2     | A-mixed       | 0–1                        |                                0.265 / 7 | 11 / 11                                          |         11.19% |                  14 |             14.82% |
| 2     | B-read-heavy  | 0–0                        |                                0.177 / 4 | 2 / 2                                            |         11.02% |                  11 |             10.15% |
| 2     | A-read-heavy  | 0–1                        |                                0.301 / 9 | 23 / 23                                          |         11.14% |                  11 |             15.71% |
| 3     | A-mixed       | 0–0                        |                                0.113 / 3 | 1 / 1                                            |          6.52% |                  10 |              9.14% |
| 3     | B-mixed       | 0–0                        |                                0.099 / 1 | 0 / 0                                            |          6.78% |                   9 |              9.11% |
| 3     | A-read-heavy  | 0–1                        |                                0.116 / 4 | 2 / 2                                            |          6.61% |                   9 |             10.60% |
| 3     | B-read-heavy  | 0–0                        |                                0.096 / 2 | 0 / 0                                            |          6.87% |                   9 |              8.84% |
| 3     | B-write-heavy | 0–0                        |                                0.118 / 1 | 0 / 0                                            |          7.47% |                  11 |              9.15% |
| 3     | A-write-heavy | 0–2                        |                                0.144 / 3 | 2 / 2                                            |          7.57% |                  12 |             10.25% |

All timed drop timestamp arrays are empty. One-second VU gauges can miss short concurrency peaks. Reconstructed occupancy uses request-end timestamps and wall durations, has millisecond precision, and excludes other JavaScript work. Roughly 100 ms scheduler intervals retain CPU counters, runnable/blocked tasks, context switches and PSI. A request overlapping an interval with a throttling increment is an association, not proof of a causal stall. All measured mean host steal fractions were zero; this does not exclude short host scheduling delays.

### PostgreSQL, Redis and generator observations

| Block | Case          | PG max connections / active | PG wait types | Redis peak ops/s | Redis evalsha P99 range µs | k6 sampled peak CPU |
| ----- | ------------- | --------------------------- | ------------- | ---------------: | -------------------------- | ------------------: |
| 1     | A-read-heavy  | 5 / 0                       | Client        |              177 | 57.087–69.119              |               2.84% |
| 1     | B-read-heavy  | 3 / 0                       | Client        |              178 | 57.087–63.231              |               3.97% |
| 1     | B-write-heavy | 2 / 0                       | Client        |              178 | 62.207–62.207              |               2.65% |
| 1     | A-write-heavy | 5 / 0                       | Client        |              180 | 62.207–63.231              |               2.86% |
| 1     | A-mixed       | 5 / 0                       | Client        |              184 | 63.231–64.255              |               3.56% |
| 1     | B-mixed       | 2 / 0                       | Client        |              177 | 63.231–64.255              |               2.31% |
| 2     | A-write-heavy | 5 / 0                       | Client        |              178 | 76.287–78.335              |               3.45% |
| 2     | B-write-heavy | 3 / 0                       | Client        |              178 | 76.287–76.287              |               4.04% |
| 2     | B-mixed       | 4 / 0                       | Client        |              178 | 75.263–75.263              |               4.07% |
| 2     | A-mixed       | 5 / 1                       | Client        |              178 | 75.263–75.263              |               4.01% |
| 2     | B-read-heavy  | 4 / 0                       | Client        |              176 | 75.263–75.263              |               3.93% |
| 2     | A-read-heavy  | 5 / 1                       | Client        |              178 | 75.263–76.287              |               4.04% |
| 3     | A-mixed       | 4 / 0                       | Client        |              179 | 41.215–44.031              |               2.42% |
| 3     | B-mixed       | 2 / 0                       | Client        |              178 | 43.007–43.007              |               2.52% |
| 3     | A-read-heavy  | 5 / 0                       | Client        |              178 | 42.239–43.007              |               2.49% |
| 3     | B-read-heavy  | 3 / 0                       | Client        |              178 | 42.239–43.007              |               2.52% |
| 3     | B-write-heavy | 2 / 0                       | Client        |              178 | 44.031–46.079              |               2.94% |
| 3     | A-write-heavy | 3 / 0                       | Client        |              178 | 47.103–50.175              |               2.56% |

These are coarse samples within each timed boundary, not continuous dependency tracing. PostgreSQL sampled rollback and temporary-byte deltas were zero. Redis reported no blocked clients, evictions or rejected connections. Its evalsha percentiles are cumulative server-side command histograms, not per-request network latency. Container CPU percentages use one CPU as 100%. k6 retained its 1 CPU / 300 MiB limit. The retained resources and boundary snapshots allow these summaries to be checked without exposing private request payloads, tokens or environment files.

Security probes rejected missing/malformed JWTs (401), missing CSRF (403) and foreign-user reads/writes (404); owner operations and persisted values passed. Separate deliberate quota probes reached both shared IP/auth and per-user ledger limits (100 accepted then 429), while another user remained authorized. These expected probe rejections are excluded from timed workload error rates. Every dataset ownership check and post-stage successful-write persistence check passed.

### Resource-sizing conclusion and proposed stress validation

A at 300m was the lowest tested CPU allocation and passed all nine measurements across the three mixes. B at 500m also passed all nine and provided meaningful observed tail-latency and throttling headroom in every paired comparison. Median paired read/write P99 reductions were 82%/82% for read-heavy, 69%/81% for write-heavy and 60%/76% for mixed. Median paired throttled-time reductions were 90%, 87% and 85%, respectively. P50 and P95 sometimes tied, so I do not describe every latency percentile as improved.

The larger allocation is 67% higher, while mean measured backend consumption was 0.132 CPU for A and 0.129 CPU for B. Individual consumption ranged from 0.099–0.176 CPU for A (33–59% of allocation) and 0.100–0.177 CPU for B (20–35%). The evidence supports additional quota available for short bursts rather than a 67% increase in actual CPU consumed. Across A, 80 requests lasted at least 100 ms; B had three. All 83 overlapped a sampled interval with increasing throttling counters. This is consistent with quota-related tail latency, but coarse interval overlap, runner variability and imperfect order balance prevent a sole-root-cause claim. The Intel 8573C block consumed more CPU and had longer tails for both configurations than the other blocks. There were no timed 429s, drops or observed generator-cap exhaustion; the dependency samples did not indicate sustained database or Redis saturation.

I propose a separately approved progressive stress experiment using B at 500m backend CPU, 384 MiB memory and 16 k6 VUs, retaining k6 at 1 CPU / 300 MiB. I would test 25, 50, 75 and 100 RPS sequentially, all three workload mixes and three runner blocks per plateau, with the same fixtures, source, 15-second warm-up, 60-second measurement, instrumentation and zero-drop/latency/error/safety gates. A fixed 16-VU cap preserves the validated generator configuration; any cap exhaustion would remain a failed measurement rather than being corrected during the run. Escalation would stop at the first failed plateau. Passing 100 RPS would establish only the highest verified tested throughput. This proposal was subsequently approved and the following sections contain the completed stress and Kubernetes measurements.

I preserved all sanitized JSON, CSV, Markdown and environment metadata beyond artifact expiration. Large request, metric and scheduler JSON files use deterministic gzip; the manifest retains original hashes and paths. No previous measurements were overwritten. This experiment covers only short 25 RPS runs on three hosted runners. It does not establish production resource minima, higher-rate capacity, long-term stability or a sole root cause for earlier failures.

## Configuration B progressive stress benchmark

I tested configuration B at 500m backend CPU, 384 MiB backend memory and 16 preallocated and maximum k6 VUs. I kept the deterministic 1,200 accounts, 120,000 transactions, 1,200 budgets and 1,200 goals, with seed 626 and anchor `2026-12-14`. Each case used fresh fixtures, a 15-second warm-up and a 60-second timed interval. I exercised 90/10 read-heavy, 10/90 write-heavy and 50/50 mixed workloads three times per plateau, subject to the existing safety stops. The source commit was `6e391b61f4ef00869e625ce227618e4a49161a0f`. All runners were standard GitHub-hosted Ubuntu 24.04, Linux x86-64.

[GitHub Actions run](https://github.com/shashwat0912/FIN-AI/actions/runs/49572508713). [Preserved sanitized evidence](evidence/linux-b-stress-49572508713/).

| Offered RPS | Job outcome | Timed passes / completed | Runner CPU               | RAM GiB | Runner image version | Artifact                                                                                        |
| ----------: | ----------- | ------------------------ | ------------------------ | ------: | -------------------- | ----------------------------------------------------------------------------------------------- |
|          25 | success     | 9 / 9                    | Intel(R) Xeon(R) 6975P-C |   15.33 | 20261129.29.1        | [25 RPS](https://github.com/shashwat0912/FIN-AI/actions/runs/49572508713/artifacts/16898501949) |
|          50 | failure     | 7 / 9                    | Intel(R) Xeon(R) 6975P-C |   15.33 | 20261129.29.1        | [50 RPS](https://github.com/shashwat0912/FIN-AI/actions/runs/49572508713/artifacts/16901000250) |
|          75 | skipped     | 0 / 0                    | —                        |       — | —                    | —                                                                                               |
|         100 | skipped     | 0 / 0                    | —                        |       — | —                    | —                                                                                               |

The highest verified tested plateau for configuration B was **25 offered RPS across all three workload mixes**.

The launch retained normal-memory preflight and swap checks, runtime CPU, memory, OOM and disk stops, and the original HTTP verification thresholds. Each case verified fixture ownership, JWT and CSRF behavior, the shared IP and per-user ledger limits, and cross-user isolation. The plateau required zero drops, at least 99% delivery, less than 1% unexpected errors, read/write P95 at most 200/300 ms and P99 at most 750 ms. I also required the warm-ups to pass these checks before escalating.

### Individual timed results

Operation latency is P50/P95/P99 in milliseconds. Successful RPS uses successful requests divided by actual k6 elapsed time. The observed and nominal counts are retained because the scheduling boundary can add an arrival. Each stage retains counts by HTTP status and verification outcome.

| RPS | Mix         | Rep | Pass  | Elapsed s | Nominal / observed | Successful RPS | Read latency | Write latency | Drops | Errors / 429 | Persisted records / mismatches |
| --: | ----------- | --: | ----- | --------: | ------------------ | -------------: | ------------ | ------------- | ----: | ------------ | ------------------------------ |
|  25 | read-heavy  |   1 | True  | 60.006761 | 1500 / 1501        |      25.013848 | 4/6/8        | 5/7/9         |     0 | 0 / 0        | 150 / 0                        |
|  25 | write-heavy |   1 | True  | 60.007181 | 1500 / 1501        |      25.013673 | 4/6/7        | 5/7/9         |     0 | 0 / 0        | 1249 / 0                       |
|  25 | mixed       |   1 | True  | 60.001023 | 1500 / 1500        |      24.999574 | 4/6/11       | 5/7/8         |     0 | 0 / 0        | 707 / 0                        |
|  25 | read-heavy  |   2 | True  | 60.008148 | 1500 / 1501        |      25.013270 | 5/7/9        | 6/8/10        |     0 | 0 / 0        | 150 / 0                        |
|  25 | write-heavy |   2 | True  | 60.006670 | 1500 / 1501        |      25.013886 | 5/7/8        | 5/7/10        |     0 | 0 / 0        | 1249 / 0                       |
|  25 | mixed       |   2 | True  | 60.008133 | 1500 / 1501        |      25.013276 | 5/7/10       | 6/8/15        |     0 | 0 / 0        | 708 / 0                        |
|  25 | read-heavy  |   3 | True  | 60.000835 | 1500 / 1500        |      24.999652 | 5/7/9        | 6/8/9         |     0 | 0 / 0        | 149 / 0                        |
|  25 | write-heavy |   3 | True  | 60.000184 | 1500 / 1500        |      24.999923 | 4/5/13       | 4/6/9         |     0 | 0 / 0        | 1248 / 0                       |
|  25 | mixed       |   3 | True  | 60.000170 | 1500 / 1500        |      24.999929 | 4/6/13       | 5/6/9         |     0 | 0 / 0        | 707 / 0                        |
|  50 | read-heavy  |   1 | True  | 60.004195 | 3000 / 3001        |      50.013170 | 4/5/23       | 5/7/42        |     0 | 0 / 0        | 300 / 0                        |
|  50 | write-heavy |   1 | True  | 60.003336 | 3000 / 3001        |      50.013886 | 4/5/40       | 4/6/38        |     0 | 0 / 0        | 2017 / 0                       |
|  50 | mixed       |   1 | True  | 60.004177 | 3000 / 3001        |      50.013185 | 4/6/13       | 5/7/33        |     0 | 0 / 0        | 1231 / 0                       |
|  50 | read-heavy  |   2 | True  | 60.003590 | 3000 / 3001        |      50.013675 | 4/6/37       | 5/7/70        |     0 | 0 / 0        | 300 / 0                        |
|  50 | write-heavy |   2 | True  | 60.000289 | 3000 / 3000        |      49.999759 | 4/6/16       | 5/6/33        |     0 | 0 / 0        | 2017 / 0                       |
|  50 | mixed       |   2 | False | 60.004952 | 3000 / 2999        |      49.979209 | 4/6/42       | 5/7/49        |     2 | 0 / 0        | 1231 / 0                       |
|  50 | read-heavy  |   3 | False | 60.005187 | 3000 / 3000        |      49.995678 | 4/6/41       | 5/7/70        |     1 | 0 / 0        | 300 / 0                        |
|  50 | write-heavy |   3 | True  | 60.005531 | 3000 / 3001        |      50.012056 | 4/6/9        | 5/7/54        |     0 | 0 / 0        | 2017 / 0                       |
|  50 | mixed       |   3 | True  | 60.004071 | 3000 / 3001        |      50.013274 | 4/6/24       | 5/7/42        |     0 | 0 / 0        | 1231 / 0                       |

### Variation across repetitions

Each range is min / median / max of completed repetitions for the same workload and rate. I include completed failures in these ranges.

| RPS | Mix         | Reps | Successful RPS                    | Read P95 ms | Read P99 ms  | Write P95 ms | Write P99 ms | Drops     |
| --: | ----------- | ---: | --------------------------------- | ----------- | ------------ | ------------ | ------------ | --------- |
|  25 | read-heavy  |    3 | 24.999652 / 25.013270 / 25.013848 | 6 / 7 / 7   | 8 / 9 / 9    | 7 / 8 / 8    | 9 / 9 / 10   | 0 / 0 / 0 |
|  25 | write-heavy |    3 | 24.999923 / 25.013673 / 25.013886 | 5 / 6 / 7   | 7 / 8 / 13   | 6 / 7 / 7    | 9 / 9 / 10   | 0 / 0 / 0 |
|  25 | mixed       |    3 | 24.999574 / 24.999929 / 25.013276 | 6 / 6 / 7   | 10 / 11 / 13 | 6 / 7 / 8    | 8 / 9 / 15   | 0 / 0 / 0 |
|  50 | read-heavy  |    3 | 49.995678 / 50.013170 / 50.013675 | 5 / 6 / 6   | 23 / 37 / 41 | 7 / 7 / 7    | 42 / 70 / 70 | 0 / 0 / 1 |
|  50 | write-heavy |    3 | 49.999759 / 50.012056 / 50.013886 | 5 / 6 / 6   | 9 / 16 / 40  | 6 / 6 / 7    | 33 / 38 / 54 | 0 / 0 / 0 |
|  50 | mixed       |    3 | 49.979209 / 50.013185 / 50.013274 | 6 / 6 / 6   | 13 / 24 / 42 | 7 / 7 / 7    | 33 / 42 / 49 | 0 / 0 / 2 |

### Resource and dependency observations

Backend CPU use is the cgroup usage delta divided by the time between snapshots. Throttled seconds are cumulative counters that can sum over runqueues. Host busy time excludes idle and I/O wait. Resource samples are coarse, and Redis evalsha percentiles are cumulative server-side statistics. The per-stage JSON retains 100 ms host scheduling samples, one-second VU gauges and reconstructed HTTP timestamps. Reconstructed occupancy estimates simultaneous HTTP requests and omits time k6 spends outside them.

| RPS | Mix and rep   | Actual CPU / quota use | Throttled periods / total | Throttled s | Backend peak MiB | Host busy / CPU PSI peak | VU sample / HTTP peak | PG peak connections / waits | Redis peak ops/s / evalsha P99 µs | k6 CPU peak |
| --: | ------------- | ---------------------- | ------------------------- | ----------: | ---------------: | ------------------------ | --------------------- | --------------------------- | --------------------------------- | ----------: |
|  25 | read-heavy 1  | 0.1154 / 23.1%         | 4 / 602                   |       0.309 |            59.98 | 7.66% / 7.85%            | 0 / 2                 | 3 / Client                  | 178 / 57.087                      |       3.02% |
|  25 | write-heavy 1 | 0.1236 / 24.7%         | 4 / 603                   |       0.260 |            58.86 | 8.00% / 8.50%            | 0 / 2                 | 2 / Client                  | 177 / 60.159                      |       3.32% |
|  25 | mixed 1       | 0.1191 / 23.8%         | 7 / 603                   |       0.441 |            62.00 | 7.79% / 9.12%            | 0 / 2                 | 2 / Client                  | 178 / 59.135                      |       2.90% |
|  25 | read-heavy 2  | 0.1233 / 24.7%         | 5 / 602                   |       0.158 |            59.38 | 8.16% / 9.11%            | 0 / 2                 | 3 / Client                  | 178 / 61.183                      |       3.49% |
|  25 | write-heavy 2 | 0.1308 / 26.2%         | 6 / 603                   |       0.290 |            59.71 | 8.31% / 9.64%            | 0 / 2                 | 2 / Client                  | 177 / 62.207                      |       2.97% |
|  25 | mixed 2       | 0.1366 / 27.3%         | 8 / 603                   |       0.514 |            59.91 | 8.80% / 8.82%            | 0 / 3                 | 3 / Client                  | 180 / 63.231                      |       3.62% |
|  25 | read-heavy 3  | 0.1284 / 25.7%         | 6 / 603                   |       0.289 |            58.99 | 8.48% / 9.16%            | 0 / 2                 | 4 / Client                  | 178 / 63.231                      |       3.37% |
|  25 | write-heavy 3 | 0.1117 / 22.3%         | 5 / 602                   |       0.567 |            58.90 | 7.40% / 9.74%            | 0 / 3                 | 2 / Client                  | 178 / 63.231                      |       2.57% |
|  25 | mixed 3       | 0.1139 / 22.8%         | 6 / 602                   |       0.310 |            59.38 | 7.52% / 8.38%            | 1 / 2                 | 3 / Client                  | 178 / 62.207                      |       2.87% |
|  50 | read-heavy 1  | 0.1939 / 38.8%         | 20 / 602                  |       1.746 |            60.41 | 10.71% / 9.50%           | 6 / 10                | 5 / Client                  | 351 / 55.039                      |       4.54% |
|  50 | write-heavy 1 | 0.2045 / 40.9%         | 26 / 603                  |       2.156 |            60.90 | 10.91% / 10.45%          | 6 / 14                | 5 / Client                  | 350 / 50.175                      |       4.60% |
|  50 | mixed 1       | 0.2194 / 43.9%         | 22 / 602                  |       1.416 |            58.85 | 11.71% / 10.90%          | 7 / 11                | 5 / Client                  | 352 / 52.223                      |       5.34% |
|  50 | read-heavy 2  | 0.1979 / 39.6%         | 24 / 602                  |       1.837 |            59.33 | 11.17% / 9.49%           | 7 / 13                | 5 / Client                  | 353 / 52.223                      |       4.68% |
|  50 | write-heavy 2 | 0.2142 / 42.8%         | 22 / 602                  |       1.667 |            59.10 | 11.20% / 10.44%          | 8 / 13                | 5 / Client                  | 352 / 52.223                      |       4.75% |
|  50 | mixed 2       | 0.2187 / 43.7%         | 29 / 602                  |       2.558 |            59.61 | 11.55% / 10.78%          | 8 / 16                | 5 / Client                  | 354 / 53.247                      |       5.10% |
|  50 | read-heavy 3  | 0.2001 / 40.0%         | 24 / 603                  |       1.723 |            59.43 | 11.36% / 9.72%           | 8 / 16                | 5 / Client                  | 353 / 53.247                      |       4.71% |
|  50 | write-heavy 3 | 0.2321 / 46.4%         | 28 / 603                  |       3.113 |            59.87 | 12.22% / 10.11%          | 8 / 14                | 5 / Client                  | 353 / 54.015                      |       5.60% |
|  50 | mixed 3       | 0.2156 / 43.1%         | 26 / 602                  |       1.989 |            59.34 | 11.43% / 12.26%          | 8 / 11                | 5 / Client                  | 352 / 54.015                      |       4.95% |

- **25 RPS runner.** Minimum available memory 14,210 MiB, minimum free disk 84.98 GiB, peak sampled host CPU 66.93%, maximum swap 0 MiB. Safety stop none. Scoped cleanup verified.
- **50 RPS runner.** Minimum available memory 14,148 MiB, minimum free disk 84.97 GiB, peak sampled host CPU 59.09%, maximum swap 0 MiB. Safety stop none. Scoped cleanup verified.

### Delivery failures and comparison at 25 RPS

The original 25 RPS stress run used 300m backend CPU and eight VUs. Its second read-heavy case delivered 24.913736 successful RPS with six dropped iterations, read/write P99 of 164/128 ms, and 6.917 cumulative throttled seconds in the sampled interval. I retain that failure. These runs used different runners and observation windows, so the comparison combines the effects of CPU quota, generator concurrency and host variability.

| Workload    | Original failed stress read/write P99 ms | A/B validation B median read/write P99 ms | New 25 RPS median read/write P99 ms | New timed passes / completed |
| ----------- | ---------------------------------------- | ----------------------------------------- | ----------------------------------- | ---------------------------- |
| read-heavy  | 164 / 128                                | 9 / 9                                     | 9 / 9                               | 3 / 3                        |
| write-heavy | —                                        | 9 / 10                                    | 8 / 9                               | 3 / 3                        |
| mixed       | —                                        | 9 / 10                                    | 11 / 9                              | 3 / 3                        |

- **25 RPS.** 13,505 successes from 13,505 observed requests and 13,500 scheduled over 540.039104 actual seconds. Error rate 0.000%. HTTP statuses 200 (13,505). Timed/warm-up drops 0/0. Peak reconstructed HTTP occupancy 3.
- **50 RPS.** 27,005 successes from 27,005 observed requests and 27,000 scheduled over 540.035327 actual seconds. Error rate 0.000%. HTTP statuses 200 (27,005). Timed/warm-up drops 3/0. Peak reconstructed HTTP occupancy 16.
  - mixed repetition 2: timed signal generator dropped iterations, warm-up signal none. Of 2 timed drop points, 2 had reconstructed HTTP occupancy at or above the 16-VU cap and 2 overlapped a sampled throttle increment.
  - read-heavy repetition 3: timed signal generator dropped iterations, warm-up signal none. Of 1 timed drop points, 1 had reconstructed HTTP occupancy at or above the 16-VU cap and 1 overlapped a sampled throttle increment.

All three missed arrivals occurred with 16 reconstructed requests in flight and a verified 16-VU maximum. This is evidence that generator concurrency limited delivery at those instants. All three also overlapped a roughly 100 ms sample interval with a backend throttling increment. The two affected cases averaged 200–219m of the 500m backend quota and accumulated 1.723–2.558 throttled seconds. Their mean host CPU was 11.36–11.55%, and k6 sampled CPU peaked at 4.71–5.10% of one CPU. These averages do not resolve short scheduling effects. The overlap supports a relationship between backend stalls and VU occupancy, without establishing what caused every stall. I made no retries or configuration changes.

All 40,510 observed timed requests returned HTTP 200 and passed response checks. I verified 16,961 final record-stage values with zero persistence mismatches. PostgreSQL showed at most five sampled connections and only Client wait events. Redis showed zero sampled evictions, blocked clients or rejected connections. k6 cgroup memory peaked at 28.05 MiB across the timed cases. Both runners recorded four logical CPUs and 88.01 GiB initial free workspace and Docker disk. The preserved environment records contain full tool versions and image identities.

I preserved the two artifacts beyond expiration. The manifest records original checksums and the large telemetry files use deterministic gzip. The original stress, soak and A/B evidence remains intact.

### Proposed Kubernetes benchmark

I propose a separately approved reliability run on a disposable kind cluster with the current Helm resource and rollout defaults. I would exercise a healthy rolling update, an intentionally unready revision, a manual rollback to the recorded healthy revision, and replacement of one benchmark pod. I would repeat each case three times and drive independent readiness and authenticated data probes through a stable Service-backed path. I would capture actual failures, longest consecutive failure streak, disruption intervals, deployment and pod readiness, controller detection time, and time to sustained application recovery. I would preserve sanitized timing and Kubernetes status evidence and clean up the run-owned cluster. Before launch I would wire the existing failed-deployment case to wait for the controller failure condition and confirm the probes remain on the same Service address before and after pod replacement.

## Hosted Kubernetes reliability benchmark

I completed **13 of 13 planned cases** in one GitHub Actions run. Job outcome **success**.

[GitHub Actions run](https://github.com/shashwat0912/FIN-AI/actions/runs/49595538744). [Sanitized workflow artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49595538744/artifacts/16911666003). [Preserved evidence](evidence/linux-kind-49595538744/).

The run used commit `353e49810766f560efd0e5f62c0a20e78ad44a1d` and a disposable, single-node kind cluster on a standard GitHub-hosted Ubuntu 24.04 runner. I preserved the Helm local defaults. The timing action starts after fixture preparation. Initial-install timing starts at Helm install, with PostgreSQL, Redis, fixtures and the probe proxy already in place.

The runner reported Intel(R) Xeon(R) 6975P-C, 4 logical CPUs, 15.33 GiB RAM, 87.87 GiB initial free disk, and image ubuntu24 20261129.29.1. Docker 28.0.4.

Tools were kind v0.27.0 go1.23.6 linux/amd64, Helm v3.17.3+ge4da497, kubectl v1.32.2 and Kubernetes server v1.32.2. The node image was `kindest/node:v1.32.2@sha256:f226345927d7e348497136874b6d207e0b32cc52154ad8323129352923a3142f`.

The observed Deployment and pod specs matched the chart. Backend requests and limits were 100m/128 MiB and 300m/384 MiB. Frontend requests and limits were 50m/64 MiB and 150m/128 MiB. Each had one replica, a RollingUpdate strategy with maxSurge 1 and maxUnavailable 0, and a 600-second progress deadline. The evidence retains dependency and proxy resources separately.

A loopback TLS proxy routed both independent probe streams through the backend Service. Each stream targeted one probe every 0.5 seconds. I retained request start timestamps, latencies, and actual intervals. Before acting on a running deployment, the probe gate required at least ten good responses per stream and no observed baseline failures. For the failed rollout I waited on the new generation’s Progressing=False / ProgressDeadlineExceeded condition. Each rollback targets the prior healthy Helm revision. Pod replacement waits for a different ready backend pod and the old pod to disappear.

Each healthy rollout produced two consecutive failures on each client stream, with about 1.0 second from first failure to recovery. Those probes recorded a transport failure (status 0), not an HTTP response. The intentionally unready deployments and manual rollbacks had no observed client failures. All three pod replacements interrupted the single-replica Service, with 23–24 consecutive failures per stream and 11.5–12.0 seconds to observed recovery. Pod replacements and initial install included both 502 and transport failures.

A failed revision can start a container without ever becoming Ready. The per-case summary omitted those startup times. I derived 0, 1 and 1 seconds from the first running timestamp in each unready pod’s retained snapshots. Kubernetes pod timestamps are recorded to the second, so a reported 0.000 means creation and startup were recorded in the same second. Rollback reused the serving pod, so there is no new container startup to measure.

### Individual cases

Times are seconds from the action to observed readiness or controller failure. Startup is seconds from pod creation to container start. Request counts below start at the action. Disruption is the interval from first to last failed probe, with recovery measured from first failure to the first of three consecutive successful probes after the last failure.

| Case                | Ready / controller failure s | Backend startup s | Readiness passed / total | Authenticated passed / total | Longest failed streak ready/auth | Recovery from failure ready/auth s |
| ------------------- | ---------------------------- | ----------------- | ------------------------ | ---------------------------- | -------------------------------- | ---------------------------------- |
| initial-install     | 12.795 / —                   | 0.000             | 21 / 45                  | 21 / 45                      | 24 / 24                          | 12.000 / 12.000                    |
| healthy-rolling-1   | 13.078 / —                   | 0.000             | 45 / 47                  | 45 / 47                      | 2 / 2                            | 1.001 / 1.000                      |
| failed-deployment-1 | — / 600.979                  | 0.000             | 1223 / 1223              | 1223 / 1223                  | 0 / 0                            | — / —                              |
| manual-rollback-1   | 0.238 / —                    | —                 | 21 / 21                  | 21 / 21                      | 0 / 0                            | — / —                              |
| pod-replacement-1   | 12.692 / —                   | 1.000             | 22 / 46                  | 22 / 46                      | 24 / 24                          | 12.000 / 12.000                    |
| healthy-rolling-2   | 13.183 / —                   | 0.000             | 45 / 47                  | 45 / 47                      | 2 / 2                            | 1.000 / 1.000                      |
| failed-deployment-2 | — / 601.778                  | 1.000             | 1224 / 1224              | 1224 / 1224                  | 0 / 0                            | — / —                              |
| manual-rollback-2   | 0.246 / —                    | —                 | 21 / 21                  | 21 / 21                      | 0 / 0                            | — / —                              |
| pod-replacement-2   | 12.805 / —                   | 1.000             | 23 / 46                  | 23 / 46                      | 23 / 23                          | 11.500 / 11.500                    |
| healthy-rolling-3   | 14.373 / —                   | 0.000             | 47 / 49                  | 47 / 49                      | 2 / 2                            | 1.000 / 1.000                      |
| failed-deployment-3 | — / 600.703                  | 1.000             | 1222 / 1222              | 1222 / 1222                  | 0 / 0                            | — / —                              |
| manual-rollback-3   | 0.268 / —                    | —                 | 21 / 21                  | 21 / 21                      | 0 / 0                            | — / —                              |
| pod-replacement-3   | 11.739 / —                   | 0.000             | 21 / 44                  | 21 / 44                      | 23 / 23                          | 11.500 / 11.500                    |

### Min, median and max

| Case type         | Metric                                         | Min / median / max          |
| ----------------- | ---------------------------------------------- | --------------------------- |
| initial-install   | Action to readiness (s)                        | 12.795 / 12.795 / 12.795    |
| initial-install   | Command return (s)                             | 0.264 / 0.264 / 0.264       |
| initial-install   | backend startup (s)                            | 0.000 / 0.000 / 0.000       |
| initial-install   | backend pod readiness (s)                      | 12.000 / 12.000 / 12.000    |
| initial-install   | frontend startup (s)                           | 0.000 / 0.000 / 0.000       |
| initial-install   | frontend pod readiness (s)                     | 2.000 / 2.000 / 2.000       |
| initial-install   | readyz success (%)                             | 46.67 / 46.67 / 46.67       |
| initial-install   | readyz failed requests                         | 24 / 24 / 24                |
| initial-install   | readyz longest failed streak                   | 24 / 24 / 24                |
| initial-install   | readyz action to client recovery (s)           | 12.499 / 12.499 / 12.499    |
| initial-install   | readyz first failure to recovery (s)           | 12.000 / 12.000 / 12.000    |
| initial-install   | readyz first-to-last failed probe (s)          | 11.500 / 11.500 / 11.500    |
| initial-install   | authenticated success (%)                      | 46.67 / 46.67 / 46.67       |
| initial-install   | authenticated failed requests                  | 24 / 24 / 24                |
| initial-install   | authenticated longest failed streak            | 24 / 24 / 24                |
| initial-install   | authenticated action to client recovery (s)    | 12.499 / 12.499 / 12.499    |
| initial-install   | authenticated first failure to recovery (s)    | 12.000 / 12.000 / 12.000    |
| initial-install   | authenticated first-to-last failed probe (s)   | 11.500 / 11.500 / 11.500    |
| healthy-rolling   | Action to readiness (s)                        | 13.078 / 13.183 / 14.373    |
| healthy-rolling   | Command return (s)                             | 0.482 / 0.489 / 0.495       |
| healthy-rolling   | backend startup (s)                            | 0.000 / 0.000 / 0.000       |
| healthy-rolling   | backend pod readiness (s)                      | 12.000 / 12.000 / 13.000    |
| healthy-rolling   | frontend startup (s)                           | 1.000 / 1.000 / 1.000       |
| healthy-rolling   | frontend pod readiness (s)                     | 12.000 / 12.000 / 12.000    |
| healthy-rolling   | readyz success (%)                             | 95.74 / 95.74 / 95.92       |
| healthy-rolling   | readyz failed requests                         | 2 / 2 / 2                   |
| healthy-rolling   | readyz longest failed streak                   | 2 / 2 / 2                   |
| healthy-rolling   | readyz action to client recovery (s)           | 13.500 / 14.000 / 15.000    |
| healthy-rolling   | readyz first failure to recovery (s)           | 1.000 / 1.000 / 1.001       |
| healthy-rolling   | readyz first-to-last failed probe (s)          | 0.500 / 0.500 / 0.500       |
| healthy-rolling   | readyz surrounding-success interval (s)        | 1.500 / 1.500 / 1.501       |
| healthy-rolling   | authenticated success (%)                      | 95.74 / 95.74 / 95.92       |
| healthy-rolling   | authenticated failed requests                  | 2 / 2 / 2                   |
| healthy-rolling   | authenticated longest failed streak            | 2 / 2 / 2                   |
| healthy-rolling   | authenticated action to client recovery (s)    | 13.500 / 14.000 / 15.000    |
| healthy-rolling   | authenticated first failure to recovery (s)    | 1.000 / 1.000 / 1.000       |
| healthy-rolling   | authenticated first-to-last failed probe (s)   | 0.500 / 0.500 / 0.500       |
| healthy-rolling   | authenticated surrounding-success interval (s) | 1.500 / 1.500 / 1.500       |
| failed-deployment | Controller failure detection (s)               | 600.703 / 600.979 / 601.778 |
| failed-deployment | Command return (s)                             | 0.472 / 0.476 / 0.481       |
| failed-deployment | backend startup (s)                            | 0.000 / 1.000 / 1.000       |
| failed-deployment | readyz success (%)                             | 100.00 / 100.00 / 100.00    |
| failed-deployment | readyz failed requests                         | 0 / 0 / 0                   |
| failed-deployment | readyz longest failed streak                   | 0 / 0 / 0                   |
| failed-deployment | authenticated success (%)                      | 100.00 / 100.00 / 100.00    |
| failed-deployment | authenticated failed requests                  | 0 / 0 / 0                   |
| failed-deployment | authenticated longest failed streak            | 0 / 0 / 0                   |
| manual-rollback   | Action to readiness (s)                        | 0.238 / 0.246 / 0.268       |
| manual-rollback   | Command return (s)                             | 0.155 / 0.163 / 0.179       |
| manual-rollback   | readyz success (%)                             | 100.00 / 100.00 / 100.00    |
| manual-rollback   | readyz failed requests                         | 0 / 0 / 0                   |
| manual-rollback   | readyz longest failed streak                   | 0 / 0 / 0                   |
| manual-rollback   | authenticated success (%)                      | 100.00 / 100.00 / 100.00    |
| manual-rollback   | authenticated failed requests                  | 0 / 0 / 0                   |
| manual-rollback   | authenticated longest failed streak            | 0 / 0 / 0                   |
| pod-replacement   | Action to readiness (s)                        | 11.739 / 12.692 / 12.805    |
| pod-replacement   | Command return (s)                             | 0.042 / 0.043 / 0.045       |
| pod-replacement   | backend startup (s)                            | 0.000 / 1.000 / 1.000       |
| pod-replacement   | backend pod readiness (s)                      | 11.000 / 12.000 / 13.000    |
| pod-replacement   | readyz success (%)                             | 47.73 / 47.83 / 50.00       |
| pod-replacement   | readyz failed requests                         | 23 / 23 / 24                |
| pod-replacement   | readyz longest failed streak                   | 23 / 23 / 24                |
| pod-replacement   | readyz action to client recovery (s)           | 12.000 / 12.000 / 12.500    |
| pod-replacement   | readyz first failure to recovery (s)           | 11.500 / 11.500 / 12.000    |
| pod-replacement   | readyz first-to-last failed probe (s)          | 11.000 / 11.000 / 11.500    |
| pod-replacement   | readyz surrounding-success interval (s)        | 12.000 / 12.000 / 12.500    |
| pod-replacement   | authenticated success (%)                      | 47.73 / 47.83 / 50.00       |
| pod-replacement   | authenticated failed requests                  | 23 / 23 / 24                |
| pod-replacement   | authenticated longest failed streak            | 23 / 23 / 24                |
| pod-replacement   | authenticated action to client recovery (s)    | 12.000 / 12.000 / 12.500    |
| pod-replacement   | authenticated first failure to recovery (s)    | 11.500 / 11.500 / 12.000    |
| pod-replacement   | authenticated first-to-last failed probe (s)   | 11.000 / 11.000 / 11.500    |
| pod-replacement   | authenticated surrounding-success interval (s) | 12.000 / 12.000 / 12.500    |

### Probe timing and cleanup

- readyz observed request start intervals were 0.498 / 0.500 / 0.502 seconds (min / median / max).
- authenticated observed request start intervals were 0.497 / 0.500 / 0.503 seconds (min / median / max).

A zero failure count means the sampled probes observed no disruption. The sampling interval and this single-run, single-node setup limit what can be inferred about continuous availability.

The safety monitor recorded 344 samples. Minimum available memory 13,181 MiB, minimum free disk 79.32 GiB, maximum swap 0 MiB, and peak sampled host CPU 77.24%. Safety stop none recorded.
Cluster and image cleanup verified. Run-owned node volumes remaining 0. The retained events contain resource names, reasons and timestamps with free-text messages omitted. No kubeconfig or private logs are in the artifact.

## Hosted container resource benchmark

I completed one container benchmark launch with job outcome **success**. Each service used the existing 30-second idle period, 15-second warm-up and 60-second measurement. Backend requests used the deterministic 1,200-account and 120,000-transaction fixture. Frontend requests fetched the built JavaScript asset. Agent requests used the synthetic healthy incident with simulation data, mocked LLM dependencies and write actions disabled.

[Workflow run](https://github.com/shashwat0912/FIN-AI/actions/runs/49608082417). [Sanitized artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49608082417/artifacts/16913118913). [Preserved evidence](evidence/linux-containers-49608082417/).

The standard Ubuntu 24.04 Linux x86-64 runner reported AMD EPYC 7763 64-Core Processor, 4 logical CPUs, 15.61 GiB RAM and 84.80 GiB initial free disk. Runner image ubuntu24 20261129.29.1, Docker 28.0.4, Compose 2.38.2, Python 3.12.3. Source commit `82b724a20bb159b55d55e4e4213081dd63709d26`. Image preparation preceded measurement.

| Service  | Image size MiB | Compressed layers MiB                    | Image ID                                                                  | Runtime                      |
| -------- | -------------: | ---------------------------------------- | ------------------------------------------------------------------------- | ---------------------------- |
| backend  |         790.26 | compressed layer descriptors unavailable | `sha256:fc4898dd9eca9af7233559743a3cc3a196e22936ddb274fe9cf6239050940c67` | v22.24.0                     |
| frontend |          67.81 | compressed layer descriptors unavailable | `sha256:4ce90ef740f113999388a3ffd2ed041638fef0ec834437842a69358db9ce1c3e` | nginx version: nginx/1.31.11 |
| agent    |         321.28 | compressed layer descriptors unavailable | `sha256:a2619d615605d8604bbfd1de74deefbab7150ce541c007ecd8fb9f7a983c9601` | Python 3.12.13               |

Image size uses Docker inspect. Compressed layers are summed only when the saved OCI descriptors identify gzip or zstd layers. Docker archives with uncompressed layer descriptors leave that value unavailable.

| Service / rep | CPU / memory limit | Startup command / engine to readiness ms | Idle CPU % / memory MiB | Loaded CPU % / memory MiB | Actual successful RPS | Errors / drops | CPU µs per success | Throttled periods / µs | Peak cgroup MiB |
| ------------- | ------------------ | ---------------------------------------- | ----------------------- | ------------------------- | --------------------: | -------------- | -----------------: | ---------------------- | --------------: |
| backend 1     | 0.3 / 384 MiB      | 3364 / 3243                              | 0.00 / 38.78            | 9.51 / 48.60              |             15.015367 | 0 / 0          |             7195.2 | 34 / 2461740           |           59.28 |
| backend 2     | 0.3 / 384 MiB      | 3336 / 3198                              | 0.00 / 39.24            | 9.59 / 48.76              |             15.015259 | 0 / 0          |             6971.5 | 34 / 2602977           |           59.42 |
| backend 3     | 0.3 / 384 MiB      | 3076 / 2946                              | 0.00 / 38.07            | 9.48 / 48.22              |             15.015414 | 0 / 0          |             7183.7 | 36 / 4825802           |           59.01 |
| frontend 1    | 0.15 / 128 MiB     | 641 / 532                                | 0.00 / 4.78             | 0.79 / 5.33               |             20.015204 | 0 / 0          |              490.1 | 5 / 364663             |            9.77 |
| frontend 2    | 0.15 / 128 MiB     | 633 / 527                                | 0.00 / 4.72             | 0.77 / 5.38               |             20.015219 | 0 / 0          |              484.2 | 5 / 291021             |            9.86 |
| frontend 3    | 0.15 / 128 MiB     | 660 / 535                                | 0.00 / 4.73             | 0.82 / 5.34               |             19.999647 | 0 / 0          |              485.6 | 5 / 312713             |            9.61 |
| agent 1       | 0.5 / 512 MiB      | 5679 / 5567                              | 0.12 / 93.98            | 10.42 / 106.20            |              1.999964 | 0 / 0          |            60840.5 | 32 / 2066189           |          119.75 |
| agent 2       | 0.5 / 512 MiB      | 5465 / 5360                              | 0.12 / 93.83            | 10.27 / 106.30            |              2.013316 | 0 / 0          |            59709.8 | 97 / 3354132           |          119.31 |
| agent 3       | 0.5 / 512 MiB      | 5680 / 5573                              | 0.12 / 93.83            | 10.16 / 105.50            |              2.014928 | 0 / 0          |            59204.4 | 79 / 1541753           |          119.31 |

CPU percentages are Docker stats samples, with one CPU equal to 100%. The table reports median idle and loaded samples. CPU time per success uses the measured service cgroup usage delta and excludes its dependencies. The cgroup snapshot interval includes measurement transport and persistence verification. Peak cgroup memory covers container lifetime, including warm-up. Startup includes the Compose start command and the first successful application probe. The frontend also needs a running backend to resolve its shipped upstream configuration.

| Service  | Startup ms min / median / max | Idle memory MiB       | Loaded memory MiB        | Actual successful RPS             | CPU µs per success          |
| -------- | ----------------------------- | --------------------- | ------------------------ | --------------------------------- | --------------------------- |
| backend  | 2946 / 3198 / 3243            | 38.07 / 38.78 / 39.24 | 48.22 / 48.60 / 48.76    | 15.015259 / 15.015367 / 15.015414 | 6971.5 / 7183.7 / 7195.2    |
| frontend | 527 / 532 / 535               | 4.72 / 4.73 / 4.78    | 5.33 / 5.34 / 5.38       | 19.999647 / 20.015204 / 20.015219 | 484.2 / 485.6 / 490.1       |
| agent    | 5360 / 5567 / 5573            | 93.83 / 93.83 / 93.98 | 105.50 / 106.20 / 106.30 | 1.999964 / 2.013316 / 2.014928    | 59204.4 / 59709.8 / 60840.5 |

I retained 9 complete measurements. Cleanup verified. Safety stop none recorded.
Minimum available memory 13,908 MiB, minimum free disk 81.03 GiB, peak sampled host CPU 72.25%, and peak swap 0 MiB.

The agent results cover mock investigation behavior, and the frontend workload covers a repeated static asset. The small fixed request rates and coarse resource samples leave higher-load sizing unmeasured. The evidence retains image identities, software versions, all result counts and container resource counters.

## Two-replica Kubernetes availability attempt

I launched the approved two-replica experiment once at source commit `050a2ab946ae730ab692b2f8518ea538c5558021`. It stopped during initial-install observation with a TypeError. Zero healthy rollouts, failed deployments, rollbacks or pod replacements completed. There are no two-replica availability results to compare against the original single-replica run.

[Workflow run](https://github.com/shashwat0912/FIN-AI/actions/runs/49616097076). [Sanitized artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49616097076/artifacts/16915733228). [Preserved evidence](evidence/linux-kind-two-49616097076/).

The temporary overlay set only backend.replicas to two. Offline Helm rendering confirmed that every other rendered setting matched the single-replica configuration. I retained the pinned kind, Kubernetes and Helm versions, independent probe streams, 0.5-second target intervals and healthy pre-action gates. The instrumentation added EndpointSlice snapshots and resource/security/probe configuration fields.

The environment recorded the last phase as initial-install and failure type TypeError. The initial-install case recorded its action timestamp, but its object snapshot list was empty. I reproduced a TypeError offline when an EndpointSlice contains null endpoints. The parser now records an empty list for that valid state, with a regression check. The sanitized artifact lacks the private exception traceback, so the exact hosted exception location remains unconfirmed. I retained the failed attempt and did not retry.

The runner reported an Intel Xeon 6975P-C, four logical CPUs, 15.33 GiB RAM, 87.87 GiB initial free disk and image ubuntu24 20261129.29.1. It used kind v0.27.0, Kubernetes v1.32.2 and Helm v3.17.3. The safety monitor recorded 25 samples with at least 13,106 MiB available memory, at least 80.07 GiB free disk, zero swap and no safety stop. Cluster and image cleanup passed, with zero remaining run-owned node volumes.

The original single-replica results remain the measured comparison baseline. Healthy rollouts had two consecutive failures per probe stream, and pod replacements had 23–24. Two-replica effects on failed requests, EndpointSlice transitions and recovery remain unmeasured. The subsequently approved fresh execution is recorded in the following section.

## Two-replica Kubernetes availability benchmark

I completed **all twelve disruption measurements plus initial installation** in one GitHub Actions run. Job outcome **success**.

[GitHub Actions run](https://github.com/shashwat0912/FIN-AI/actions/runs/49653593333). [Sanitized workflow artifact](https://github.com/shashwat0912/FIN-AI/actions/runs/49653593333/artifacts/16935782911). [Preserved evidence](evidence/linux-kind-two-49653593333/).

The run used commit `194b364a3deac1592b7d0ab55dc78541b0eadf21` and a disposable, single-node kind cluster on a standard GitHub-hosted Ubuntu 24.04 runner. I used a temporary overlay for two backend replicas and retained the per-pod Helm local settings. The timing action starts after fixture preparation. Initial-install timing starts at Helm install, with PostgreSQL, Redis, fixtures and the probe proxy already in place.

The runner reported AMD EPYC 9V45 96-Core Processor, 4 logical CPUs, 15.61 GiB RAM, 84.67 GiB initial free disk, and image ubuntu24 20261129.29.1. Docker 28.0.4.

Tools were kind v0.27.0 go1.23.6 linux/amd64, Helm v3.17.3+ge4da497, kubectl v1.32.2 and Kubernetes server v1.32.2. The node image was `kindest/node:v1.32.2@sha256:f226345927d7e348497136874b6d207e0b32cc52154ad8323129352923a3142f`.

The observed Deployment and pod specs matched the chart. Backend requests and limits were 100m/128 MiB and 300m/384 MiB. Frontend requests and limits were 50m/64 MiB and 150m/128 MiB. The backend had two replicas and the frontend had one, each with a RollingUpdate strategy with maxSurge 1 and maxUnavailable 0, and a 600-second progress deadline. The evidence retains dependency and proxy resources separately.

A loopback TLS proxy routed both independent probe streams through the backend Service. Each stream targeted one probe every 0.5 seconds. I retained request start timestamps, latencies, and actual intervals. Before acting on a running deployment, the probe gate required at least ten good responses per stream and no observed baseline failures. For the failed rollout I waited on the new generation’s Progressing=False / ProgressDeadlineExceeded condition. Each rollback targets the prior healthy Helm revision. Pod replacement waits for a different ready backend pod and the old pod to disappear.

A failed revision can start a container without ever becoming Ready. I derive startup times for unready pods from their retained running timestamps when the case summary lacks them. Kubernetes pod timestamps are recorded to the second, so a reported 0.000 means creation and startup were recorded in the same second. Rollback reused the serving pod, so there is no new container startup to measure.

### Individual cases

Times are seconds from the action to observed readiness or controller failure. Startup is seconds from pod creation to container start. Request counts below start at the action. Disruption is the interval from first to last failed probe, with recovery measured from first failure to the first of three consecutive successful probes after the last failure.

| Case                | Ready / controller failure s | Backend startup s | Readiness passed / total | Authenticated passed / total | Longest failed streak ready/auth | Recovery from failure ready/auth s |
| ------------------- | ---------------------------- | ----------------- | ------------------------ | ---------------------------- | -------------------------------- | ---------------------------------- |
| initial-install     | 14.222 / —                   | 1.000, 0.000      | 23 / 49                  | 23 / 49                      | 26 / 26                          | 13.000 / 13.000                    |
| healthy-rolling-1   | 25.262 / —                   | 0.000, 0.000      | 71 / 71                  | 71 / 71                      | 0 / 0                            | — / —                              |
| failed-deployment-1 | — / 601.501                  | 1.000             | 1224 / 1224              | 1224 / 1224                  | 0 / 0                            | — / —                              |
| manual-rollback-1   | 0.330 / —                    | —                 | 21 / 21                  | 21 / 21                      | 0 / 0                            | — / —                              |
| pod-replacement-1   | 12.683 / —                   | 0.000             | 45 / 45                  | 45 / 45                      | 0 / 0                            | — / —                              |
| healthy-rolling-2   | 25.657 / —                   | 0.000, 0.000      | 72 / 72                  | 72 / 72                      | 0 / 0                            | — / —                              |
| failed-deployment-2 | — / 602.270                  | 0.000             | 1225 / 1225              | 1225 / 1225                  | 0 / 0                            | — / —                              |
| manual-rollback-2   | 0.373 / —                    | —                 | 21 / 21                  | 21 / 21                      | 0 / 0                            | — / —                              |
| pod-replacement-2   | 12.883 / —                   | 0.000             | 46 / 46                  | 46 / 46                      | 0 / 0                            | — / —                              |
| healthy-rolling-3   | 25.189 / —                   | 0.000, 1.000      | 69 / 71                  | 70 / 71                      | 2 / 1                            | 0.997 / 0.500                      |
| failed-deployment-3 | — / 600.834                  | 1.000             | 1222 / 1222              | 1222 / 1222                  | 0 / 0                            | — / —                              |
| manual-rollback-3   | 0.364 / —                    | —                 | 21 / 21                  | 21 / 21                      | 0 / 0                            | — / —                              |
| pod-replacement-3   | 13.061 / —                   | 0.000             | 47 / 47                  | 47 / 47                      | 0 / 0                            | — / —                              |

### Min, median and max

| Case type         | Metric                                         | Min / median / max          |
| ----------------- | ---------------------------------------------- | --------------------------- |
| initial-install   | Action to readiness (s)                        | 14.222 / 14.222 / 14.222    |
| initial-install   | Command return (s)                             | 0.318 / 0.318 / 0.318       |
| initial-install   | backend startup (s)                            | 0.000 / 0.500 / 1.000       |
| initial-install   | backend pod readiness (s)                      | 13.000 / 13.000 / 13.000    |
| initial-install   | frontend startup (s)                           | 1.000 / 1.000 / 1.000       |
| initial-install   | frontend pod readiness (s)                     | 12.000 / 12.000 / 12.000    |
| initial-install   | readyz success (%)                             | 46.94 / 46.94 / 46.94       |
| initial-install   | readyz failed requests                         | 26 / 26 / 26                |
| initial-install   | readyz longest failed streak                   | 26 / 26 / 26                |
| initial-install   | readyz action to client recovery (s)           | 13.000 / 13.000 / 13.000    |
| initial-install   | readyz first failure to recovery (s)           | 13.000 / 13.000 / 13.000    |
| initial-install   | readyz first-to-last failed probe (s)          | 12.500 / 12.500 / 12.500    |
| initial-install   | authenticated success (%)                      | 46.94 / 46.94 / 46.94       |
| initial-install   | authenticated failed requests                  | 26 / 26 / 26                |
| initial-install   | authenticated longest failed streak            | 26 / 26 / 26                |
| initial-install   | authenticated action to client recovery (s)    | 13.000 / 13.000 / 13.000    |
| initial-install   | authenticated first failure to recovery (s)    | 13.000 / 13.000 / 13.000    |
| initial-install   | authenticated first-to-last failed probe (s)   | 12.500 / 12.500 / 12.500    |
| healthy-rolling   | Action to readiness (s)                        | 25.189 / 25.262 / 25.657    |
| healthy-rolling   | Command return (s)                             | 0.577 / 0.580 / 0.659       |
| healthy-rolling   | backend startup (s)                            | 0.000 / 0.000 / 1.000       |
| healthy-rolling   | backend pod readiness (s)                      | 11.000 / 12.000 / 12.000    |
| healthy-rolling   | frontend startup (s)                           | 1.000 / 1.000 / 1.000       |
| healthy-rolling   | frontend pod readiness (s)                     | 3.000 / 3.000 / 11.000      |
| healthy-rolling   | readyz success (%)                             | 97.18 / 100.00 / 100.00     |
| healthy-rolling   | readyz failed requests                         | 0 / 0 / 2                   |
| healthy-rolling   | readyz longest failed streak                   | 0 / 0 / 2                   |
| healthy-rolling   | readyz action to client recovery (s)           | 13.500 / 13.500 / 13.500    |
| healthy-rolling   | readyz first failure to recovery (s)           | 0.997 / 0.997 / 0.997       |
| healthy-rolling   | readyz first-to-last failed probe (s)          | 0.497 / 0.497 / 0.497       |
| healthy-rolling   | readyz surrounding-success interval (s)        | 1.500 / 1.500 / 1.500       |
| healthy-rolling   | authenticated success (%)                      | 98.59 / 100.00 / 100.00     |
| healthy-rolling   | authenticated failed requests                  | 0 / 0 / 1                   |
| healthy-rolling   | authenticated longest failed streak            | 0 / 0 / 1                   |
| healthy-rolling   | authenticated action to client recovery (s)    | 13.500 / 13.500 / 13.500    |
| healthy-rolling   | authenticated first failure to recovery (s)    | 0.500 / 0.500 / 0.500       |
| healthy-rolling   | authenticated first-to-last failed probe (s)   | 0.000 / 0.000 / 0.000       |
| healthy-rolling   | authenticated surrounding-success interval (s) | 0.997 / 0.997 / 0.997       |
| failed-deployment | Controller failure detection (s)               | 600.834 / 601.501 / 602.270 |
| failed-deployment | Command return (s)                             | 0.557 / 0.603 / 0.629       |
| failed-deployment | backend startup (s)                            | 0.000 / 1.000 / 1.000       |
| failed-deployment | readyz success (%)                             | 100.00 / 100.00 / 100.00    |
| failed-deployment | readyz failed requests                         | 0 / 0 / 0                   |
| failed-deployment | readyz longest failed streak                   | 0 / 0 / 0                   |
| failed-deployment | authenticated success (%)                      | 100.00 / 100.00 / 100.00    |
| failed-deployment | authenticated failed requests                  | 0 / 0 / 0                   |
| failed-deployment | authenticated longest failed streak            | 0 / 0 / 0                   |
| manual-rollback   | Action to readiness (s)                        | 0.330 / 0.364 / 0.373       |
| manual-rollback   | Command return (s)                             | 0.176 / 0.186 / 0.202       |
| manual-rollback   | readyz success (%)                             | 100.00 / 100.00 / 100.00    |
| manual-rollback   | readyz failed requests                         | 0 / 0 / 0                   |
| manual-rollback   | readyz longest failed streak                   | 0 / 0 / 0                   |
| manual-rollback   | authenticated success (%)                      | 100.00 / 100.00 / 100.00    |
| manual-rollback   | authenticated failed requests                  | 0 / 0 / 0                   |
| manual-rollback   | authenticated longest failed streak            | 0 / 0 / 0                   |
| pod-replacement   | Action to readiness (s)                        | 12.683 / 12.883 / 13.061    |
| pod-replacement   | Command return (s)                             | 0.057 / 0.058 / 0.059       |
| pod-replacement   | backend startup (s)                            | 0.000 / 0.000 / 0.000       |
| pod-replacement   | backend pod readiness (s)                      | 12.000 / 12.000 / 12.000    |
| pod-replacement   | readyz success (%)                             | 100.00 / 100.00 / 100.00    |
| pod-replacement   | readyz failed requests                         | 0 / 0 / 0                   |
| pod-replacement   | readyz longest failed streak                   | 0 / 0 / 0                   |
| pod-replacement   | authenticated success (%)                      | 100.00 / 100.00 / 100.00    |
| pod-replacement   | authenticated failed requests                  | 0 / 0 / 0                   |
| pod-replacement   | authenticated longest failed streak            | 0 / 0 / 0                   |

### Comparison with the single-replica run

| Case              | Single-replica median readiness / controller detection s | Two-replica median readiness / controller detection s | Single failed probes ready/auth | Two failed probes ready/auth |
| ----------------- | -------------------------------------------------------- | ----------------------------------------------------- | ------------------------------- | ---------------------------- |
| healthy-rolling   | 13.183                                                   | 25.262                                                | 6 / 6                           | 2 / 1                        |
| failed-deployment | 600.979                                                  | 601.501                                               | 0 / 0                           | 0 / 0                        |
| manual-rollback   | 0.246                                                    | 0.364                                                 | 0 / 0                           | 0 / 0                        |
| pod-replacement   | 12.692                                                   | 12.883                                                | 70 / 70                         | 0 / 0                        |

These experiments ran on separate hosted runners. The replica count is the only Helm manifest difference, and the source, support images and software versions remain recorded for cross-run comparison. This single-node experiment measures application-pod disruption while the node stays available.

### EndpointSlice observations

Across every sampled rolling-update, failed-deployment and rollback snapshot, two backend endpoints were marked ready. During each pod replacement, the sampled ready count fell from two to one and returned to two. EndpointSlice resource versions changed four times during each rolling update and twice during each replacement. The full snapshots retain endpoint pod identities, addresses, ready/serving/terminating conditions and resource versions.

The third rolling update still recorded one readiness HTTP 502, one readiness transport failure and one authenticated transport failure. Its longest readiness failure streak was two probes, with 0.997 seconds from first failure to observed recovery. Authenticated recovery was 0.500 seconds. The snapshots continued to show two ready endpoints, but their roughly one-second observation cadence cannot resolve every proxy or endpoint transition. This evidence does not establish the cause of that brief interruption.

The failed first two-replica attempt remains preserved separately. The fresh run used the approved null-handling corrections and sanitized exception-location recorder. The original independent probes, pre-action gates, timeout, pinned tooling and safety thresholds were retained.

### Probe timing and cleanup

- readyz observed request start intervals were 0.497 / 0.500 / 0.503 seconds (min / median / max).
- authenticated observed request start intervals were 0.497 / 0.500 / 0.503 seconds (min / median / max).

A zero failure count means the sampled probes observed no disruption. The sampling interval and this single-run, single-node setup limit what can be inferred about continuous availability.

The safety monitor recorded 359 samples. Minimum available memory 13,643 MiB, minimum free disk 76.11 GiB, maximum swap 0 MiB, and peak sampled host CPU 93.45%. Safety stop none recorded.
Cluster and image cleanup verified. Run-owned node volumes remaining 0. The retained events contain resource names, reasons and timestamps with free-text messages omitted. No kubeconfig or private logs are in the artifact.

## Historical GitHub Actions

| Workflow cohort       | Successful main pushes | Wall P50 | Wall P95 | Job queue evidence                             |
| --------------------- | ---------------------: | -------: | -------: | ---------------------------------------------- |
| CI, six jobs          |                      9 |    7m29s |    8m58s | Run-start queue field 0s, first job wait 2–3s  |
| CI, earlier four jobs |                      6 |  5m19.5s |    7m20s | Run-start queue field 0s, first job wait 2–3s  |
| Agent Platform        |                      8 |  2m20.5s |    3m18s | Run-start queue field 0s, first job wait 2–3s  |
| Terraform             |                     10 |      56s |    1m28s | Run-start queue field 0s, first job wait 2–10s |

The nine-run CI cohort has the current six-job dependency graph. Two runs predate the Advisor lint and evaluation steps. The earlier cohort excludes Security and Browser smoke, so it has its own timing distribution. Agent Platform has eight usable successful main-push runs. Its earliest run used a Docker cache configuration that was subsequently replaced by `no-cache: true`.

In the six-job cohort, Docker Build controlled the publish gate in seven runs, and Browser smoke controlled it in two. Median job durations were 76s for Frontend, 113s for Backend, 27s for Security, 127s for Browser smoke, 271s for Docker Build and 53s for ECR Publish. The median sum of the two Docker image build steps was 217s. The median sum of the two ECR build-and-push steps was 31s. The exports retain dependency installation, test, scan, image build, and publish step timings and the critical path for each run.

The two December 11 CI runs had matching lockfiles and workflow revisions. GitHub logs confirm npm cache misses in the earlier run and exact restores in the later run. Frontend install fell from 6s to 3s, and backend install fell from 11s to 5s. The Docker build logged 2 versus 31 cached steps. The publish jobs both logged 33 cached steps, while their total job time differed by 51s. The historical evidence supports reporting cache reuse alongside other run differences. GitHub no longer serves the logs for the six earlier runs.

I would start by checking whether the publishing job can promote the images already built and scanned, while preserving scan gates and provenance. Browser installation and the separate npm install in Browser smoke are the next candidates. These changes need their own before-and-after measurements.

Reproduction commands are in the [benchmark README](../../benchmarks/README.md). Evidence includes the [CI timings and cache data](raw/ci/history.json), [CI workflow CSV](raw/ci/workflows.csv), [Agent Platform data](raw/ci/agent/history.json), and [Terraform data](raw/ci/terraform/history.json).
