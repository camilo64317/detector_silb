#!/usr/bin/env python3
"""Verifica WAV, metadatos y cadena de eventos del monitor MicroLinux A12."""

import argparse
import hashlib
import json
import wave
from pathlib import Path


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(root):
    manifest = root / 'events.jsonl'
    if not manifest.exists():
        print('Sin eventos registrados')
        return 0
    prior = '0' * 64
    number = 0
    with manifest.open() as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            number += 1
            require(record['number'] == number, f'Numeración inválida: {number}')
            audio = root / record['audio']
            metadata_path = root / record['metadata']
            require(audio.is_file() and metadata_path.is_file(), f'Archivos faltantes: {number}')
            require(sha256(audio) == record['audio_sha256'], f'Audio modificado: {number}')
            require(sha256(metadata_path) == record['metadata_sha256'], f'Metadatos modificados: {number}')
            metadata = json.loads(metadata_path.read_text())
            require(metadata['number'] == number, f'Número de metadatos inválido: {number}')
            require(metadata['audio_sha256'] == record['audio_sha256'], f'Hash de metadatos inválido: {number}')
            require(metadata['prior_chain_sha256'] == prior, f'Enlace de metadatos inválido: {number}')
            expected = hashlib.sha256((prior + record['audio_sha256']).encode()).hexdigest()
            require(record['prior_chain_sha256'] == prior, f'Enlace inválido: {number}')
            require(record['chain_sha256'] == expected, f'Cadena inválida: {number}')
            require(metadata['chain_sha256'] == expected, f'Cadena de metadatos inválida: {number}')
            with wave.open(str(audio), 'rb') as wav:
                require((wav.getframerate(), wav.getnchannels(), wav.getsampwidth())
                        in ((44100, 1, 2), (48000, 2, 2), (48000, 2, 3)),
                        f'WAV inválido: {number}')
            prior = expected
    print(f'A12_CHAIN_OK events={number} last_hash={prior}')
    return number


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, nargs='?',
                        default=Path('/opt/research-platform/evidence/a12-v006/pilot'))
    verify(parser.parse_args().root)
