# Benchmark branch audit

I audited the benchmark branch against main snapshot `e92e0944956d65f18dfcd72b28f61b82f74e338b` and reviewed the final working changes.

The audit found 1,315 added or changed files totaling 20.80 MiB before the final report and two-replica evidence additions. Most files are sanitized measurement evidence. The largest retained file was 0.76 MiB. I retained individual repetitions and failed experiments to preserve reproducibility. Large request and scheduler streams use deterministic gzip. I found no oversized archives, environment files, kubeconfig files, private keys or raw command logs among the branch files.

I checked 1,205 retained JSON and decompressed gzip documents against the artifact content policy with zero rejections. Gitleaks scanned the branch commit range with no leaks found. I also checked the new attempt evidence and final staged changes separately.

The workflow additions use standard hosted runners, read-only contents permissions, disabled checkout credential persistence, pinned action commits, private service networking, explicit launch markers and scoped cleanup. The report-only commit has no launch marker. I reviewed the diff scope for application code, production Helm values, Terraform and existing deployment workflows and found no changes.

I corrected stale references that described completed Kubernetes and stress work as pending, and labelled the diagnostic plan as historical. The two-replica section records zero completed disruption measurements. The README and engineering report link to that limitation.

I retained benchmark implementation files, regression checks, evidence manifests and historical CI exports because they support the requested reproduction and review. Local scratch scripts and downloaded raw artifacts remain outside the tracked evidence set. Proposed image and CI optimizations remain recommendations.

The proposed pull request title and description are in [proposed-pr.md](proposed-pr.md). I prepared the text for review without creating a pull request.

## Fresh experiment and final review

The approved fresh two-replica run completed initial installation and all twelve disruption measurements. I retained the failed first attempt. The current README, consolidated report and proposed PR description record zero observed failures during pod replacements and the brief interruption in the third healthy rollout.

I validated missing, null, empty and populated EndpointSlice collections and reviewed nullable pod status, container state and event fields. Failure metadata retains exception type, function name and line number, with messages and local values omitted. Existing regression checks and actionlint passed. The fresh run passed measurement, cleanup, fail-closed export and artifact upload.

I checked 1,264 retained JSON and decompressed gzip documents with zero content-policy rejections. The reviewed file set contains 1,391 files totaling 22.08 MiB, with a largest file of 0.76 MiB. This includes the newly retained successful artifact and the preserved failed attempt. Individual requests, scheduler samples and Kubernetes object snapshots use deterministic gzip where large. Artifact manifests verify the original evidence.

The branch is prepared for PR review. I have prepared the title and description without creating the PR. The final documentation commit uses no launch marker.
