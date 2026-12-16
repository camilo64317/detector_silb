#!/usr/bin/env python3
"""Exporta últimas etiquetas A12 a CSV, verificando audio e historial."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def read_labels(path):
    latest = {}
    prior = '0' * 64
    if not path.exists():
        return latest
    with path.open() as stream:
        for number, line in enumerate(stream, 1):
            record = json.loads(line)
            saved_hash = record.pop('entry_sha256')
            expected = hashlib.sha256((prior + json.dumps(record, sort_keys=True,
                                                          ensure_ascii=False)).encode()).hexdigest()
            if record['prior_sha256'] != prior or saved_hash != expected:
                raise ValueError(f'Cadena de etiquetas inválida en línea {number}')
            record['entry_sha256'] = saved_hash
            latest[record['event_number']] = record
            prior = saved_hash
    return latest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--output', type=Path, help='CSV de salida; sin esta opción va a stdout')
    args = parser.parse_args()
    root = args.root.resolve()
    latest = read_labels(root / 'review-labels.jsonl')
    manifest = {r['number']: r for r in map(json.loads, (root / 'events.jsonl').open())}
    rows = []
    for number, label in sorted(latest.items()):
        event = manifest.get(number)
        if event is None or label['audio_sha256'] != event['audio_sha256']:
            raise ValueError(f'Etiqueta sin evento coincidente: {number}')
        audio = root / event['audio']
        if digest(audio) != event['audio_sha256']:
            raise ValueError(f'Audio alterado: {number}')
        metadata = json.loads((root / event['metadata']).read_text())
        rows.append({'event_number': number, 'audio': str(audio),
                     'audio_sha256': event['audio_sha256'],
                     'first_window_received_utc': metadata['first_window_received_utc'],
                     'model_max_probability': max(metadata['probabilities_class_1']),
                     'label': label['label'],
                     'subtype': label.get('subtype', 'sin_precisar') if label['label'] == 'si' else '',
                     'reviewed_utc': label['reviewed_utc'],
                     'note': label['note'], 'label_entry_sha256': label['entry_sha256']})
    fields = ['event_number', 'audio', 'audio_sha256', 'first_window_received_utc',
              'model_max_probability', 'label', 'subtype', 'reviewed_utc', 'note', 'label_entry_sha256']
    if args.output:
        with args.output.open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f'Exportadas {len(rows)} etiquetas a {args.output}', file=sys.stderr)
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
