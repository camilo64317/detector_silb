#!/usr/bin/env python3
"""Resume continuidad y daños detectables en los diarios de observación A12."""

import argparse
import json
from datetime import datetime
from pathlib import Path


def inspect(path):
    first = last = previous = None
    valid = corrupt = gaps = clipping = 0
    max_gap = max_queue = max_drops = 0
    corrupt_lines = []
    with path.open('rb') as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                item = json.loads(line)
                stamp = datetime.fromisoformat(item['received_utc'])
            except (UnicodeDecodeError, json.JSONDecodeError, KeyError, ValueError):
                corrupt += 1
                corrupt_lines.append(line_number)
                continue
            valid += 1
            first = first or stamp
            last = stamp
            if previous is not None:
                delta = (stamp - previous).total_seconds()
                max_gap = max(max_gap, delta)
                if delta > 2:
                    gaps += 1
            previous = stamp
            max_queue = max(max_queue, item.get('queue_blocks', 0))
            max_drops = max(max_drops, item.get('dropped_blocks', 0))
            clipping += sum(item.get('channel_near_clip_samples', []))
    return {'file': path.name, 'valid_lines': valid, 'corrupt_lines': corrupt_lines,
            'first_utc': first.isoformat() if first else None,
            'last_utc': last.isoformat() if last else None,
            'gaps_over_2_seconds': gaps, 'max_gap_seconds': round(max_gap, 3),
            'max_queue_blocks': max_queue, 'max_dropped_blocks': max_drops,
            'near_clip_samples': clipping}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    for path in sorted(args.root.glob('observations-*.jsonl')):
        print(json.dumps(inspect(path)))


if __name__ == '__main__':
    main()
