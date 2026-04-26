#!/usr/bin/env python3
"""
Extractor de features exquisitos para silbatos.
Features acústicas avanzadas: MFCCs, espectral, temporal.
"""

import numpy as np
import math
import wave
import hashlib
from pathlib import Path
from array import array


def sha256_file(path):
    """Hash SHA-256 de archivo."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_wav_mono(path):
    """Carga WAV a mono normalizado [-1, 1]."""
    with wave.open(str(path), "rb") as wf:
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if sw not in (1, 2):
        raise ValueError(f"{path}: solo WAV PCM 8-bit o 16-bit")

    if sw == 1:
        data = list(raw)
        if nch == 2:
            mono = [((data[i] - 128) + (data[i + 1] - 128)) / 2.0 for i in range(0, len(data), 2)]
        else:
            mono = [x - 128 for x in data]
        scale = 128.0
    else:
        arr = array("h")
        arr.frombytes(raw)
        data = list(arr)
        if nch == 2:
            mono = [(data[i] + data[i + 1]) / 2.0 for i in range(0, len(data), 2)]
        else:
            mono = [float(x) for x in data]
        scale = 32768.0

    return sr, np.array([x / scale for x in mono], dtype=np.float32)


def preemphasis(signal, coef=0.97):
    """Pre-énfasis para compensar atenuación de glotis."""
    return np.append(signal[0], signal[1:] - coef * signal[:-1])


def framing(signal, sr, frame_size=0.025, frame_stride=0.01):
    """Divide señal en frames con overlap."""
    frame_length = int(round(frame_size * sr))
    frame_step = int(round(frame_stride * sr))
    signal_length = len(signal)
    num_frames = int(np.ceil(float(np.abs(signal_length - frame_length)) / frame_step)) + 1

    pad_signal_length = num_frames * frame_step + frame_length
    z = np.zeros((pad_signal_length - signal_length))
    pad_signal = np.append(signal, z)

    indices = (np.tile(np.arange(0, frame_length), (num_frames, 1)) +
               np.tile(np.arange(0, num_frames * frame_step, frame_step), (frame_length, 1)).T)
    frames = pad_signal[indices.astype(np.int32, copy=False)]
    return frames


def windowing(frames):
    """Aplica ventana Hamming."""
    return frames * np.hamming(frames.shape[1])


def fft_spectrum(frames, NFFT=512):
    """Calcula espectro de magnitud."""
    mag_frames = np.absolute(np.fft.rfft(frames, NFFT))
    return mag_frames


def power_spectrum(frames, NFFT=512):
    """Calcula espectro de potencia."""
    return (1.0 / NFFT) * (fft_spectrum(frames, NFFT) ** 2)


def mel_filterbank(sr, NFFT=512, nfilt=26, low_freq_mel=0, high_freq_mel=None):
    """Crea banco de filtros Mel."""
    if high_freq_mel is None:
        high_freq_mel = 2595 * np.log10(1 + (sr / 2) / 700)

    mel_points = np.linspace(low_freq_mel, high_freq_mel, nfilt + 2)
    hz_points = 700 * (10 ** (mel_points / 2595) - 1)
    bin_points = np.floor((NFFT + 1) * hz_points / sr).astype(int)

    fbank = np.zeros((nfilt, int(np.floor(NFFT / 2 + 1))))
    for m in range(1, nfilt + 1):
        f_m_minus = bin_points[m - 1]
        f_m = bin_points[m]
        f_m_plus = bin_points[m + 1]

        for k in range(f_m_minus, f_m):
            fbank[m - 1, k] = (k - bin_points[m - 1]) / (bin_points[m] - bin_points[m - 1])
        for k in range(f_m, f_m_plus):
            fbank[m - 1, k] = (bin_points[m + 1] - k) / (bin_points[m + 1] - bin_points[m])

    return fbank


def mfcc(signal, sr, num_ceps=13, NFFT=512, nfilt=26):
    """Extrae MFCCs (Mel Frequency Cepstral Coefficients)."""
    frames = framing(signal, sr)
    frames = windowing(frames)
    pow_spec = power_spectrum(frames, NFFT)

    fbank = mel_filterbank(sr, NFFT, nfilt)
    filter_banks = np.dot(pow_spec, fbank.T)
    filter_banks = np.where(filter_banks == 0, np.finfo(float).eps, filter_banks)
    filter_banks = 20 * np.log10(filter_banks)

    # DCT manual (type-II ortho) ya que numpy no tiene dct
    N = filter_banks.shape[1]
    k = np.arange(num_ceps).reshape(-1, 1)
    n = np.arange(N).reshape(1, -1)
    dct_basis = np.cos(np.pi * k * (2*n + 1) / (2 * N))
    dct_basis[0, :] *= np.sqrt(1/(4*N))
    dct_basis[1:, :] *= np.sqrt(2/(4*N))
    mfcc = np.dot(filter_banks, dct_basis.T)
    return mfcc


def delta_features(features, N=2):
    """Calcula derivadas (delta) de features."""
    if features.shape[0] < 2 * N + 1:
        return np.zeros_like(features)

    num_frames = features.shape[0]
    denominator = 2 * sum([n**2 for n in range(1, N+1)])
    delta_f = np.zeros_like(features)

    padded = np.pad(features, ((N, N), (0, 0)), mode='edge')
    for t in range(num_frames):
        delta_f[t] = sum([n * (padded[t + N + n] - padded[t + N - n]) for n in range(1, N+1)]) / denominator

    return delta_f


def spectral_centroid(frames, sr, NFFT=512):
    """Centroide espectral (brillo del sonido)."""
    mag_spec = fft_spectrum(frames, NFFT)
    freq_bins = np.arange(0, mag_spec.shape[1]) * sr / NFFT
    return np.sum(freq_bins * mag_spec, axis=1) / (np.sum(mag_spec, axis=1) + 1e-10)


def spectral_rolloff(frames, sr, NFFT=512, rolloff=0.85):
    """Frecuencia bajo la cual está el rolloff% de la energía."""
    mag_spec = fft_spectrum(frames, NFFT)
    cumulative = np.cumsum(mag_spec, axis=1)
    threshold = rolloff * cumulative[:, -1]
    ro = np.argmax(cumulative >= threshold[:, np.newaxis], axis=1)
    return ro * sr / NFFT


def spectral_flux(frames, NFFT=512):
    """Cambio espectral entre frames consecutivos."""
    mag_spec = fft_spectrum(frames, NFFT)
    diff = mag_spec[1:] - mag_spec[:-1]
    return np.sum(diff ** 2, axis=1)


def zero_crossing_rate_frames(frames):
    """ZCR por frame."""
    zcr = np.sum(np.abs(np.diff(np.sign(frames))), axis=1) / (2 * frames.shape[1])
    return zcr


def rms_frames(frames):
    """RMS por frame."""
    return np.sqrt(np.mean(frames ** 2, axis=1))


def extract_features_exquisitos(wav_path):
    """
    Extrae features completos de archivo WAV.
    Retorna dict con features estadísticas agregadas.
    """
    path = Path(wav_path)
    sr, signal = load_wav_mono(path)

    if len(signal) == 0:
        raise ValueError(f"Archivo vacío: {wav_path}")

    # Pre-énfasis
    signal = preemphasis(signal)

    # Parámetros
    NFFT = 512
    nfilt = 26
    num_ceps = 13

    # Frames
    frames = framing(signal, sr)
    frames_win = windowing(frames)

    # MFCCs
    mfcc_feats = mfcc(signal, sr, num_ceps, NFFT, nfilt)
    mfcc_delta = delta_features(mfcc_feats)
    mfcc_delta2 = delta_features(mfcc_delta)

    # Features espectrales por frame
    centroids = spectral_centroid(frames_win, sr, NFFT)
    rolloffs = spectral_rolloff(frames_win, sr, NFFT)
    zcrs = zero_crossing_rate_frames(frames)
    rmss = rms_frames(frames)

    # Features agregados (estadísticas temporales)
    def stats(arr, prefix):
        if len(arr) == 0:
            return {f"{prefix}_mean": 0, f"{prefix}_std": 0,
                    f"{prefix}_min": 0, f"{prefix}_max": 0,
                    f"{prefix}_p25": 0, f"{prefix}_p75": 0}
        return {
            f"{prefix}_mean": float(np.mean(arr)),
            f"{prefix}_std": float(np.std(arr)),
            f"{prefix}_min": float(np.min(arr)),
            f"{prefix}_max": float(np.max(arr)),
            f"{prefix}_p25": float(np.percentile(arr, 25)),
            f"{prefix}_p75": float(np.percentile(arr, 75)),
        }

    # Agregar todas las features
    features = {
        "file": str(path),
        "sha256": sha256_file(path),
        "sample_rate": sr,
        "duration_s": round(len(signal) / sr, 6),
    }

    # Stats MFCC
    for i in range(num_ceps):
        features.update(stats(mfcc_feats[:, i], f"mfcc_{i}"))
    for i in range(num_ceps):
        features.update(stats(mfcc_delta[:, i], f"mfcc_d1_{i}"))

    # Stats espectrales
    features.update(stats(centroids, "spectral_centroid"))
    features.update(stats(rolloffs, "spectral_rolloff"))
    features.update(stats(zcrs, "zcr"))
    features.update(stats(rmss, "rms"))

    # Features globales
    features["rms_global_db"] = round(20 * np.log10(np.sqrt(np.mean(signal**2)) + 1e-10), 4)
    features["zcr_global"] = float(np.sum(np.abs(np.diff(np.sign(signal)))) / (2 * len(signal)))

    # Features de forma (shape)
    features["duration_frames"] = len(mfcc_feats)
    features["energy_entropy"] = float(-np.sum(rmss**2 * np.log(rmss**2 + 1e-10)))

    return features


def features_to_vector(features_dict):
    """Convierte dict de features a vector numpy para ML."""
    exclude = {"file", "sha256", "sample_rate", "duration_s"}
    keys = sorted([k for k in features_dict.keys() if k not in exclude])
    return np.array([features_dict[k] for k in keys], dtype=np.float32), keys


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("Uso: python3 features_exquisitos.py <archivo.wav>")
        sys.exit(1)

    wav_path = sys.argv[1]
    feats = extract_features_exquisitos(wav_path)
    print(json.dumps(feats, indent=2, ensure_ascii=False))
