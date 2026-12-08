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

work=$(mktemp -d)
cd "$SRC/lodestar"
modules=(--dep ssz -Mroot=test/fuzz/src/fuzz_ssz_basic.zig -Mssz=src/ssz/root.zig)
zig build-obj -O Debug -fllvm -mcpu=baseline -fno-strip "${modules[@]}" \
  -femit-llvm-ir="$work/basic.ll" -fno-emit-bin
zig build-obj -O ReleaseSafe -ofmt=c -mcpu=baseline "${modules[@]}" -femit-bin="$work/basic.c"

cd "$work"
python3 - <<'PYFIXTURES'
import os
from pathlib import Path

corpus = Path(os.environ["SRC"]) / "lodestar/test/fuzz/corpus"
files = sorted(p for group in ("ssz_basic-cmin", "ssz_basic-initial")
               for p in (corpus / group).glob("*") if p.is_file())
if not files:
    raise SystemExit("No checked-in ssz_basic fixtures")

with open("replay.c", "w") as driver:
    driver.write("#include <stddef.h>\n"
                 "extern void zig_fuzz_init(void);\n"
                 "extern void zig_fuzz_test(const unsigned char *, size_t);\n"
                 "int main(void) {\n  zig_fuzz_init();\n")
    for path in files:
        data = path.read_bytes()
        values = ", ".join(str(byte) for byte in data) or "0"
        driver.write(f"  zig_fuzz_test((const unsigned char[]){{{values}}}, {len(data)});\n")
    driver.write("  return 0;\n}\n")
Path("count").write_text(str(len(files)))
PYFIXTURES

for sanitizer in address undefined; do
    clang -O1 -g -fsanitize="$sanitizer" -fno-sanitize-recover=all -fno-omit-frame-pointer \
      -I/opt/zig/lib basic.c replay.c -o "replay-$sanitizer"
    objdump --disassemble=zig_fuzz_test "replay-$sanitizer" > target.asm
    case "$sanitizer" in
        address) grep -Eq 'call.*<__asan_report_(load|store)' target.asm ;;
        undefined) grep -Eq 'call.*<__ubsan_handle_' target.asm ;;
    esac
    "./replay-$sanitizer"
    echo "SSZ scalar passed $(cat count) fixed fixtures with -fsanitize=$sanitizer"
done

zig cc -g --coverage -c basic.ll -o counted.o
clang -c replay.c -o replay.o
zig build-exe -OReleaseSafe -lc counted.o replay.o "$(clang --print-file-name=libclang_rt.profile.a)" -femit-bin=replay
./replay
llvm-cov gcov -b -c -t -o root.gcno "$SRC/lodestar/test/fuzz/src/fuzz_ssz_basic.zig" > coverage.txt

python3 - <<'PYRESULT'
import os
import re
import shutil
from pathlib import Path

root = (Path(os.environ["SRC"]) / "lodestar").resolve()
files = ["test/fuzz/src/fuzz_ssz_basic.zig", "src/ssz/type/bool.zig", "src/ssz/type/uint.zig"]
executed = {str(root / name): set() for name in files}
current = None
expected = int(Path("count").read_text())
calls = None
sources = Path(os.environ["OUT"]) / "ssz-basic-coverage/sources"
with open("coverage.txt") as report:
    for line in report:
        header = re.match(r"^\s*-:\s*0:Source:(.+)$", line)
        if header:
            source = Path(header[1]).resolve()
            current = executed.get(str(source))
            if source.is_relative_to(root) and source.suffix == ".zig":
                snapshot = sources / source.relative_to(root)
                snapshot.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, snapshot)
        elif line.startswith("function fuzz_ssz_basic.zig_fuzz_test called "):
            calls = int(line.split()[3])
        elif current is not None:
            match = re.match(r"^\s*[1-9]\d*:\s*(\d+):", line)
            if match:
                current.add(int(match[1]))
if calls != expected or not all(executed.values()):
    raise SystemExit(f"Unexpected coverage: {calls} calls for {expected} fixtures, {executed}")
print(f"Replayed {calls} scalar fixtures")
for name, lines in executed.items():
    print(f"{Path(name).relative_to(root)}: {len(lines)} executed lines")
PYRESULT

mkdir -p "$OUT/ssz-basic-coverage"
cp root.gcno root.gcda "$OUT/ssz-basic-coverage/"
