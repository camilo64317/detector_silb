#!/usr/bin/env python3
"""Recalcula la huella y probabilidad de una ventana A12 desde su WAV original."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sistema.monitor_a12 import (init_worker, model_pcm_and_levels, score_wav,
                                 write_wav, MODEL_RATE, MODEL_BYTES, RATE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('metadata', type=Path, help='JSON asociado al evento')
    parser.add_argument('--window', type=int, default=0, help='Ventana de 1 s, desde cero')
    args = parser.parse_args()
    metadata = json.loads(args.metadata.read_text())
    wav = args.metadata.with_suffix('.wav')
    rate, pcm = wavfile.read(wav)
    if rate != RATE or pcm.ndim != 2 or pcm.shape[1] != 2 or pcm.dtype != np.int32:
        raise ValueError('Se espera WAV estéreo PCM24 a 48 kHz')
    count = len(metadata['channel_probabilities_class_1'])
    if not 0 <= args.window < count:
        raise ValueError(f'Ventana fuera de rango: 0..{count - 1}')
    # scipy entrega PCM24 alineado a la izquierda en int32; se recuperan
    # exactamente las muestras de 24 bits que archivó el monitor.
    original = (pcm[args.window * RATE:(args.window + 1) * RATE] >> 8).astype('<i4')
    analysis_pcm, _, _, _ = model_pcm_and_levels(original.tobytes())
    init_worker()
    probabilities = []
    with tempfile.TemporaryDirectory() as temporary:
        for channel, samples in enumerate(analysis_pcm):
            path = Path(temporary) / f'channel-{channel}.wav'
            write_wav(path, samples, rate=MODEL_RATE, channels=1, sample_bytes=MODEL_BYTES)
            probabilities.append(score_wav(path))
    saved = metadata['channel_probabilities_class_1'][args.window]
    differences = [abs(a - b) for a, b in zip(probabilities, saved)]
    result = {'event_number': metadata['number'], 'window': args.window,
              'saved_probabilities': saved, 'recalculated_probabilities': probabilities,
              'absolute_differences': differences, 'matches': all(value < 1e-9 for value in differences)}
    print(json.dumps(result))
    if not result['matches']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
