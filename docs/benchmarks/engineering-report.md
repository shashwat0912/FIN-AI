# FIN-AI engineering benchmark report

I measured API performance, resource limits and Kubernetes reliability on standard Ubuntu 24.04 GitHub-hosted Linux x86-64 runners. I used disposable services and synthetic fixtures. The [measurement report](results.md) and [preserved evidence](evidence-guide.md) contain the individual repetitions, runner metadata, failed results and timing limitations.

## API performance and sustained load

With 1,200 synthetic accounts and 120,000 transactions, all nine baseline measurements at 2 RPS and all nine load measurements at 15 RPS passed. Load measurements lasted 180 seconds each. Median successful throughput was about 15.005 RPS across read-heavy, write-heavy and mixed workloads. All 24,307 observed load requests returned correct responses, and 9,866 final write checks matched.

The original stress experiment passed 10 RPS across all workloads, then stopped at 25 RPS after six dropped arrivals in a read-heavy repetition using 300m backend CPU and eight VUs. The approved soak ran at 7 RPS for 15 minutes per measurement across three workloads and three repetitions. All nine soak measurements passed with no timed response errors, drops or persistence mismatches.

The final configuration B stress run used 500m backend CPU, 384 MiB memory and 16 VUs. All nine 25 RPS measurements passed. At 50 RPS, seven passed and two failed on three dropped arrivals in total. The 75 and 100 RPS plateaus were skipped. The highest verified tested plateau for configuration B across all workloads was 25 offered RPS.

## CPU throttling investigation

The first diagnostic preparation attempt stopped before traffic. I retained it and ran the corrected diagnostic only after approval. The corrected experiment completed twelve timed measurements across three runner blocks. The 300m/eight-VU control dropped two arrivals in one block. The 300m/sixteen-VU, 500m/sixteen-VU and one-CPU/sixteen-VU configurations passed all three timed repetitions.

The final 50 RPS experiment recorded 16 reconstructed HTTP requests in flight at all three dropped-arrival timestamps, matching the fixed 16-VU cap. All three timestamps overlapped sampled backend throttling increments. The affected cases averaged 200–219m CPU against a 500m quota. These observations support an association between short backend stalls and occupied VUs. They leave the contribution of quota bursts, application work and host scheduling unresolved.

## Controlled 300m and 500m comparison

I compared 300m and 500m at 25 RPS with 384 MiB backend memory and sixteen VUs across three workload mixes and three runner blocks. All eighteen measurements passed. Each adjacent pair shared its runner and backend image, with execution order counterbalanced across blocks.

The 500m configuration reduced read and write P99 and cumulative throttled time in all nine pairs. Median paired read/write P99 reductions were 82%/82% for read-heavy, 69%/81% for write-heavy and 60%/76% for mixed. Median paired throttled-time reductions were 90%, 87% and 85%. Mean actual CPU consumption was 132m at the 300m allocation and 129m at the 500m allocation. I interpret this as observed burst headroom from the higher quota. These runs do not establish a production resource minimum.

## Kubernetes rollout and recovery

I completed initial installation and three repetitions each of healthy rolling update, intentionally unready deployment, manual rollback and backend pod replacement. The single-node kind cluster used kind v0.27.0, Kubernetes v1.32.2 and Helm v3.17.3, with the current Helm local settings. The backend had one replica and a 300m/384 MiB limit.

| Scenario                         | Time, min / median / max                                            | Client observations                                            |
| -------------------------------- | ------------------------------------------------------------------- | -------------------------------------------------------------- |
| Initial Helm install             | 12.795 seconds                                                      | 24 failed probes per stream before first success               |
| Healthy rolling update           | 13.078 / 13.183 / 14.373 seconds to readiness                       | Two consecutive transport failures per stream on every rollout |
| Intentionally unready deployment | 600.703 / 600.979 / 601.778 seconds to controller failure detection | No observed request failures                                   |
| Manual rollback                  | 0.238 / 0.246 / 0.268 seconds to readiness                          | No observed request failures                                   |
| Backend pod replacement          | 11.739 / 12.692 / 12.805 seconds to readiness                       | 23–24 consecutive failures per stream                          |

Both authenticated and readiness streams used the same stable Service path, targeting two probes per second per stream. Healthy-rollout recovery from first failed probe took about one second. Pod replacement recovery took 11.5–12 seconds. Every disruption started after a healthy pre-action window. Sampling limits the interpretation of zero observed failures. Container lifecycle timestamps have one-second resolution. The run verified cluster, node-volume and image cleanup.

## Container startup and resource efficiency

All nine measurements passed with zero HTTP errors and dropped iterations. I used the existing rates of 15 RPS for the backend, 20 RPS for the frontend static asset, and 2 RPS for the simulated agent. The effective CPU and memory limits were 300m/384 MiB, 150m/128 MiB and 500m/512 MiB, respectively.

| Service         | Docker image MiB | Median readiness s | Median idle / loaded memory MiB | Median CPU ms per successful request |
| --------------- | ---------------: | -----------------: | ------------------------------: | -----------------------------------: |
| Backend         |           790.26 |              3.198 |                   38.78 / 48.60 |                                7.184 |
| Frontend        |            67.81 |              0.532 |                     4.73 / 5.34 |                                0.486 |
| Cloud Ops agent |           321.28 |              5.567 |                  93.83 / 106.20 |                               59.710 |

Median loaded CPU was 9.51%, 0.79% and 10.27% of one CPU, respectively. Cgroup peak memory across repetitions reached 59.42 MiB, 9.86 MiB and 119.75 MiB. Compressed layer bytes were unavailable in the saved image descriptors. CPU efficiency uses the service cgroup delta and the observed successful request count. That interval includes generator transport and post-request persistence verification, which adds measurement overhead. The frontend correctness check verifies a successful nonempty response for the selected asset. Agent correctness checks the successful simulation response. These checks leave full browser behavior and real agent dependency performance unmeasured.

The runner was an AMD EPYC 7763 with four logical CPUs and 15.61 GiB RAM. All resource gates passed, and scoped cleanup was verified. The [container report](results.md#hosted-container-resource-benchmark) records all repetitions, image IDs, software versions, effective quotas, startup command timing and idle/load samples.

## Historical CI/CD performance

I analyzed comparable successful main workflow runs without triggering additional historical measurements. The current six-job CI cohort had nine usable runs, with wall-clock P50 of 7m29s and P95 of 8m58s. An earlier four-job cohort had six runs and was analyzed separately. Agent Platform had eight usable runs, and Terraform had ten.

In the six-job cohort, Docker Build controlled the publish gate in seven runs, while Browser smoke controlled it in two. Median Docker Build job time was 271 seconds. The median sum of the two image build steps was 217 seconds. The median sum of the two ECR build-and-push steps was 31 seconds. Queue evidence and execution timings are retained with each historical run.

Two comparable December 11 runs had matching lockfiles and workflow revisions. Logs showed npm cache misses followed by exact restores, with frontend installation falling from six to three seconds and backend installation from eleven to five seconds. Docker build logs showed two versus 31 cached steps. Publishing jobs both logged 33 cached steps while their total duration differed by 51 seconds. Cache evidence explains part of the variation, with workflow changes, runner conditions and other steps also contributing. Some earlier logs had expired.

## Limitations and infrastructure improvements

These results cover synthetic local traffic on hosted runners with shared application, database, proxy and generator resources. Runner CPU models varied across experiments. The image builds occurred outside timed traffic, and runtime image identities are retained. Mocked agent requests measure simulation behavior. Node.js event-loop instrumentation was unavailable without application changes. Short samples and cumulative dependency statistics can miss brief waits.

I recommend evaluating backend burst headroom against observed tail latency and throttling, then validating resource choices with representative production traffic. The 50 RPS delivery failure needs a separately approved generator-concurrency experiment before testing higher offered rates. A fixed VU ceiling remains part of the measured system.

For container delivery, I recommend auditing the backend image contents and build dependencies to identify removable runtime bytes, followed by a rebuild and startup comparison that retains vulnerability scanning and required runtime behavior. The measured low memory consumption at these request rates supports a resource-sizing experiment with explicit headroom and OOM gates before changing limits.

For CI, I recommend checking whether publication can promote images already built and scanned while retaining scan gates and provenance. Browser dependency installation and duplicate npm installation are additional candidates for measured improvements.

The fresh two-replica experiment completed all twelve disruption measurements after correcting the observer and preserving the failed first attempt. Across three pod replacements, both probe streams had zero observed failures, compared with 70 per stream in the single-replica run. Median pod replacement readiness was 12.883 seconds, compared with 12.692 seconds. Sampled EndpointSlices retained one ready endpoint during each replacement.

Across three healthy rollouts, readiness failures fell from six to two and authenticated failures from six to one. The third two-replica rollout had a brief interruption with 0.997-second readiness recovery and 0.500-second authenticated recovery. Median rollout readiness increased from 13.183 to 25.262 seconds. The sampled EndpointSlices showed two ready endpoints throughout these rollouts, and the available timestamps do not establish the cause of the brief interruption.

Unready revisions reached the controller failure condition at a median of 601.501 seconds and rollback readiness at 0.364 seconds. Both probe streams recorded zero observed failures for those cases. Service identities stayed stable, resource checks passed and cleanup was verified. The experiments used separate hosted runners, including different CPU models, and one disposable node. Availability claims apply only to the measured probe windows. The [detailed comparison](results.md#two-replica-kubernetes-availability-benchmark) retains all repetitions and EndpointSlice observations.
