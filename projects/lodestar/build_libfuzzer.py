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

"""Build Lodestar's Zig fuzz libraries with OSS-Fuzz's C instrumentation."""

import os
import shlex
import subprocess
from pathlib import Path


FUZZ = Path(os.environ["SRC"]) / "lodestar/test/fuzz"
WORK = Path(os.environ["WORK"])
OUT = Path(os.environ["OUT"])
CC = shlex.split(os.environ["CC"])
CXX = shlex.split(os.environ["CXX"])
CFLAGS = shlex.split(os.environ["CFLAGS"])
CXXFLAGS = shlex.split(os.environ["CXXFLAGS"])
ENGINE = shlex.split(os.environ["LIB_FUZZING_ENGINE"])
SANITIZER = os.environ["SANITIZER"]


def dependencies(flags):
  packages = FUZZ / "zig-pkg"
  blst, = packages.glob("*/src/server.c")
  hashtree, = packages.glob("*/src/hashtree.c")
  blst_out = WORK / "lodestar-blst"
  blst_out.mkdir(exist_ok=True)
  subprocess.run(
      ["bash", blst.parents[1] / "build.sh", "-D__BLST_PORTABLE__"],
      cwd=blst_out,
      check=True,
      env={
          **os.environ,
          "CFLAGS": shlex.join(CFLAGS + flags + ["-fno-builtin", "-fPIC"]),
      })
  hashtree_out = WORK / "lodestar-hashtree"
  hashtree_out.mkdir(exist_ok=True)
  subprocess.run([
      "make", "-C", hashtree.parent, "-j2", f"OUT_DIR={hashtree_out}",
      f"CC={shlex.join(CC)}", f"CFLAGS={shlex.join(CFLAGS + flags)}",
      "ASFLAGS=-g -fpic -fno-integrated-as", hashtree_out / "lib/libhashtree.a"
  ], check=True)
  return blst_out / "libblst.a", hashtree_out / "lib/libhashtree.a"


def main():
  generated = WORK / "lodestar-generated"
  subprocess.run([
      "zig", "build", "-j4", "-Dharness-libs-only=true", "-Dofmt=c",
      "-Doptimize=safe", "-Dcpu=baseline", "--prefix", generated
  ], cwd=FUZZ, check=True)

  flags = ["-fno-sanitize=function"] if SANITIZER == "undefined" else []
  blst, hashtree = dependencies(flags)
  targets = sorted(p.stem.removeprefix("fuzz_") for p in (FUZZ / "src").glob("fuzz_*.zig"))
  if len(targets) != 13:
    raise ValueError(f"Expected 13 Zig fuzz targets, found {len(targets)}")

  for target in targets:
    source = generated / "lib" / f"{target}.c"
    if not source.is_file():
      raise FileNotFoundError(source)
    target_obj = WORK / f"lodestar-{target}.o"
    driver_obj = WORK / f"lodestar-{target}-driver.o"
    subprocess.run([
        *CC, *CFLAGS, *flags, "-I/opt/zig/lib", "-c", source, "-o", target_obj
    ], check=True)
    subprocess.run([
        *CC, *CFLAGS, *flags, "-c", Path(os.environ["SRC"]) / "fuzz_driver.c",
        "-o", driver_obj
    ], check=True)
    libraries = []
    if target.startswith("bls_"):
      libraries.append(blst)
    if target in ("ssz_chunked_leaf_set", "ssz_nested_opaque_proof", "ssz_opaque_roundtrip"):
      libraries.append(hashtree)
    subprocess.run([
        *CXX, *CXXFLAGS, *flags, target_obj, driver_obj, *libraries, *ENGINE,
        "-lm", "-lpthread", "-o", OUT / f"fuzz-{target}"
    ], check=True)
    print(f"Built fuzz-{target}", flush=True)


if __name__ == "__main__":
  main()
