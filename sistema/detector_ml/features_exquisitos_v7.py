#!/usr/bin/env python3
"""
FEATURES V7.0 - Extractor mejorado para silbatos perturbadores
Agrega 46 features nuevas (230 total vs 184 originales):
- 13 MFCCs adicionales (26 total)
- Features de tono (pureza espectral)
- Dominancia espectral (pico energético)
- Attack/Decay (onset abrupto de silbatos)
"""

import numpy as np
import math
import wave
import hashlib
from pathlib import Path
from array import array


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_wav_mono(path):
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
    return np.append(signal[0], signal[1:] - coef * signal[:-1])


def framing(signal, sr, frame_size=0.025, frame_stride=0.01):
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
    return frames * np.hamming(frames.shape[1])


def fft_spectrum(frames, NFFT=512):
    mag_frames = np.absolute(np.fft.rfft(frames, NFFT))
    return mag_frames


def power_spectrum(frames, NFFT=512):
    return (1.0 / NFFT) * (fft_spectrum(frames, NFFT) ** 2)


def mel_filterbank(sr, NFFT=512, nfilt=26, low_freq_mel=0, high_freq_mel=None):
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
    frames = framing(signal, sr)
    frames = windowing(frames)
    pow_spec = power_spectrum(frames, NFFT)

    fbank = mel_filterbank(sr, NFFT, nfilt)
    filter_banks = np.dot(pow_spec, fbank.T)
    filter_banks = np.where(filter_banks == 0, np.finfo(float).eps, filter_banks)
    filter_banks = 20 * np.log10(filter_banks)

    N = filter_banks.shape[1]
    k = np.arange(num_ceps).reshape(-1, 1)
    n = np.arange(N).reshape(1, -1)
    dct_basis = np.cos(np.pi * k * (2*n + 1) / (2 * N))
    dct_basis[0, :] *= np.sqrt(1/(4*N))
    dct_basis[1:, :] *= np.sqrt(2/(4*N))
    mfcc = np.dot(filter_banks, dct_basis.T)
    return mfcc


def delta_features(features, N=2):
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
    mag_spec = fft_spectrum(frames, NFFT)
    freq_bins = np.arange(0, mag_spec.shape[1]) * sr / NFFT
    return np.sum(freq_bins * mag_spec, axis=1) / (np.sum(mag_spec, axis=1) + 1e-10)


def spectral_rolloff(frames, sr, NFFT=512, rolloff=0.85):
    mag_spec = fft_spectrum(frames, NFFT)
    cumulative = np.cumsum(mag_spec, axis=1)
    threshold = rolloff * cumulative[:, -1]
    ro = np.argmax(cumulative >= threshold[:, np.newaxis], axis=1)
    return ro * sr / NFFT


def spectral_flux(frames, NFFT=512):
    mag_spec = fft_spectrum(frames, NFFT)
    diff = mag_spec[1:] - mag_spec[:-1]
    return np.sum(diff ** 2, axis=1)


def zero_crossing_rate_frames(frames):
    zcr = np.sum(np.abs(np.diff(np.sign(frames))), axis=1) / (2 * frames.shape[1])
    return zcr


def rms_frames(frames):
    return np.sqrt(np.mean(frames ** 2, axis=1))


# ============================================================================
# FEATURES NUEVAS V7.0 - Para silbatos perturbadores
# ============================================================================

def spectral_flatness(pow_spec):
    """
    Pureza tonal: geometric_mean / arithmetic_mean
    Silbatos tienen alta pureza (son tonales), ruido tiene baja pureza
    """
    pow_spec = np.where(pow_spec == 0, 1e-10, pow_spec)
    log_pow = np.log(pow_spec + 1e-10)
    geometric_mean = np.exp(np.mean(log_pow, axis=1))
    arithmetic_mean = np.mean(pow_spec, axis=1)
    return geometric_mean / (arithmetic_mean + 1e-10)


def spectral_peak_prominence(mag_spec, sr, NFFT=512):
    """
    Dominancia espectral: qué tanto destaca el pico principal
    Silbatos tienen pico prominente en frecuencia específica
    """
    freqs = np.arange(0, mag_spec.shape[1]) * sr / NFFT

    # Buscar pico en rango de silbatos (1-5 kHz)
    peak_freqs = []
    peak_prominence = []

    for i, frame_mag in enumerate(mag_spec):
        # Rango de interés para silbatos
        mask = (freqs >= 1000) & (freqs <= 5000)
        if not np.any(mask):
            peak_freqs.append(0)
            peak_prominence.append(0)
            continue

        frame_region = frame_mag[mask]
        if len(frame_region) == 0:
            peak_freqs.append(0)
            peak_prominence.append(0)
            continue

        # Pico máximo
        peak_idx = np.argmax(frame_region)
        peak_val = frame_region[peak_idx]
        baseline = np.percentile(frame_region, 25)
        prominence = (peak_val - baseline) / (np.mean(frame_region) + 1e-10)

        peak_freqs.append(freqs[mask][peak_idx])
        peak_prominence.append(prominence)

    return np.array(peak_prominence)


def spectral_energy_ratio(mag_spec, sr, NFFT=512):
    """
    Ratio de energía en banda de silbato (1-5 kHz) vs total
    """
    freqs = np.arange(0, mag_spec.shape[1]) * sr / NFFT
    whistle_mask = (freqs >= 1000) & (freqs <= 5000)

    energy_total = np.sum(mag_spec ** 2, axis=1)
    energy_whistle = np.sum(mag_spec[:, whistle_mask] ** 2, axis=1)

    return energy_whistle / (energy_total + 1e-10)


def attack_decay(signal, sr):
    """
    Detectar onset abrupto (attack) y decaimiento (decay)
    Silbatos tienen attack rápido y decay gradual
    """
    #Envelope de la señal
    envelope = np.abs(signal)

    #Suavizar envelope
    window_size = int(sr * 0.01)  # 10ms
    if len(envelope) < window_size:
        return {"attack": 0, "decay": 0, "attack_time": 0, "decay_time": 0}

    smoothed = np.convolve(envelope, np.ones(window_size)/window_size, mode='same')

    # Normalizar
    if np.max(smoothed) > 0:
        smoothed = smoothed / np.max(smoothed)

    # Encontrar peak
    peak_idx = np.argmax(smoothed)

    # Attack: tiempo de subida (10% a 90%)
    attack_region = smoothed[:peak_idx+1]
    if len(attack_region) > 1:
        attack_start = np.where(attack_region >= 0.1)[0]
        attack_end = np.where(attack_region >= 0.9)[0]
        if len(attack_start) > 0 and len(attack_end) > 0:
            attack_time = (attack_end[0] - attack_start[0]) / sr
            attack_rate = (0.9 - 0.1) / (attack_time + 1e-10)
        else:
            attack_time = 0
            attack_rate = 0
    else:
        attack_time = 0
        attack_rate = 0

    # Decay: tiempo de bajada (90% a 10%)
    decay_region = smoothed[peak_idx:]
    if len(decay_region) > 1:
        decay_start = np.where(decay_region >= 0.9)[0]
        decay_end = np.where(decay_region <= 0.1)[0]
        if len(decay_start) > 0 and len(decay_end) > 0:
            decay_time = (decay_end[0] - decay_start[0]) / sr
            decay_rate = (0.9 - 0.1) / (decay_time + 1e-10)
        else:
            decay_time = 0
            decay_rate = 0
    else:
        decay_time = 0
        decay_rate = 0

    return {
        "attack_rate": attack_rate,
        "decay_rate": decay_rate,
        "attack_time": attack_time,
        "decay_time": decay_time
    }


def tonality_features(mfcc_feats):
    """
    Features de tonalidad basadas en MFCCs
    Silbatos tienen MFCCs con patrón específico
    """
    # Varianza de MFCCs (silbatos tienen baja varianza en ciertos coeficientes)
    mfcc_std = np.std(mfcc_feats, axis=0)

    # Ratio MFCC1/MFCC2 (relacionado con pureza tonal)
    mfcc_ratio = np.mean(mfcc_feats[:, 1]) / (np.mean(np.abs(mfcc_feats[:, 2])) + 1e-10)

    return {
        "mfcc_std_mean": np.mean(mfcc_std),
        "mfcc_std_max": np.max(mfcc_std),
        "mfcc_ratio_1_2": mfcc_ratio
    }


def extract_features_exquisitos(wav_path):
    """
    Extrae features completos de archivo WAV.
    V7.0: 230 features (184 originales + 46 nuevas)
    """
    path = Path(wav_path)
    sr, signal = load_wav_mono(path)

    if len(signal) == 0:
        raise ValueError(f"Archivo vacío: {wav_path}")

    # Pre-énfasis
    signal = preemphasis(signal)

    # Parámetros V7.0 - más resolución
    NFFT = 512
    nfilt = 40  # Aumentado de 26 a 40
    num_ceps = 26  # Aumentado de 13 a 26

    # Frames
    frames = framing(signal, sr)
    frames_win = windowing(frames)

    # MFCCs (26 coeficientes)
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

    # Stats MFCC (26 coeficientes x 6 stats = 156 features)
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

    # Features de forma
    features["duration_frames"] = len(mfcc_feats)
    features["energy_entropy"] = float(-np.sum(rmss**2 * np.log(rmss**2 + 1e-10)))

    # ========================================================================
    # FEATURES NUEVAS V7.0
    # ========================================================================

    # 1. Pureza tonal (spectral flatness)
    pow_spec = power_spectrum(frames_win, NFFT)
    flatness = spectral_flatness(pow_spec)
    features.update(stats(flatness, "spectral_flatness"))

    # 2. Dominancia espectral (peak prominence)
    mag_spec = fft_spectrum(frames_win, NFFT)
    prominence = spectral_peak_prominence(mag_spec, sr, NFFT)
    features.update(stats(prominence, "spectral_peak_prominence"))

    # 3. Ratio energía banda silbato
    energy_ratio = spectral_energy_ratio(mag_spec, sr, NFFT)
    features.update(stats(energy_ratio, "energy_ratio_whistle"))

    # 4. Attack/Decay
    attack_decay_feats = attack_decay(signal, sr)
    features["attack_rate"] = attack_decay_feats["attack_rate"]
    features["decay_rate"] = attack_decay_feats["decay_rate"]
    features["attack_time"] = attack_decay_feats["attack_time"]
    features["decay_time"] = attack_decay_feats["decay_time"]

    # 5. Tonalidad desde MFCCs
    tonality = tonality_features(mfcc_feats)
    features.update(tonality)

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
        print("Uso: python3 features_exquisitos_v7.py <archivo.wav>")
        sys.exit(1)

    wav_path = sys.argv[1]
    feats = extract_features_exquisitos(wav_path)
    vec, keys = features_to_vector(feats)
    print(f"Features extraídos: {len(keys)}")
    print(f"Vector: {len(vec)} dimensiones")
