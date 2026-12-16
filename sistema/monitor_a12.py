#!/usr/bin/env python3
"""Captura ALSA y clasifica con el extractor/modelo original en MicroLinux A12.

Los resultados se guardan en un espacio nuevo. Este monitor no envía correo,
no publica en Hugging Face y no modifica el inventario histórico.
"""

import argparse
import fcntl
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sistema.detector_ml.features_exquisitos_v7 import (  # noqa: E402
    extract_features_exquisitos,
    features_to_vector,
)
import pickle  # noqa: E402
import numpy as np  # noqa: E402
from scipy.signal import resample_poly  # noqa: E402

RATE = 48000
CHANNELS = 2
MODEL_RATE = 44100
INPUT_BYTES = 4  # El controlador entrega 24 bits útiles en palabras S32_LE.
ARCHIVE_BYTES = 3
MODEL_BYTES = 2
BLOCK_BYTES = RATE * CHANNELS * INPUT_BYTES // 10
MODEL = ROOT / 'sistema/detector_ml/modelo_v7_0_ponderado.pkl'
_WORKER_SCALER = None
_WORKER_CLASSIFIER = None


def init_worker():
    global _WORKER_SCALER, _WORKER_CLASSIFIER
    with MODEL.open('rb') as stream:
        model = pickle.load(stream)
    _WORKER_SCALER = model['scaler']
    _WORKER_CLASSIFIER = model['classifier']


def score_wav(path):
    features = extract_features_exquisitos(path)
    vector, _ = features_to_vector(features)
    if len(vector) != _WORKER_SCALER.n_features_in_:
        raise RuntimeError(f'Características incompatibles: {len(vector)}')
    scaled = _WORKER_SCALER.transform(vector.reshape(1, -1))
    return float(_WORKER_CLASSIFIER.predict_proba(scaled)[0][1])


def digest_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_wav(path, pcm, rate=RATE, channels=CHANNELS, sample_bytes=ARCHIVE_BYTES):
    with wave.open(str(path), 'wb') as stream:
        stream.setnchannels(channels)
        stream.setsampwidth(sample_bytes)
        stream.setframerate(rate)
        stream.writeframes(pcm)


def pack_pcm24(raw_s32):
    samples = np.frombuffer(raw_s32, dtype='<i4')
    if samples.size == 0 or np.any(samples < -(1 << 23)) or np.any(samples >= (1 << 23)):
        raise RuntimeError('S32 contiene muestras fuera del rango PCM24; se detiene para evitar recorte')
    unsigned = samples.astype(np.uint32) & 0xFFFFFF
    packed = np.empty((samples.size, 3), dtype=np.uint8)
    packed[:, 0] = unsigned & 0xFF
    packed[:, 1] = (unsigned >> 8) & 0xFF
    packed[:, 2] = (unsigned >> 16) & 0xFF
    return packed.tobytes()


def model_pcm_and_levels(stereo_pcm):
    frames = np.frombuffer(stereo_pcm, dtype='<i4').reshape(-1, CHANNELS)
    if np.any(frames < -(1 << 23)) or np.any(frames >= (1 << 23)):
        raise RuntimeError('Muestra fuera del rango PCM24 en la ventana de análisis')
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=0)) / 8388608.0
    levels = [round(float(20 * np.log10(max(value, 1e-12))), 2) for value in rms]
    absolute = np.abs(frames.astype(np.int64))
    peaks = np.max(absolute, axis=0) / 8388608.0
    peak_levels = [round(float(20 * np.log10(max(value, 1e-12))), 2) for value in peaks]
    near_clip = [int(value) for value in np.sum(absolute >= 0.999 * 8388608, axis=0)]
    converted_channels = []
    for channel in range(CHANNELS):
        source = frames[:, channel].astype(np.float32) / 256.0
        converted = resample_poly(source, 147, 160)
        converted_channels.append(
            np.clip(np.rint(converted), -32768, 32767).astype('<i2').tobytes())
    return converted_channels, levels, peak_levels, near_clip


def sync_file(path):
    with path.open('rb') as stream:
        os.fsync(stream.fileno())


def append_observation(path, observation):
    payload = (json.dumps(observation) + '\n').encode()
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        if os.write(descriptor, payload) != len(payload):
            raise OSError('Escritura incompleta del registro de observaciones')
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def ensure_free_space(path, minimum_gb):
    free = shutil.disk_usage(path).free
    if free < minimum_gb * (1024 ** 3):
        raise RuntimeError(f'Espacio libre insuficiente: {free / 1024**3:.2f} GiB; '
                           f'mínimo configurado {minimum_gb:.2f} GiB')


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def in_night_schedule():
    hour = datetime.now(ZoneInfo('America/Bogota')).hour
    return hour >= 19 or hour < 6


class Capture:
    def __init__(self):
        self.blocks = queue.Queue(maxsize=300)
        self.stop_event = threading.Event()
        self.proc = None
        self.thread = None
        self.errors = []
        self.dropped = 0

    def start(self):
        if not Path('/dev/snd/pcmC0D1c').exists():
            raise RuntimeError('Falta /dev/snd/pcmC0D1c; ejecutar preparar_audio_a12.sh como root')
        command = ['arecord', '-q', '-D', 'hw:0,1', '-f', 'S32_LE',
                   '-r', str(RATE), '-c', str(CHANNELS), '-t', 'raw']
        self.proc = subprocess.Popen(command, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, start_new_session=True, bufsize=0)
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()

    def _reader(self):
        seq = 0
        pending = bytearray()
        try:
            while not self.stop_event.is_set():
                piece = self.proc.stdout.read(BLOCK_BYTES - len(pending))
                if not piece:
                    raise RuntimeError('arecord terminó o dejó de entregar audio')
                pending.extend(piece)
                if len(pending) < BLOCK_BYTES:
                    continue
                # Marca la recepción del bloque. El retardo del dispositivo no está calibrado.
                item = (seq, utc_now(), bytes(pending))
                seq += 1
                pending.clear()
                try:
                    self.blocks.put(item, timeout=0.05)
                except queue.Full:
                    self.dropped += 1
        except Exception as exc:
            if not self.stop_event.is_set():
                self.errors.append(str(exc))

    def stop(self):
        self.stop_event.set()
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL)
                self.proc.wait(timeout=3)
        if self.thread:
            self.thread.join(timeout=3)
        if self.proc and self.proc.stderr:
            message = self.proc.stderr.read().decode(errors='replace').strip()
            if message:
                self.errors.append(message[-500:])


def load_last_chain(output, manifest):
    number = 0
    prior = '0' * 64
    if manifest.exists():
        with manifest.open() as stream:
            for line in stream:
                if line.strip():
                    record = json.loads(line)
                    if int(record['number']) != number + 1:
                        raise RuntimeError('Numeración discontinua en el manifiesto A12')
                    audio = output / record['audio']
                    metadata = output / record['metadata']
                    if not audio.is_file() or not metadata.is_file():
                        raise RuntimeError(f'Falta archivo del evento {record["number"]}')
                    if digest_file(audio) != record['audio_sha256']:
                        raise RuntimeError(f'Hash de audio inválido en evento {record["number"]}')
                    if digest_file(metadata) != record['metadata_sha256']:
                        raise RuntimeError(f'Hash de metadatos inválido en evento {record["number"]}')
                    expected = hashlib.sha256((prior + record['audio_sha256']).encode()).hexdigest()
                    if record['prior_chain_sha256'] != prior or record['chain_sha256'] != expected:
                        raise RuntimeError(f'Cadena inválida en evento {record["number"]}')
                    number += 1
                    prior = expected
    return number, prior


def store_event(output, manifest, number, prior_hash, windows, model_hash, reason,
                selection_threshold):
    event_dir = output / 'events' / datetime.now(timezone.utc).strftime('%Y-%m-%d')
    event_dir.mkdir(parents=True, exist_ok=True)
    name = f'EVT_A12_{number:06d}_{datetime.now(timezone.utc):%Y%m%dT%H%M%S}'
    wav = event_dir / f'{name}.wav'
    metadata_path = event_dir / f'{name}.json'
    raw_s32 = b''.join(window['pcm'] for window in windows)
    write_wav(wav, pack_pcm24(raw_s32))
    sync_file(wav)
    audio_hash = digest_file(wav)
    chain_hash = hashlib.sha256((prior_hash + audio_hash).encode()).hexdigest()
    metadata = {
        'number': number,
        'created_utc': utc_now(),
        'first_window_received_utc': windows[0]['received_utc'],
        'last_window_received_utc': windows[-1]['received_utc'],
        'timestamp_method': 'UTC at audio block receipt; device latency uncalibrated',
        'source': 'ALSA hw:0,1 via arecord S32_LE, 48000 Hz stereo',
        'archive_format': 'PCM signed 24-bit packed; source samples range-checked before lossless packing',
        'channel_routes': ['ADC1 via preamp1', 'ADC3 via preamp2'],
        'analog_gain_db': [18, 30],
        'model_input': 'both channels independently resampled 48000 -> 44100 Hz with scipy.resample_poly',
        'model_sha256': model_hash,
        'selection_threshold': selection_threshold,
        'probabilities_class_1': [window['probability'] for window in windows],
        'channel_probabilities_class_1': [window['channel_probabilities'] for window in windows],
        'channel_rms_dbfs': [window['rms_dbfs'] for window in windows],
        'channel_peak_dbfs': [window['peak_dbfs'] for window in windows],
        'channel_near_clip_samples': [window['near_clip_samples'] for window in windows],
        'audio_sha256': audio_hash,
        'prior_chain_sha256': prior_hash,
        'chain_sha256': chain_hash,
        'classification': ('continuous archive; human validation pending' if selection_threshold == 0
                           else 'model candidate; human validation pending'),
        'end_reason': reason,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2) + '\n')
    sync_file(metadata_path)
    record = {
        'number': number,
        'audio': str(wav.relative_to(output)),
        'metadata': str(metadata_path.relative_to(output)),
        'audio_sha256': audio_hash,
        'metadata_sha256': digest_file(metadata_path),
        'prior_chain_sha256': prior_hash,
        'chain_sha256': chain_hash,
    }
    with manifest.open('a') as stream:
        stream.write(json.dumps(record) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    return record


def run(args):
    if not 0 <= args.threshold <= 1:
        raise ValueError('El umbral debe estar entre 0 y 1')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    ensure_free_space(output, args.minimum_free_gb)
    lock = (output / 'monitor.lock').open('w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise RuntimeError('Ya existe un monitor A12 activo') from exc
    manifest = output / 'events.jsonl'
    number, chain = load_last_chain(output, manifest)
    model_hash = digest_file(MODEL)
    pool = ProcessPoolExecutor(max_workers=2, mp_context=get_context('spawn'),
                               initializer=init_worker)
    try:
        warmup_file = ROOT / 'entrenamiento/fundacional/positivos/muestra_22.wav'
        warmups = [pool.submit(score_wav, warmup_file) for _ in range(2)]
        for future in warmups:
            future.result(timeout=30)
    except Exception:
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    capture = Capture()
    scratch = Path(tempfile.mkdtemp(prefix='detector-a12-', dir='/dev/shm'))
    window_files = [scratch / f'window-channel-{channel}.wav' for channel in range(CHANNELS)]
    prior = deque(maxlen=4)
    active = None
    low_count = 0
    microblocks = []
    previous_seq = None
    processed = 0
    requested_stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: requested_stop.set())
    signal.signal(signal.SIGINT, lambda *_: requested_stop.set())
    print(f'A12 monitor: output={output} model={model_hash[:16]} '
          f'selection_threshold={args.threshold} seconds={args.seconds}', flush=True)
    try:
        capture.start()
        start = time.monotonic()
        last_block = start
        while (not requested_stop.is_set()
               and (args.seconds <= 0 or time.monotonic() - start < args.seconds)
               and (not args.night_only or in_night_schedule())):
            if capture.errors:
                raise RuntimeError('; '.join(capture.errors))
            try:
                seq, received, pcm = capture.blocks.get(timeout=2)
            except queue.Empty:
                if capture.proc.poll() is not None:
                    raise RuntimeError('arecord terminó durante la captura')
                if time.monotonic() - last_block > 5:
                    raise RuntimeError('arecord no entregó audio durante cinco segundos')
                continue
            last_block = time.monotonic()
            if previous_seq is not None and seq != previous_seq + 1:
                microblocks.clear()
                prior.clear()
                active = None
                print(f'A12 monitor: pérdida de bloques {previous_seq}->{seq}', flush=True)
            previous_seq = seq
            microblocks.append((received, pcm))
            if len(microblocks) < 10:
                continue
            first_received = microblocks[0][0]
            window_pcm = b''.join(block for _, block in microblocks)
            model_pcms, levels, peak_levels, near_clip = model_pcm_and_levels(window_pcm)
            microblocks.clear()
            tick = time.monotonic()
            for channel, model_pcm in enumerate(model_pcms):
                window_file = window_files[channel]
                write_wav(window_file, model_pcm, rate=MODEL_RATE, channels=1,
                          sample_bytes=MODEL_BYTES)
            futures = [pool.submit(score_wav, path) for path in window_files]
            channel_probabilities = [future.result(timeout=5) for future in futures]
            probability = max(channel_probabilities)
            window = {'received_utc': first_received,
                      'probability': probability,
                      'channel_probabilities': channel_probabilities,
                      'rms_dbfs': levels,
                      'peak_dbfs': peak_levels,
                      'near_clip_samples': near_clip,
                      'pcm': window_pcm}
            processed += 1
            observation = {'received_utc': first_received, 'probability_class_1': probability,
                           'channel_probabilities_class_1': channel_probabilities,
                           'analysis_seconds': round(time.monotonic() - tick, 3),
                           'queue_blocks': capture.blocks.qsize(), 'dropped_blocks': capture.dropped,
                           'channel_rms_dbfs': levels,
                           'channel_peak_dbfs': peak_levels,
                           'channel_near_clip_samples': near_clip}
            observations = output / f'observations-{first_received[:10].replace("-", "")}.jsonl'
            append_observation(observations, observation)
            if active is None:
                if probability >= args.threshold:
                    active = list(prior) + [window]
                    low_count = 0
                else:
                    prior.append(window)
            else:
                active.append(window)
                low_count = low_count + 1 if args.threshold > 0 and probability < 0.20 else 0
                if low_count >= 3 or len(active) >= 20:
                    number += 1
                    reason = 'silence_after_candidate' if low_count >= 3 else 'maximum_20_windows'
                    ensure_free_space(output, args.minimum_free_gb)
                    record = store_event(output, manifest, number, chain, active, model_hash,
                                         reason, selection_threshold=args.threshold)
                    chain = record['chain_sha256']
                    print(f'A12 monitor: evento {number} ({len(active)} s) {record["audio"]}', flush=True)
                    active = None
                    prior.clear()
                    low_count = 0
        print(f'A12 monitor: ventanas={processed} bloques_perdidos={capture.dropped}', flush=True)
    finally:
        capture.stop()
        pool.shutdown(wait=True, cancel_futures=True)
        if active:
            number += 1
            ensure_free_space(output, args.minimum_free_gb)
            record = store_event(output, manifest, number, chain, active, model_hash,
                                 'monitor_stopped_during_candidate',
                                 selection_threshold=args.threshold)
            print(f'A12 monitor: candidato incompleto guardado {record["audio"]}', flush=True)
        for window_file in window_files:
            window_file.unlink(missing_ok=True)
        scratch.rmdir()
        if capture.errors:
            print(f'A12 monitor: audio: {capture.errors}', file=sys.stderr)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=30, help='0 = ejecución continua')
    parser.add_argument('--threshold', type=float, default=0.35)
    parser.add_argument('--minimum-free-gb', type=float, default=4.0)
    parser.add_argument('--night-only', action='store_true', help='19:00–06:00 America/Bogota')
    parser.add_argument('--output', type=Path,
                        default=Path('/opt/research-platform/evidence/a12-v006/pilot'))
    run(parser.parse_args())
