// Copyright 2026 Google LLC
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//      http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

#include <sanitizer/asan_interface.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

extern uint32_t score(const uint8_t *, size_t);

int main(int argc, char **argv) {
  uint8_t *input = calloc(8, 1);
  if (!input) return 2;
  int ok = score(input, 0) == 0 && score(input, 8) == 1;
  input[0] = 42;
  if (argc > 1) __asan_poison_memory_region(input, 8);
  uint32_t result = score(input, 8);
  __asan_unpoison_memory_region(input, 8);
  free(input);
  return ok && result == 100 ? 0 : 1;
}
