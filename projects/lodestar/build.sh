#!/bin/bash -eu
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

cd "$SRC/lodestar/test/fuzz"
if [[ "$FUZZING_ENGINE" == afl && "$SANITIZER" == none ]]; then
  zig build -j4 -Doptimize=safe -Dcpu=baseline --prefix "$OUT" --prefix-exe-dir .
elif [[ "$FUZZING_ENGINE" == libfuzzer && ( "$SANITIZER" == address || "$SANITIZER" == undefined || "$SANITIZER" == coverage ) ]]; then
  python3 "$SRC/build_libfuzzer.py"
else
  echo "Unsupported Lodestar build: engine=$FUZZING_ENGINE sanitizer=$SANITIZER" >&2
  exit 1
fi

cd corpus
for minimized in *-cmin; do
  name=${minimized%-cmin}
  test -x "$OUT/fuzz-$name"
  corpora=("$minimized")
  if [[ -d "$name-initial" ]]; then
    corpora+=("$name-initial")
  fi
  zip -q -X -D -r - "${corpora[@]}" > "$OUT/fuzz-${name}_seed_corpus.zip"
done
