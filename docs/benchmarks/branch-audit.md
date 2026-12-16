# Benchmark branch audit

I audited the benchmark branch against main snapshot `e92e0944956d65f18dfcd72b28f61b82f74e338b` and reviewed the final working changes.

## Initial review after the failed first attempt

The audit found 1,315 added or changed files totaling 20.80 MiB before the final report and two-replica evidence additions. Most files are sanitized measurement evidence. The largest retained file was 0.76 MiB. I retained individual repetitions and failed experiments to preserve reproducibility. Large request and scheduler streams use deterministic gzip. I found no oversized archives, environment files, kubeconfig files, private keys or raw command logs among the branch files.

I checked 1,205 retained JSON and decompressed gzip documents against the artifact content policy with zero rejections. Gitleaks scanned the branch commit range with no leaks found. I also checked the new attempt evidence and final staged changes separately.

The workflow additions use standard hosted runners, read-only contents permissions, disabled checkout credential persistence, pinned action commits, private service networking, explicit launch markers and scoped cleanup. The report-only commit has no launch marker. I reviewed the diff scope for application code, production Helm values, Terraform and existing deployment workflows and found no changes.

I corrected stale references that described completed Kubernetes and stress work as pending, and labelled the diagnostic plan as historical. The first two-replica attempt (run `49616097076`) stopped during installation before any disruption measurements. I preserved that failure separately from the completed experiment below.

I retained benchmark implementation files, regression checks, evidence manifests and historical CI exports because they support the requested reproduction and review. Local scratch scripts and downloaded raw artifacts remain outside the tracked evidence set. Proposed image and CI optimizations remain recommendations.

The proposed pull request title and description are in [proposed-pr.md](proposed-pr.md).

## Fresh experiment and final review

The final two-replica experiment (run `49653593333`) completed initial installation and all twelve disruption measurements. I retained the failed first attempt. The current README, consolidated report and proposed PR description record zero observed failures during pod replacements and the brief interruption in the third healthy rollout.

I validated missing, null, empty and populated EndpointSlice collections and reviewed nullable pod status, container state and event fields. Failure metadata retains exception type, function name and line number, with messages and local values omitted. Existing regression checks and actionlint passed. The fresh run passed measurement, cleanup, fail-closed export and artifact upload.

I checked 1,264 retained JSON and decompressed gzip documents with zero content-policy rejections. Before compaction the reviewed file set contained 1,391 files totaling 22.08 MiB, with a largest file of 0.76 MiB. This included the newly retained successful artifact and the preserved failed attempt. Individual requests, scheduler samples and Kubernetes object snapshots use deterministic gzip where large. Artifact manifests verify the original evidence.

## Evidence storage for PR #35

I published the [evidence-only release](https://github.com/shashwat0912/FIN-AI/releases/tag/benchmark-evidence-2026-12) from the sanitized files at `72e220b`. The tag points to `e92e094` on main. I downloaded all three assets without credentials, checked their hashes and compared all 1,344 extracted files byte for byte with the originals. Gitleaks found no leaks in the extracted evidence.

I then removed the 1,303 archive-only files from the branch and kept 41 compact evidence files, the raw data ignore rules and the [restoration guide](evidence-guide.md). The release inventory records both sets of paths. Earlier commits still contain the original evidence.
