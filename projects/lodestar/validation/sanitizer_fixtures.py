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
"""Build self-contained regression executables for the checked-in Lodestar fixtures."""

import os
import shlex
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FUZZ = Path(os.environ["SRC"]) / "lodestar/test/fuzz"
CC = shlex.split(os.environ["CC"])
CFLAGS = shlex.split(os.environ["CFLAGS"])


def check_instrumentation(binary, sanitizer):
  symbols = subprocess.check_output(["nm", "-u", binary], text=True)
  symbol = "__asan_report_" if sanitizer == "address" else "__ubsan_handle_"
  if symbol not in symbols:
    raise ValueError(f"Missing {sanitizer} instrumentation in {binary}")


def build_dependencies(directory, flags, sanitizer):
  packages = FUZZ / "zig-pkg"
  blst, = packages.glob("*/src/server.c")
  hashtree, = packages.glob("*/src/hashtree.c")
  directory.mkdir()
  subprocess.run(
      ["bash", blst.parents[1] / "build.sh", "-D__BLST_PORTABLE__"],
      cwd=directory,
      check=True,
      env={
          **os.environ, "CFLAGS":
              shlex.join(CFLAGS + flags + ["-fno-builtin", "-fPIC"])
      })
  subprocess.run([
      "make", "-C", hashtree.parent, "-j2", f"OUT_DIR={directory}",
      f"CC={shlex.join(CC)}", f"CFLAGS={shlex.join(CFLAGS + flags)}",
      "ASFLAGS=-g -fpic -fno-integrated-as", directory / "lib/libhashtree.a"
  ],
                 check=True)
  archives = [directory / "libblst.a", directory / "lib/libhashtree.a"]
  for archive in archives:
    check_instrumentation(archive, sanitizer)
  return archives


def build_replay(target, generated, work, output, configurations):
  fixtures = sorted(p for group in ("cmin", "initial")
                    for p in (FUZZ / "corpus" / f"{target}-{group}").glob("*")
                    if p.is_file())
  if not fixtures:
    raise ValueError(f"No checked-in fixtures for {target}")
  directory = work / target
  directory.mkdir()
  driver = directory / "fixtures.c"
  with driver.open("w") as source:
    source.write("#include <stddef.h>\nvoid zig_fuzz_init(void);\n"
                 "void zig_fuzz_test(const unsigned char *, size_t);\n"
                 "int main(void) { zig_fuzz_init();\n")
    for fixture in fixtures:
      data = fixture.read_bytes()
      values = ",".join(map(str, data)) or "0"
      source.write(
          f"zig_fuzz_test((const unsigned char[]){{{values}}}, {len(data)});\n")
    source.write("return 0; }\n")
  driver_obj = directory / "fixtures.o"
  target_obj = directory / "target.o"
  subprocess.run([*CC, "-O1", "-c", driver, "-o", driver_obj], check=True)
  for sanitizer, (flags, archives) in configurations.items():
    subprocess.run([
        *CC, *CFLAGS, *flags, "-I/opt/zig/lib", "-c", generated, "-o",
        target_obj
    ],
                   check=True)
    check_instrumentation(target_obj, sanitizer)
    subprocess.run([
        *CC, *CFLAGS, *flags, target_obj, driver_obj, *archives, "-lm",
        "-lpthread", "-o", output / sanitizer / target
    ],
                   check=True)
  print(f"{target}: {len(fixtures)} embedded fixtures", flush=True)


def main():
  output = Path(os.environ["OUT"]) / "fixed-fixtures"
  targets = sorted(
      p.stem.removeprefix("fuzz_") for p in (FUZZ / "src").glob("fuzz_*.zig"))
  if not targets:
    raise ValueError("No Lodestar targets found")
  with tempfile.TemporaryDirectory() as temporary:
    work = Path(temporary)
    subprocess.run([
        "zig", "build", "-j4", "-Dharness-libs-only=true", "-Dofmt=c",
        "-Doptimize=safe", "-Dcpu=baseline", "--prefix", work / "generated"
    ],
                   cwd=FUZZ,
                   check=True)
    configurations = {}
    for sanitizer in ("address", "undefined"):
      flags = shlex.split(os.environ[f"SANITIZER_FLAGS_{sanitizer}"])
      if sanitizer == "undefined":
        # Match OSS-Fuzz's compile script for C projects.
        flags.append("-fno-sanitize=function")
      configurations[sanitizer] = flags, build_dependencies(
          work / sanitizer, flags, sanitizer)
      (output / sanitizer).mkdir(parents=True, exist_ok=True)
    # Each Clang process can use several GiB for Zig's large static scratch buffers.
    with ThreadPoolExecutor(max_workers=2) as pool:
      jobs = [
          pool.submit(build_replay, name, work / "generated/lib" / f"{name}.c",
                      work, output, configurations) for name in targets
      ]
      for job in jobs:
        job.result()


if __name__ == "__main__":
  main()
