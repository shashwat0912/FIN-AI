# Benchmark evidence

I collected 1,344 sanitized files from [PR #35 at 72e220b](https://github.com/shashwat0912/FIN-AI/tree/72e220bbbb90c966cba8e9539144c3d9ded9a9af/docs/benchmarks). The [results](results.md) include failed attempts and the limits of each measurement. I use the run IDs below to match measurements to their original paths. Actions artifact links can expire.

## Restore a separate copy

I published the [evidence-only release](https://github.com/shashwat0912/FIN-AI/releases/tag/benchmark-evidence-2026-12) with a tag on main commit `e92e094`. I used `72e220b` as the evidence source. The automatic source archives contain the main snapshot. I use the attached ZIP for the measurements.

I keep the [checksums](evidence.sha256) in Git. The inventory lists each original path, byte count, SHA-256 and storage location. The ZIP contains all 41 files marked `git+archive` and all 1,303 marked `archive`.

I run these commands from the repository root to download the public assets, verify them and restore the files in a new temporary directory.

```sh
(
  set -eu
  out=$(mktemp -d)
  cp docs/benchmarks/evidence.sha256 "$out/"
  cd "$out"
  base=https://github.com/shashwat0912/FIN-AI/releases/download/benchmark-evidence-2026-12
  for file in fin-ai-evidence-2026-12.zip fin-ai-evidence-2026-12.zip.sha256 inventory.tsv; do
    curl -q -fsSL "$base/$file" -o "$file"
  done
  shasum -a 256 -c evidence.sha256
  unzip -q fin-ai-evidence-2026-12.zip -d restored
  awk -F '\t' 'NR > 1 {print $1 "  " $4}' inventory.tsv > files.sha256
  cd restored
  shasum -a 256 -c ../files.sha256 --quiet
  test "$(find . -type f | wc -l)" -eq 1344
  pwd
)
```

## Archive paths

Paths start at the extracted root. I keep the original per-run manifests inside the archive alongside the files they describe.

### diagnostic-inspection-49540251212

`docs/benchmarks/evidence/diagnostic-inspection-49540251212/` contains 2 files.

### linux-ab-validation-49558228725

`docs/benchmarks/evidence/linux-ab-validation-49558228725/` contains 367 files.

### linux-api-baseline-49385132607

`docs/benchmarks/evidence/linux-api-baseline-49385132607/` contains 11 files.

### linux-api-load-49389577097

`docs/benchmarks/evidence/linux-api-load-49389577097/` contains 11 files.

### linux-api-soak-49523943243

`docs/benchmarks/evidence/linux-api-soak-49523943243/` contains 100 files.

### linux-api-stress-49403855377-10

`docs/benchmarks/evidence/linux-api-stress-49403855377-10/` contains 11 files.

### linux-api-stress-49403855377-25

`docs/benchmarks/evidence/linux-api-stress-49403855377-25/` contains 11 files.

### linux-b-stress-49572508713

`docs/benchmarks/evidence/linux-b-stress-49572508713/` contains 359 files.

### linux-containers-49608082417

`docs/benchmarks/evidence/linux-containers-49608082417/` contains 59 files.

### linux-cpu-diagnostic-49537359280

`docs/benchmarks/evidence/linux-cpu-diagnostic-49537359280/` contains 11 files.

### linux-cpu-diagnostic-49540485460

`docs/benchmarks/evidence/linux-cpu-diagnostic-49540485460/` contains 251 files.

### linux-kind-49595538744

`docs/benchmarks/evidence/linux-kind-49595538744/` contains 62 files.

### linux-kind-two-49616097076

`docs/benchmarks/evidence/linux-kind-two-49616097076/` contains 11 files.

### linux-kind-two-49653593333

`docs/benchmarks/evidence/linux-kind-two-49653593333/` contains 62 files.

### linux-pilot-49368351420

`docs/benchmarks/evidence/linux-pilot-49368351420/` contains 10 files.

### Historical CI

`docs/benchmarks/raw/ci/` contains 6 files.
