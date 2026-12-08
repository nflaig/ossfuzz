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

FROM gcr.io/oss-fuzz/lodestar AS source

FROM gcr.io/oss-fuzz-base/base-runner:ubuntu-24-04
# Lodestar's AFL++ driver reads one input from stdin when run outside the fork server.
ENV __AFL_DEFER_FORKSRV=1
RUN --network=none \
    --mount=type=bind,target=/binaries \
    --mount=from=source,source=/src/lodestar/test/fuzz/corpus,target=/corpus <<'SH'
set -eu
mkdir /seeds
targets=0
inputs=0
for binary in /binaries/fuzz-*; do
    case "$binary" in *_seed_corpus.zip) continue ;; esac
    test -x "$binary"
    unzip -q "${binary}_seed_corpus.zip" -d /seeds
    test -d "/corpus/${binary##*/fuzz-}-cmin"
    targets=$((targets + 1))
done
for corpus in /corpus/*-cmin /corpus/*-initial; do
    test -d "$corpus" || continue
    name=${corpus##*/}
    binary=/binaries/fuzz-${name%-*}
    test -x "$binary"
    for seed in "$corpus/"*; do
        test -f "$seed"
        packaged_seed=/seeds/$name/${seed##*/}
        cmp "$seed" "$packaged_seed"
        timeout 10 "$binary" < "$packaged_seed"
        inputs=$((inputs + 1))
    done
done
echo "Passed $inputs checked-in inputs across $targets targets"
SH
