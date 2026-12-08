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

FROM gcr.io/oss-fuzz-base/base-builder:ubuntu-24-04 AS build

ARG ZIG_VERSION=0.17.1
ARG ZIG_SHA256=3581863e3cbcfd0fce0efc682ce7e9e93da96668a977791d356a26d2a7e9b17a
RUN curl -fsSL "https://ziglang.org/download/${ZIG_VERSION}/zig-x86_64-linux-${ZIG_VERSION}.tar.xz" -o /tmp/zig.tar.xz \
    && echo "${ZIG_SHA256}  /tmp/zig.tar.xz" | sha256sum -c - \
    && mkdir /opt/zig \
    && tar -xJf /tmp/zig.tar.xz -C /opt/zig --strip-components=1 \
    && rm /tmp/zig.tar.xz
ENV PATH="/opt/zig:${PATH}"

ARG LODESTAR_REVISION=0b19c60cdce9d4cef9c6bf3aebb7b08c458f4737
WORKDIR $SRC/lodestar
RUN git init -q . \
    && git fetch --depth 1 https://github.com/ChainSafe/lodestar.git "$LODESTAR_REVISION" \
    && git checkout -q --detach FETCH_HEAD
RUN cd test/fuzz && zig build --fetch=all
ENV PATH="/src/aflplusplus:${PATH}" AFL_PATH=/src/aflplusplus
RUN --network=none cd test/fuzz && zig build -j4 -Doptimize=safe -Dcpu=baseline --prefix /out

FROM gcr.io/oss-fuzz-base/base-runner:ubuntu-24-04
# Lodestar's AFL++ driver reads one input from stdin when run outside the fork server.
ENV __AFL_DEFER_FORKSRV=1
RUN --network=none \
    --mount=from=build,source=/out/bin,target=/binaries \
    --mount=from=build,source=/src/lodestar/test/fuzz/corpus,target=/corpus <<'SH'
set -eu
targets=0
inputs=0
for binary in /binaries/fuzz-*; do
    test -x "$binary"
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
        timeout 10 "$binary" < "$seed"
        inputs=$((inputs + 1))
    done
done
echo "Passed $inputs checked-in inputs across $targets targets"
SH
