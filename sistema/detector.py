#!/usr/bin/env python3
import sys
import json
import math
import wave
import hashlib
import statistics
from array import array
from pathlib import Path

BANDS_HZ = [250, 500, 750, 1000, 1250, 1500, 1750, 2000, 2500, 3000, 3500, 4000]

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

    return sr, [x / scale for x in mono]

def rms(samples):
    if not samples:
        return 0.0
    return math.sqrt(sum(x * x for x in samples) / len(samples))

def dbfs(val):
    if val <= 1e-12:
        return -120.0
    return 20.0 * math.log10(val)

def peak(samples):
    if not samples:
        return 0.0
    return max(abs(x) for x in samples)

def zero_crossing_rate(samples):
    if len(samples) < 2:
        return 0.0
    c = sum(1 for i in range(1, len(samples)) if (samples[i-1] < 0) != (samples[i] < 0))
    return c / (len(samples) - 1)

def frames(samples, sr, frame_ms=30):
    size = max(1, int(sr * frame_ms / 1000.0))
    return [samples[i:i + size] for i in range(0, len(samples) - size + 1, size)]

def goertzel_power(samples, sr, target_hz):
    if not samples:
        return 0.0
    w = 2.0 * math.pi * target_hz / sr
    coeff = 2.0 * math.cos(w)
    s_prev = s_prev2 = 0.0
    for x in samples:
        s = x + coeff * s_prev - s_prev2
        s_prev2, s_prev = s_prev, s
    return max(s_prev * s_prev + s_prev2 * s_prev2 - coeff * s_prev * s_prev2, 0.0)

def extract_features(path):
    sr, samples = load_wav_mono(path)
    dur = len(samples) / float(sr) if sr else 0.0

    frs = frames(samples, sr, frame_ms=30)
    frame_rms = [rms(f) for f in frs] if frs else [rms(samples)]
    frame_zcr = [zero_crossing_rate(f) for f in frs] if frs else [zero_crossing_rate(samples)]

    band_powers = [goertzel_power(samples, sr, hz) for hz in BANDS_HZ]
    total_power = sum(band_powers) or 1e-12
    band_norm = [p / total_power for p in band_powers]

    dom_idx = max(range(len(BANDS_HZ)), key=lambda i: band_powers[i])
    dominant_hz = BANDS_HZ[dom_idx]
    centroid_hz = sum(h * p for h, p in zip(BANDS_HZ, band_norm))

    med_rms = statistics.median(frame_rms) if frame_rms else 0
    active_ratio = sum(1 for x in frame_rms if x > med_rms * 1.5) / max(1, len(frame_rms))

    return {
        "file": str(path),
        "sha256": sha256_file(path),
        "sample_rate": sr,
        "duration_s": round(dur, 6),
        "rms_dbfs": round(dbfs(rms(samples)), 6),
        "peak_dbfs": round(dbfs(peak(samples)), 6),
        "zcr_mean": round(statistics.mean(frame_zcr), 6) if frame_zcr else 0,
        "zcr_stdev": round(statistics.pstdev(frame_zcr), 6) if len(frame_zcr) > 1 else 0,
        "active_ratio": round(active_ratio, 6),
        "dominant_hz": float(dominant_hz),
        "centroid_hz": round(centroid_hz, 6),
        "band_profile": [round(x, 8) for x in band_norm],
    }

def mean_std(vals, min_std):
    m = statistics.mean(vals)
    s = statistics.pstdev(vals)
    return m, max(s, min_std)

def build_signature(out_json, wav_files):
    feats = [extract_features(Path(p)) for p in wav_files]

    sig = {
        "version": 2,
        "count": len(feats),
        "bands_hz": BANDS_HZ,
        "duration_s": {},
        "rms_dbfs": {},
        "zcr_mean": {},
        "active_ratio": {},
        "dominant_hz": {},
        "centroid_hz": {},
        "band_profile_mean": [],
        "references": [{"file": f["file"], "sha256": f["sha256"]} for f in feats],
    }

    for key, min_std in [
        ("duration_s", 0.03),
        ("rms_dbfs", 1.5),
        ("zcr_mean", 0.01),
        ("active_ratio", 0.05),
        ("dominant_hz", 60.0),
        ("centroid_hz", 80.0),
    ]:
        vals = [f[key] for f in feats]
        m, s = mean_std(vals, min_std)
        sig[key] = {"mean": round(m, 6), "std": round(s, 6)}

    for i in range(len(BANDS_HZ)):
        sig["band_profile_mean"].append(
            round(statistics.mean(f["band_profile"][i] for f in feats), 8)
        )

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(sig, f, indent=2, ensure_ascii=False)

    print(f"[OK] firma guardada en {out_json}")
    print(f"[OK] muestras usadas: {len(feats)}")

def score_match(sig, feat):
    def zdist(value, ref):
        media = ref.get("mean", ref.get("media", ref.get("mediana", 0)))
        return abs(value - media) / ref.get("std", 1.0)

    d_duration = zdist(feat["duration_s"], sig["duration_s"])
    d_rms = zdist(feat["rms_dbfs"], sig.get("rms_dbfs", sig.get("rms", {"mean": -30, "std": 10})))
    d_zcr = zdist(feat["zcr_mean"], sig["zcr_mean"])
    d_active = zdist(feat["active_ratio"], sig["active_ratio"])
    d_dom = zdist(feat["dominant_hz"], sig["dominant_hz"])
    d_cent = zdist(feat["centroid_hz"], sig["centroid_hz"])

    band_profile_mean = sig.get("band_profile_mean", [1.0/len(BANDS_HZ)] * len(BANDS_HZ))
    band_diff = sum((a - b) ** 2 for a, b in zip(feat["band_profile"], band_profile_mean))
    d_band = math.sqrt(band_diff) / 0.08

    weighted = (
        0.15 * d_duration +
        0.10 * d_rms +
        0.20 * d_zcr +
        0.10 * d_active +
        2.80 * d_dom +
        2.20 * d_cent +
        3.20 * d_band
    )

    similarity = math.exp(-weighted / 12.0)

    return {
        "similarity": round(similarity, 6),
        "distance": round(weighted, 6),
        "details": {
            "duration": round(d_duration, 4),
            "rms": round(d_rms, 4),
            "zcr": round(d_zcr, 4),
            "active_ratio": round(d_active, 4),
            "dominant_hz": round(d_dom, 4),
            "centroid_hz": round(d_cent, 4),
            "band_profile": round(d_band, 4),
        }
    }

def cmd_extract(path):
    feat = extract_features(Path(path))
    print(json.dumps(feat, indent=2, ensure_ascii=False))

def cmd_build(out_json, wavs):
    if not wavs:
        raise SystemExit("No diste WAVs positivos")
    build_signature(out_json, wavs)

def cmd_match(sig_json, wav):
    with open(sig_json, "r", encoding="utf-8") as f:
        sig = json.load(f)
    feat = extract_features(Path(wav))
    result = score_match(sig, feat)
    report = {
        "file": str(wav),
        "sha256": feat["sha256"],
        "match": result["similarity"] >= 0.78,
        "similarity": result["similarity"],
        "distance": result["distance"],
        "feature_details": result["details"],
        "extracted": feat,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))

def main():
    if len(sys.argv) < 3:
        print(
            "Uso:\n"
            "  python3 detector.py extract archivo.wav\n"
            "  python3 detector.py build firma.json muestras/positivas/train/*.wav\n"
            "  python3 detector.py match firma.json archivo.wav"
        )
        raise SystemExit(1)

    cmd = sys.argv[1]

    if cmd == "extract":
        cmd_extract(sys.argv[2])
    elif cmd == "build":
        cmd_build(sys.argv[2], sys.argv[3:])
    elif cmd == "match":
        cmd_match(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit(f"Comando desconocido: {cmd}")

if __name__ == "__main__":
    main()
