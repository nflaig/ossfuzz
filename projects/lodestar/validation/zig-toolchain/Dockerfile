# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

FROM gcr.io/oss-fuzz/lodestar AS build
WORKDIR /probe
COPY score.zig control.c callback.c ./
RUN --network=none <<'SH'
set -eu
zig build-obj -fllvm -fno-strip -OReleaseSafe -mcpu=baseline score.zig -femit-llvm-ir=score.ll -femit-bin=score.o
clang -O1 -g -fsanitize=address -c control.c -o control.o
clang -fsanitize=address control.o score.o -o baseline
./baseline poison

opt -S -passes='forceattrs,asan' -force-attribute=score.score:sanitize_address score.ll -o asan.ll
clang -c asan.ll -o asan.o
clang -fsanitize=address control.o asan.o -o instrumented
./instrumented
if ./instrumented poison >asan.log 2>&1; then exit 1; fi
grep -F 'ERROR: AddressSanitizer: use-after-poison' asan.log
grep -E '#0 .* in score /probe/score\.zig:[0-9]+:' asan.log

opt -S -passes=insert-gcov-profiling score.ll -o coverage.ll
clang -c coverage.ll -o coverage.o
clang -O1 -g -fprofile-instr-generate -fcoverage-mapping -c callback.c -o callback.o
clang++ -fsanitize=fuzzer -fprofile-instr-generate callback.o coverage.o -o zig_probe
SH

FROM gcr.io/oss-fuzz-base/base-runner:ubuntu-24-04
WORKDIR /out
COPY --from=build /probe/zig_probe ./
COPY --from=build /probe/callback.c /probe/score.zig ./probe/
COPY --from=build /probe/score.gcno ./gcov/probe/
ENV FUZZING_ENGINE=libfuzzer FUZZING_LANGUAGE=c SANITIZER=coverage ARCHITECTURE=x86_64 \
    HELPER=True PROJECT=zig-toolchain-probe COVERAGE_EXTRA_ARGS="" GCOV_PREFIX=/out/gcov
RUN --network=none <<'SH'
set -eu
mkdir -p /corpus/zig_probe
printf '\001' > /corpus/zig_probe/ordinary
printf '*' > /corpus/zig_probe/other
coverage zig_probe
cd /out/probe
llvm-cov gcov -b -c -t -o /out/gcov/probe/score.gcno score.zig > /out/zig-lines.txt
cat /out/zig-lines.txt
grep -Eq '^ *2: *[0-9]+: +const first = bytes\[0\];' /out/zig-lines.txt
test "$(grep -Ec '^branch +[0-9]+ taken 1$' /out/zig-lines.txt)" -eq 2
python3 - <<'PYTHON'
import json
with open("/out/report/linux/summary.json") as summary:
    files = json.load(summary)["data"][0]["files"]
assert any(f["filename"].endswith("/callback.c") and f["summary"]["lines"]["covered"] > 0 for f in files)
print("Files in the stock OSS-Fuzz report:", [f["filename"] for f in files])
PYTHON
SH
