#!/usr/bin/env python3
"""Convert summarizer progress logs to a tab-delimited metrics report."""

import argparse
import re
import sys
from pathlib import Path


PREPARING = re.compile(
    r'Preparing (document|file|directory) summary: (.+?) \((\d+) characters, (\d+) chunks, model (.+)\)')
EXTRACTED = re.compile(r'Extracted (.+?) \(([^,]+), (\d+) characters\)')
EXTRACT_TIME = re.compile(r'Finished: Extracting file: (.+?) \(([\d.]+)s\)')
SUMMARY_TIME = re.compile(
    r'Finished: (document|file|directory) summary: (.+?) \((?:chunk|single|reduction)[^,]*, model .*?\) \(([\d.]+)s\)')
ROUND = re.compile(r'Reducing (document|file|directory) summary: (.+?) \(round (\d+),')
DIRECTORY_TOTAL_TIME = re.compile(
    r'Directory complete: (.+?) \(status=[^,]+, ([\d.]+)s;')
TRY_EXTRACTOR = re.compile(r'Trying ([^ ]+) extractor: (.+)$')


def parse_log(text: str) -> dict[tuple[str, str], dict]:
    """Parse metrics, keeping the latest observation for each item in the log."""
    items = {}
    extractor_attempts = {}
    for line in text.splitlines():
        match = TRY_EXTRACTOR.search(line)
        if match:
            extractor_attempts[match.group(2)] = match.group(1)
        match = EXTRACTED.search(line)
        if match:
            path, extractor, chars = match.groups()
            item = items.setdefault(('file', path), {})
            item.update(extractor=extractor, characters=chars)
        match = EXTRACT_TIME.search(line)
        if match:
            path, seconds = match.groups()
            items.setdefault(('file', path), {})['extraction_seconds'] = seconds
        match = PREPARING.search(line)
        if match:
            kind, path, chars, chunks, model = match.groups()
            kind = 'file' if kind == 'document' else kind
            items.setdefault((kind, path), {}).update(
                characters=chars, chunks=chunks, model=model)
        match = ROUND.search(line)
        if match:
            kind, path, round_number = match.groups()
            kind = 'file' if kind == 'document' else kind
            item = items.setdefault((kind, path), {})
            item['reduction_rounds'] = max(
                int(item.get('reduction_rounds', 0)), int(round_number))
        match = SUMMARY_TIME.search(line)
        if match:
            kind, path, seconds = match.groups()
            kind = 'file' if kind == 'document' else kind
            item = items.setdefault((kind, path), {})
            item['summarization_seconds'] = (
                float(item.get('summarization_seconds', 0)) + float(seconds))
        match = DIRECTORY_TOTAL_TIME.search(line)
        if match:
            path, seconds = match.groups()
            items.setdefault(('directory', path), {})['total_seconds'] = seconds
    for (kind, path), item in items.items():
        if kind == 'file':
            item.setdefault('extractor', extractor_attempts.get(path, ''))
    return items


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path, help='summarizer log file (use - for stdin)')
    parser.add_argument('-o', '--output', type=Path, help='output TSV (default: stdout)')
    args = parser.parse_args(argv)
    text = sys.stdin.read() if str(args.log) == '-' else args.log.read_text(encoding='utf-8')
    items = parse_log(text)
    columns = ('type', 'path', 'extraction_tool', 'model', 'extraction_seconds',
               'characters_extracted', 'chunks', 'reduction_rounds', 'summarization_seconds')
    columns += ('total_elapsed_seconds',)
    lines = ['\t'.join(columns)]
    for (kind, path), item in sorted(items.items(), key=lambda pair: pair[0][1].casefold()):
        values = (kind, path, item.get('extractor', ''), item.get('model', ''),
                  item.get('extraction_seconds', ''), item.get('characters', ''),
                  item.get('chunks', ''), item.get('reduction_rounds', 0),
                  f"{item['summarization_seconds']:.1f}"
                  if 'summarization_seconds' in item else '',
                  item.get('total_seconds', ''))
        lines.append('\t'.join(str(value).replace('\t', ' ').replace('\n', ' ')
                               for value in values))
    output = '\n'.join(lines) + '\n'
    if args.output:
        args.output.write_text(output, encoding='utf-8')
    else:
        sys.stdout.write(output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
