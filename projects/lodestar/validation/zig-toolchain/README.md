# Zig source coverage from fixed fixtures

Run these commands from the OSS-Fuzz checkout with the Lodestar project image already built. Set `LODESTAR_SRC` to the absolute path of the Lodestar checkout to test.

```sh
results=$(mktemp -d)
validation="$PWD/projects/lodestar/validation/zig-toolchain"
docker run --network none --rm -i --entrypoint bash \
  -e ZIG_LOCAL_CACHE_DIR=/tmp/zig-cache \
  -v "$LODESTAR_SRC:/src/lodestar:ro" -v "$results:/out" \
  gcr.io/oss-fuzz/lodestar -eu < "$validation/scalar-fixtures.sh"

mkdir "$results/report"
docker run --network none --rm --entrypoint python3 \
  -v "$results/ssz-basic-coverage:/counters:ro" \
  -v "$results/ssz-basic-coverage/sources:/src/lodestar:ro" \
  -v "$results/report:/report" -v "$validation/render-coverage.py:/render.py:ro" \
  gcr.io/oss-fuzz-base/base-runner:ubuntu-24-04 \
  /render.py /counters/root.gcno /src/lodestar /report
```

Open `$results/report/linux/index.html`. The fixture run saves the native gcov counters and matching Zig sources. The renderer writes a page with execution counts for each source line and uses the OSS-Fuzz runner’s `coverage_helper post_process` to generate the file and directory indexes. The sample covers `ssz_basic`. The hosted `infra/helper.py coverage` command uses a separate LLVM profile collection path.
