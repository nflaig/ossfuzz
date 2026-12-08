#!/usr/bin/env python3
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
"""Render native Zig fixture counters with the OSS-Fuzz runner's report index."""

import argparse
import collections
from html import escape
import json
import os
from pathlib import Path
import subprocess
import tempfile


def metric(covered, total):
  return {
      'count': total,
      'covered': covered,
      'notcovered': total - covered,
      'percent': 100 * covered / total if total else 0,
  }


def read_counters(notes, source):
  if not notes.with_suffix('.gcda').is_file():
    raise ValueError(f'Missing execution counts for {notes}')
  with tempfile.TemporaryDirectory() as work:
    gcov = subprocess.run(['llvm-cov', 'gcov', '-i', '-b',
                           str(notes)],
                          cwd=work,
                          stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE,
                          text=True,
                          check=True)
    # llvm-cov can exit successfully with all counts zero for corrupt gcda data.
    if gcov.stderr:
      raise ValueError(gcov.stderr.strip())
    records = (Path(work) / (notes.name + '.gcov')).read_text().splitlines()

  files = {}
  current = None
  for record in records:
    key, _, value = record.partition(':')
    if key == 'file':
      path = Path(value).resolve()
      current = None
      if path.suffix == '.zig' and path.is_relative_to(source):
        current = files.setdefault(path, (collections.Counter(), [], []))
    elif current is not None:
      lines, functions, branches = current
      if key == 'lcount':
        line, hits = value.split(',')
        lines[int(line)] += int(hits)
      elif key == 'function':
        _, hits, _ = value.split(',', 2)
        functions.append(int(hits))
      elif key == 'branch':
        _, state = value.split(',')
        if state not in ('taken', 'nottaken', 'notexec'):
          raise ValueError(f'Unexpected gcov branch state: {state}')
        branches.append(state == 'taken')
  if not any(lines for lines, _, _ in files.values()):
    raise ValueError(f'No measured Zig lines under {source}')
  return files


def render(notes, source, output):
  files = read_counters(notes, source)
  output.mkdir(parents=True, exist_ok=True)
  if any(output.iterdir()):
    raise ValueError(f'Choose an empty report directory: {output}')
  (output / 'style.css').write_text(
      'body { font-family: sans-serif; } .miss { background: #ffe2e2; }\n')
  summaries = []
  for path, (lines, functions, branches) in sorted(files.items()):
    source_lines = path.read_text().splitlines()
    if lines and (min(lines) < 1 or max(lines) > len(source_lines)):
      raise ValueError(f'Coverage line outside source file: {path}')
    name = escape(str(path.relative_to(source)))
    page = output / 'coverage' / (str(path.relative_to('/')) + '.html')
    stylesheet = os.path.relpath(output / 'style.css', page.parent)
    rows = [
        f'<!doctype html><meta charset="utf-8"><title>{name}</title>',
        f'<link rel="stylesheet" href="{stylesheet}">',
        f'<h1>{name}</h1><pre>   Hits   Line  Source'
    ]
    for number, line in enumerate(source_lines, start=1):
      hits = str(lines[number]) if number in lines else ''
      mark = ' class="miss"' if hits == '0' else ''
      rows.append(
          f'<span id="L{number}"{mark}>{hits:>7} {number:>6}  {escape(line)}</span>'
      )
    rows.append('</pre>')
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text('\n'.join(rows))
    summaries.append({
        'filename': str(path),
        'summary': {
            'lines': metric(sum(n > 0 for n in lines.values()), len(lines)),
            'functions': metric(sum(n > 0 for n in functions), len(functions)),
            'branches': metric(sum(branches), len(branches)),
            'regions': metric(0, 0),
        }
    })

  # gcov measures lines, functions and branches. It has no LLVM region counts.
  summary = output / 'linux' / 'summary.json'
  summary.parent.mkdir()
  totals = {
      key:
          metric(sum(f['summary'][key]['covered'] for f in summaries),
                 sum(f['summary'][key]['count'] for f in summaries))
      for key in ('lines', 'functions', 'branches', 'regions')
  }
  document = {
      'type': 'oss-fuzz.gcov.coverage.json.export',
      'version': '1.0.0',
      'data': [{
          'files': summaries,
          'totals': totals
      }]
  }
  summary.write_text(json.dumps(document) + '\n')
  subprocess.run([
      'coverage_helper', 'post_process', '-src-root-dir=/',
      f'-summary-file={summary}', f'-output-dir={output}'
  ],
                 check=True)


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('notes',
                      type=Path,
                      help='gcno file next to the recorded gcda')
  parser.add_argument('source',
                      type=Path,
                      help='Lodestar source tree used for the build')
  parser.add_argument('output', type=Path, help='empty report directory')
  args = parser.parse_args()
  render(args.notes.resolve(), args.source.resolve(), args.output.resolve())
