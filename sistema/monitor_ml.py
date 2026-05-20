#!/usr/bin/env python3
"""
MONITOR FORENSE v8.0.3 - Sistema de Monitoreo Acústico Judicial
F1: 0.7349 (K-Fold) | Corpus: 88 positivos (filtrados dB>=-55) + 765 negativos
Features: 365 dimensiones (MFCCs 26 + Espectral + Tonalidad + Attack/Decay)
Ponderación: Perturbadores (dB>-40) con peso 2x en entrenamiento
Ventana: 4 chunks pre + 3 post (~7s silbato único, ~12s ráfaga)
Email: Tabla con TODOS los pitos de la secuencia
Gráfica: Marcadores de colores por intensidad (rojo=forte, verde=leve)

FIX v8.0.2:
  - BUFFER_SIZE y POST_SILBATO usan CONFIG directamente (sin defaults)
  - Límite máximo 20 chunks para evitar secuencias infinitas por ruido persistente
  - Limpieza diferida conservadora: 500 chunks (50s) vs 200 (20s)

FIX v8.0.3:
  - HF upload: Fieldnames fijos (16 campos) + filtrado de rows existentes
  - HF upload: Conversión explícita a str para valores numéricos/booleanos

FIX v8.0.4:
  - Timestamp: Usa hora exacta del silbato (ts_fuerte), no hora de procesamiento
  - Timestamp: Manejo correcto de cruce de medianoche (usa fecha de ayer si aplica)

FIX v8.0.5:
  - Auto-commit a GitHub después de cada evento (INVENTARIO_MAESTRO.csv)
  - Commit message descriptivo: EVT{NNNN} + timestamp + dB + pitos

FIX v8.0.6:
  - Limpieza de continuous_*.wav con módulo 1000 (ffmpeg usa %03d)
  - Fix: borrar archivos correctos cuando contador > 999

FIX v8.0.7:
  - Auto-commit verifica returncode de cada comando git
  - Log de errores detallado si git add/commit/push falla

FIX v8.0.8:
  - .gitignore permite INVENTARIO_MAESTRO.csv
  - Documentación forense solo local (RESUMEN, CERTIFICADO)
  - Token HF en sistema/config/hf.env (protegido)

FIX v8.0.9:
  - Timestamp usa mtime del archivo (cuando ffmpeg GRABÓ)
  - Fix: hora de captura real, no hora de procesamiento

FIX v8.0.14:
  - DETECCIÓN FFMPEG ZOMBIE: Si ffmpeg está vivo pero no produce archivos por 15s,
    lo mata con SIGKILL y reinicia automáticamente. Fix problema de las 22h-00h
    donde pulse audio duerme y deja ffmpeg zombie sin entregar audio.
"""

import csv, hashlib, json, math, os, shutil, signal, smtplib, subprocess, sys, time, traceback, wave, struct, threading, queue as queue_module
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path
from zoneinfo import ZoneInfo
import pickle, numpy as np

sys.path.insert(0, str(Path.home() / "sonido-monitor"))
from detector import extract_features as detector_extract, score_match
from sistema.detector_ml.features_exquisitos_v7 import extract_features_exquisitos, features_to_vector
from auditoria.firma_digital import sha256_file, firmar_archivo, actualizar_inventario_maestro, generar_metadata_completa
import socket

VERSION = "8.0.16_FIX_STALE_AUDIO_F1_8096"
BASE = Path.home() / "sonido-monitor"
EVIDENCIA = BASE / "evidencia"
INVENTARIO = EVIDENCIA / "INVENTARIO_MAESTRO.csv"
CODE = BASE / "sistema"
ENV_FILE = BASE / "sistema" / "config" / "gmail.env"
CONFIG_DIR = CODE / "config"
TMP = CODE / "tmp"
LOGS = CODE / "logs"

ENV_CACHE = {}
if ENV_FILE.exists():
    with open(ENV_FILE) as f:
        for line in f:
            if '=' in line and not line.startswith('#'):
                k, v = line.strip().split('=', 1)
                ENV_CACHE[k.strip()] = v.strip()

TZ_NAME = ENV_CACHE.get("TZ", "America/Bogota")
START_TIME = datetime.now(ZoneInfo(TZ_NAME)).strftime("%Y%m%d_%H%M%S")

DIR_EVID = BASE / "evidencia" / START_TIME[:8] / START_TIME
DIR_AUD = DIR_EVID / "audio"
DIR_META = DIR_EVID / "metadata"
DIR_SYS = DIR_EVID / "sistema_inmutable"
DIR_SOS = DIR_EVID / "sospechosos"
LOG_FILE = LOGS / "maestro_ml.log"
ML_MODEL_PATH = BASE / "sistema" / "detector_ml" / "modelo_v7_0_ponderado.pkl"

# Umbrales v7.3 - Ventana concisa (evita archivos largos aburridos)
# - Descartado: < 0.12 (solo ruido absoluto)
# - Pre-silbato: 0.12 - 0.20 (solo buffer, no guarda)
# - Sospechoso: 0.20 - 0.35 (guarda, max 20 por sesión)
# - Silbato: >= 0.35 (alerta + firma digital + secuencia completa)
CONFIG = {"umbral_probabilidad": 0.35, "umbral_sospechoso": 0.20,
          "chunk_segundos": 1.0, "framerate": 44100,
          "buffer_chunks": 4, "post_silbato_chunks": 3}
RUNNING = True
CADENA_STATE_FILE = DIR_SYS / ".cadena_custodia.json"
CADENA = {"ultimo_hash": "0"*64, "contador": 0, "primera_ejecucion": START_TIME}

# Configuración Hugging Face Spaces (leer desde archivo protegido)
HF_CONFIG_FILE = CONFIG_DIR / "hf.env"
HF_TOKEN = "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"  # Fallback
HF_REPO_ID = "camilo64317/forense"
if HF_CONFIG_FILE.exists():
    try:
        with open(HF_CONFIG_FILE) as f:
            for line in f:
                line = line.strip()
                if line.startswith("HF_TOKEN="):
                    HF_TOKEN = line.split("=", 1)[1]
                elif line.startswith("HF_REPO_ID="):
                    HF_REPO_ID = line.split("=", 1)[1]
    except Exception as e:
        log(f"[ADVERTENCIA] No se pudo leer hf.env, usando fallback: {e}")

def subir_a_huggingface(nombre, wav_path, png_path, json_path, inventario_data):
    """Sube un evento nuevo a Hugging Face Space automáticamente"""
    try:
        from huggingface_hub import HfApi
        api = HfApi(token=HF_TOKEN)

        # Subir archivos de audio
        base_repo_path = f"evidencia/audio"

        api.upload_file(
            path_or_fileobj=str(wav_path),
            path_in_repo=f"{base_repo_path}/{nombre}.wav",
            repo_id=HF_REPO_ID,
            repo_type='space'
        )
        api.upload_file(
            path_or_fileobj=str(png_path),
            path_in_repo=f"{base_repo_path}/{nombre}.png",
            repo_id=HF_REPO_ID,
            repo_type='space'
        )
        api.upload_file(
            path_or_fileobj=str(json_path),
            path_in_repo=f"{base_repo_path}/{nombre}.json",
            repo_id=HF_REPO_ID,
            repo_type='space'
        )

        # Actualizar CSV de inventario en el Space
        import csv
        import tempfile

        # Fieldnames fijos - siempre los mismos 16 campos
        FIELDNAMES = [
            'numero_registro', 'fecha_hora', 'archivo_audio', 'hash_audio',
            'archivo_json', 'hash_json', 'archivo_png', 'hash_png',
            'firma_audio', 'firma_json', 'probabilidad_ml', 'db_rms',
            'hash_cadena', 'hash_anterior', 'es_perturbador', 'secuencia_chunks'
        ]

        # Leer inventario actual del Space
        existing_rows = []
        try:
            from huggingface_hub import hf_hub_download
            csv_path = hf_hub_download(
                repo_id=HF_REPO_ID,
                repo_type='space',
                filename="evidencia/INVENTARIO_MAESTRO.csv"
            )
            with open(csv_path, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Filtrar solo los campos que nos importan
                    filtered_row = {k: row.get(k, 'N/A') for k in FIELDNAMES}
                    existing_rows.append(filtered_row)
            log(f"[HF] Leyendo {len(existing_rows)} filas existentes del Space")
        except Exception as e:
            log(f"[HF] No hay CSV existente o error al leer: {e}")

        # Agregar nuevo evento (todos los campos del inventario)
        new_row = {
            'numero_registro': str(inventario_data['numero_registro']),
            'fecha_hora': inventario_data['fecha_hora'],
            'archivo_audio': inventario_data['archivo_audio'],
            'hash_audio': inventario_data['hash_audio'],
            'archivo_json': inventario_data['archivo_json'],
            'hash_json': inventario_data['hash_json'],
            'archivo_png': inventario_data['archivo_png'],
            'hash_png': inventario_data['hash_png'],
            'firma_audio': inventario_data['firma_audio'],
            'firma_json': inventario_data['firma_json'],
            'probabilidad_ml': str(inventario_data['probabilidad_ml']),
            'db_rms': str(inventario_data['db_rms']),
            'hash_cadena': inventario_data['hash_cadena'],
            'hash_anterior': inventario_data['hash_anterior'],
            'es_perturbador': str(inventario_data['es_perturbador']),
            'secuencia_chunks': str(inventario_data['secuencia_chunks'])
        }
        existing_rows.append(new_row)

        # Escribir CSV temporal y subir
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(existing_rows)
            temp_csv = f.name

        api.upload_file(
            path_or_fileobj=temp_csv,
            path_in_repo="evidencia/INVENTARIO_MAESTRO.csv",
            repo_id=HF_REPO_ID,
            repo_type='space'
        )

        import os
        os.unlink(temp_csv)
        log(f"[HF] CSV actualizado con {len(existing_rows)} filas")

    except Exception as e:
        raise Exception(f"Error subiendo a HF: {e}")

def cargar_cadena_custodia():
    """Carga estado de cadena de custodia desde disco o inventario"""
    global CADENA
    if CADENA_STATE_FILE.exists():
        try:
            with open(CADENA_STATE_FILE, 'r') as f:
                CADENA = json.load(f)
            log(f"[CADENA] Estado cargado desde disco: {CADENA['contador']} eventos")
            return
        except Exception as e:
            log(f"[ADVERTENCIA] No se pudo cargar cadena desde disco: {e}")

    # Si no hay archivo, leer del inventario maestro
    if INVENTARIO.exists():
        try:
            with open(INVENTARIO, 'r') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                if rows:
                    # Encontrar el máximo numero_registro y su hash_cadena
                    max_num = 0
                    max_hash = "0"*64
                    for row in rows:
                        try:
                            num = int(row.get('numero_registro', 0))
                            if num > max_num:
                                max_num = num
                                max_hash = row.get('hash_cadena', "0"*64)
                        except:
                            pass
                    CADENA["ultimo_hash"] = max_hash
                    CADENA["contador"] = max_num
                    log(f"[CADENA] Estado restaurado desde inventario: {CADENA['contador']} eventos, hash={CADENA['ultimo_hash'][:16]}...")
                    return
        except Exception as e:
            log(f"[ADVERTENCIA] No se pudo leer inventario: {e}")

    log("[CADENA] Iniciando desde cero (sin estado previo)")

def guardar_cadena_custodia():
    """Guarda estado de cadena de custodia en disco"""
    try:
        with open(CADENA_STATE_FILE, 'w') as f:
            json.dump(CADENA, f, indent=2)
    except Exception as e:
        log(f"[ERROR] No se pudo guardar cadena: {e}")
ML_MODEL = ML_SCALER = ML_CLF = SIG_POS = SIG_NEG = None

def ensure_dirs():
    for d in [TMP, LOGS, DIR_AUD, DIR_META, DIR_SYS, DIR_SOS]:
        d.mkdir(parents=True, exist_ok=True)

def ts():
    """Timestamp con zona horaria de Bogotá explícita"""
    dt = datetime.now(ZoneInfo(TZ_NAME))
    return dt.strftime("%Y-%m-%d %H:%M:%S %Z")  # Incluye BOG/EST

def log(msg):
    ensure_dirs()
    line = f"[{ts()}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def init_ml_model():
    global ML_MODEL, ML_SCALER, ML_CLF, SIG_POS, SIG_NEG
    with open(ML_MODEL_PATH, "rb") as f:
        ML_MODEL = pickle.load(f)
    ML_SCALER = ML_MODEL["scaler"]
    ML_CLF = ML_MODEL["classifier"]
    log(f"[OK] Modelo cargado (F1: {ML_MODEL.get('f1_score', 'N/A')})")
    try:
        SIG_POS = json.load(open(BASE / "auditoria" / "firma.json"))
        SIG_NEG = json.load(open(BASE / "auditoria" / "firma_negativas.json"))
    except:
        pass

def predict_ml(wav_path):
    try:
        feats = extract_features_exquisitos(wav_path)
        X_exquisitos, _ = features_to_vector(feats)
        feat_det = detector_extract(Path(wav_path))
        res_pos = score_match(SIG_POS, feat_det) if SIG_POS else {"similarity": 0.5}
        res_neg = score_match(SIG_NEG, feat_det) if SIG_NEG else {"similarity": 0.5}
        sp = res_pos["similarity"] if isinstance(res_pos, dict) else float(res_pos)
        sn = res_neg["similarity"] if isinstance(res_neg, dict) else float(res_neg)
        # Solo usar features exquisitas (184) - el modelo no fue entrenado con scores
        X_scaled = ML_SCALER.transform(X_exquisitos.reshape(1, -1))
        prob = ML_CLF.predict_proba(X_scaled)[0]
        pred = ML_CLF.predict(X_scaled)[0]
        return {"is_whistle": bool(pred), "prob_silbato": float(prob[1]), "prob_ruido": float(prob[0]),
                "confidence": float(prob[pred]), "score_pos_orig": sp, "score_neg_orig": sn}
    except Exception as e:
        return {"error": str(e), "is_whistle": False, "prob_silbato": 0.0}

def grabar_chunk(path, segundos):
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "pulse", "-i", "default",
           "-t", str(segundos), "-ac", "1", "-ar", "44100", str(path)]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=segundos+5)
        return path.exists() and path.stat().st_size > 1024
    except:
        return False

def calcular_db_rms(wav_path):
    try:
        with wave.open(str(wav_path), "rb") as w:
            raw = w.readframes(w.getnframes())
            sw = w.getsampwidth()
        if sw == 2:
            vals = [s/32768.0 for s in struct.unpack(f"<{len(raw)//2}h", raw)]
        elif sw == 1:
            vals = [(b-128)/128.0 for b in raw]
        else:
            return -100.0
        if not vals:
            return -100.0
        rms = math.sqrt(sum(x*x for x in vals)/len(vals))
        return 20.0*math.log10(rms) if rms > 0 else -100.0
    except:
        return -100.0

def calcular_intensidad_maxima(wav_path):
    try:
        with wave.open(str(wav_path), "rb") as w:
            raw = w.readframes(w.getnframes())
            sw = w.getsampwidth()
        if sw == 2:
            vals = [s/32768.0 for s in struct.unpack(f"<{len(raw)//2}h", raw)]
        elif sw == 1:
            vals = [(b-128)/128.0 for b in raw]
        else:
            return {"db_rms": -100, "es_perturbador": False, "nivel": "ERROR"}
        if not vals:
            return {"db_rms": -100, "es_perturbador": False, "nivel": "ERROR"}
        rms = math.sqrt(sum(x*x for x in vals)/len(vals))
        peak = max(abs(x) for x in vals)
        db_rms = 20.0*math.log10(rms+1e-10)
        if db_rms > -40:
            nivel = "PERTURBACION_GRAVE"
        elif db_rms > -45:
            nivel = "PERTURBACION_MODERADA"
        elif db_rms > -50:
            nivel = "ALTO"
        else:
            nivel = "NORMAL"
        return {"db_rms": round(db_rms,1), "db_peak": round(20.0*math.log10(peak+1e-10),1),
                "peak_amp": round(peak,4), "nivel": nivel, "es_perturbador": db_rms > -45}
    except:
        return {"db_rms": -100, "es_perturbador": False, "nivel": "ERROR"}

def chunk_en_uso(chunk_path, buffer, secuencia):
    """Verifica si un chunk está en uso (buffer o secuencia activa)"""
    if buffer:
        for c in buffer:
            if c[0] == chunk_path:
                return True
    if secuencia:
        for c in secuencia:
            if c[0] == chunk_path:
                return True
    return False

def cleanup_chunk(chunk_path, buffer, secuencia):
    """Elimina un chunk solo si no está en uso"""
    if chunk_path and Path(chunk_path).exists() and not chunk_en_uso(chunk_path, buffer, secuencia):
        Path(chunk_path).unlink(missing_ok=True)

def concatenar_wavs(wavs, output):
    try:
        valid = [str(w) for w in wavs if w and Path(w).exists()]
        if not valid:
            return False
        list_file = TMP / f"lst_{int(time.time())}.txt"
        with open(list_file, "w") as f:
            for w in valid:
                f.write(f"file '{Path(w).resolve()}'\n")
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(output)],
                      check=True, capture_output=True)
        list_file.unlink(missing_ok=True)
        return output.exists() and output.stat().st_size > 1024
    except:
        return False

def generar_espectrograma(wav_path, output_path, titulo, es_forense=True, pitos_info=None):
    """Genera espectrograma forense de alta calidad
    pitos_info: lista de dicts con {'ts': timestamp, 'prob': probabilidad, 'db': dB}
    """
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        from matplotlib.colors import LogNorm

        with wave.open(str(wav_path), "rb") as w:
            raw, sr, sw = w.readframes(w.getnframes()), w.getframerate(), w.getsampwidth()
        samples = np.frombuffer(raw, dtype=np.int16 if sw==2 else np.uint8)
        if sw == 1:
            samples = samples - 128
        samples = samples.astype(np.float32)/(32768.0 if sw==2 else 128.0)

        # Configuración forense de alta resolución
        fig, ax = plt.subplots(figsize=(14, 8), dpi=200)

        # Espectrograma con alta resolución de frecuencia
        Pxx, freqs, bins, im = ax.specgram(
            samples,
            Fs=sr,
            NFFT=4096,           # Mayor resolución de frecuencia
            noverlap=2048,       # 50% overlap para suavidad
            cmap='hot',          # Colores más intensos
            scale='dB',
            vmin=-120,           # Rango dinámico completo
            vmax=-20
        )

        # Etiquetas forenses
        ax.set_xlabel('Tiempo (segundos)', fontsize=12, fontweight='bold')
        ax.set_ylabel('Frecuencia (Hz)', fontsize=12, fontweight='bold')
        ax.set_title(titulo, fontsize=14, fontweight='bold', pad=20, color='white')

        # Límites y rejilla forense
        ax.set_ylim(0, 8000)
        ax.set_xlim(0, len(samples)/sr)
        ax.grid(True, alpha=0.4, linestyle=':', color='cyan', linewidth=0.5)
        ax.set_facecolor('#000000')

        # Líneas de referencia de frecuencia (silbatos típicos)
        for freq in [1000, 2000, 3000, 4000, 5000]:
            ax.axhline(y=freq, color='cyan', linestyle='--', alpha=0.3, linewidth=0.8)
            ax.text(len(samples)/sr + 0.05, freq, f'{freq} Hz',
                   color='cyan', fontsize=8, va='center', alpha=0.7)

        # === MARCAR PITOS DETECTADOS (si hay información) ===
        if pitos_info and len(pitos_info) > 0:
            duration = len(samples) / sr
            # Ordenar por timestamp para conseguir posición temporal
            pitos_sorted = sorted(pitos_info, key=lambda x: x.get('ts', '0'))
            for i, pito in enumerate(pitos_sorted):
                ts = pito.get('ts', '')
                # Estimar posición en segundos (aproximado desde el timestamp HHMMSS)
                # El chunk es de 1 segundo, así que usamos el último dígito como offset
                try:
                    seg_offset = int(ts[-2:]) % 60  # Segundos del timestamp
                    # Posición relativa dentro del audio
                    time_pos = seg_offset % 10  # Aproximado a los últimos 10s
                    if time_pos > duration:
                        time_pos = duration / 2  # Fallback al centro
                except:
                    time_pos = (i + 1) * duration / (len(pitos_info) + 1)

                # Color según intensidad (rojo = más fuerte)
                prob = pito.get('prob', 0)
                if prob >= 0.50:
                    marker_color = '#FF0000'  # Rojo intenso - muy fuerte
                    line_width = 2.5
                elif prob >= 0.35:
                    marker_color = '#FF6600'  # Naranja - fuerte
                    line_width = 2.0
                elif prob >= 0.25:
                    marker_color = '#FFCC00'  # Amarillo - moderado
                    line_width = 1.5
                else:
                    marker_color = '#00FF00'  # Verde - leve
                    line_width = 1.0

                # Línea vertical en la posición del pito
                ax.axvline(x=time_pos, color=marker_color, linestyle='-',
                          linewidth=line_width, alpha=0.8,
                          label=f'Pito {i+1}: {prob:.0%}' if i==0 else '')

                # Texto con probabilidad
                ax.text(time_pos, 8200, f'{prob:.0%}',
                       color=marker_color, fontsize=9,
                       ha='center', fontweight='bold')

            # Leyenda si hay múltiples pitos
            if len(pitos_info) > 1:
                ax.legend(loc='upper right', fontsize=8, facecolor='black',
                         edgecolor='cyan', labelcolor='white')

        # Barra de color
        cbar = plt.colorbar(im, ax=ax, pad=0.02)
        cbar.set_label('Intensidad (dB)', fontsize=10, color='white')
        cbar.ax.yaxis.set_tick_params(color='white')
        plt.setp(plt.getp(cbar.ax.axes, 'yticklabels'), color='white')

        # Ajustes de estilo forense
        ax.tick_params(colors='white', which='both')
        ax.xaxis.label.set_color('white')
        ax.yaxis.label.set_color('white')
        ax.title.set_color('white')

        plt.tight_layout()
        plt.savefig(output_path, dpi=200, bbox_inches='tight',
                   facecolor='black', edgecolor='none', pad_inches=0.2)
        plt.close(fig)
        return True
    except Exception as e:
        log(f"[ERROR] Espectrograma: {e}")
        return False

def enviar_email(cfg, archivos, meta):
    """Envía notificación forense completa con trazabilidad criptográfica"""
    try:
        pred = meta['ml_prediction']
        prob = pred['prob_silbato']
        intensidad = meta.get('intensidad', {})
        es_pert = intensidad.get('es_perturbador', False)
        cadena = meta.get('cadena', {})

        num_registro = cadena.get('numero', 0)
        fecha_iso = meta.get('timestamp', 'N/A')

        # Leer inventario para incluir últimos eventos anteriores
        inventario_path = BASE / "evidencia" / "INVENTARIO_MAESTRO.csv"
        ultimos_eventos = []
        if inventario_path.exists():
            try:
                with open(inventario_path, 'r') as inv:
                    lines = inv.readlines()
                    # Últimos 5 eventos antes del actual
                    for line in lines[-6:-1]:  # Excluir header y evento actual
                        if line.strip() and ',' in line:
                            parts = line.strip().split(',')
                            if len(parts) >= 2:
                                evt_num = parts[0]
                                evt_fecha = parts[1]
                                evt_db = parts[11] if len(parts) > 11 else 'N/A'
                                ultimos_eventos.append(f"  #{evt_num} | {evt_fecha} | {evt_db} dB")
            except:
                pass

        msg = EmailMessage()
        msg["From"] = cfg.get("SMTP_USER", "")
        msg["To"] = cfg.get("EMAIL_DESTINO", "")
        msg["Date"] = formatdate(localtime=True)
        msg["Subject"] = f"[EVIDENCIA #{num_registro:04d}] {'⚠️ PERTURBACIÓN GRAVE' if es_pert else '🔔 Evento detectado'} - {fecha_iso}"

        body = f"""EVIDENCIA FORENSE - Registro #{num_registro:04d}
═══════════════════════════════════════════════════════════════

FECHA/HORA CERTIFICADA: {fecha_iso}
UBICACIÓN: {meta.get('hostname', 'dispositivo')}
CLASIFICACIÓN: {'🔥 SILBATO - PERTURBACIÓN GRAVE' if es_pert else '🔔 Evento sospechoso'}

MÉTRICAS TÉCNICAS
─────────────────
Probabilidad ML: {prob:.2%} (umbral: 35%)
Intensidad RMS: {intensidad.get('db_rms', -100):+.1f} dB
Variación: {meta.get('delta_db', 0):+.1f} dB vs ambiente
Nivel: {intensidad.get('nivel', 'N/A')}
Peak: {intensidad.get('peak_amp', 0):.4f} ({intensidad.get('db_peak', -100):+.1f} dB)

"""
        # Agregar tabla de pitos si hay múltiples
        secuencia_info = meta.get('secuencia', {})
        pitos = secuencia_info.get('pitos_detectados', 0)
        if pitos > 1:
            body += f"""DETONACIONES EN SECUENCIA ({pitos} pitos detectados):
─────────────────────────────────────
"""
            pitos_detalle = secuencia_info.get('pitos_detalle', [])
            for i, p in enumerate(pitos_detalle, 1):
                body += f"  {i}. {p['ts']} | Prob: {p['prob']:.1%} | dB: {p['db']:+.1f}\n"
            body += "\n"

        body += f"""TRAZABILIDAD CRIPTOGRÁFICA
──────────────────────────
Hash SHA-256 (completo):
{cadena.get('hash_contenido', 'N/A')}

Hash Cadena de Custodia:
{cadena.get('hash_cadena', 'N/A')}

Evento Previo: #{cadena.get('numero', 0)-1 if cadena.get('numero', 0) > 1 else 'N/A'}
Primera Ejecución: {cadena.get('primera_ejecucion', 'N/A')}

HISTORIAL RECIENTE (últimos 5 eventos):
─────────────────────────────────────
"""
        if ultimos_eventos:
            body += "\n".join(ultimos_eventos)
        else:
            body += "  (No hay eventos anteriores)"

        body += f"""

ARCHIVOS ADJUNTOS ({len([a for a in archivos if Path(a).exists()])}):
────────────────────────────────
"""
        for a in archivos:
            if Path(a).exists():
                size = Path(a).stat().st_size
                body += f"  • {Path(a).name} ({size:,} bytes)\n"

        body += """
───────────────────────────────────────────────────────────────
Sistema Forense v7.0 | F1=0.7349 | 365 features | Perturbadores 2x
Validación: python3 auditoria/verificar_integridad.py
Inventario: evidencia/INVENTARIO_MAESTRO.csv
"""
        msg.set_content(body)

        # Adjuntar archivos con descripcion forense
        for a in archivos:
            if Path(a).exists():
                with open(a, "rb") as f:
                    data = f.read()
                ext = Path(a).suffix
                filename = Path(a).name

                if ext == ".wav":
                    msg.add_attachment(data, maintype="audio", subtype="wav", filename=filename)
                elif ext == ".png":
                    msg.add_attachment(data, maintype="image", subtype="png", filename=filename)
                elif ext == ".json":
                    msg.add_attachment(data, maintype="application", subtype="json", filename=filename)
                elif ext == ".csv":
                    msg.add_attachment(data, maintype="text", subtype="csv", filename=filename)
                elif ext == ".sig":
                    msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=filename)

        with smtplib.SMTP_SSL(cfg.get("SMTP_HOST", ""), int(cfg.get("SMTP_PORT", 465)), timeout=30) as smtp:
            smtp.login(cfg.get("SMTP_USER", ""), cfg.get("SMTP_PASS", ""))
            smtp.send_message(msg)
        log(f"[OK] Email forense enviado a {cfg.get('EMAIL_DESTINO', '')}")
        return "enviado_ok"
    except Exception as e:
        log(f"[ERROR] Email: {e}")
        return f"error:{e}"

# =============================================================================
# GRABADORA CONTINUA v8.0 - Hilo dedicado para cero pérdida de audio
# Fecha implementación: 2026-05-11
# Descripción: Graba audio 24/7 en micro-chunks de 100ms, elimina gap de ~556ms
# =============================================================================

def grabadora_continua(audio_queue, stop_event, chunk_ms=100):
    """
    Hilo dedicado que graba audio continuamente sin pausas.
    Escribe micro-chunks de chunk_ms (default 100ms) a la queue.
    Nunca se detiene, nunca pierde audio.
    FIX v8.0.14: Detección automática de ffmpeg zombie — si no produce archivos
    por 15s, lo mata y reinicia sin intervención del usuario.
    """
    log("[GRABADORA] Iniciando grabación continua 24/7...")
    log("[GRABADORA] FIX v8.0.14: Detección automática de zombie (15s sin audio)")

    # FIX v8.0.12: Sin reinicio preventivo — ffmpeg corre indefinidamente
    # El reinicio preventivo cortaba silbatos. Ahora ffmpeg corre todo el tiempo
    # y solo se reinicia si muere (detectado por poll) o por el usuario

    # Usar ffmpeg con output segmentado cada chunk_ms milisegundos
    # Formato: wav de 16-bit mono a 44100Hz
    cmd = [
        "ffmpeg", "-nostdin", "-loglevel", "error", "-y",
        "-f", "pulse", "-i", "default",
        "-ac", "1", "-ar", "44100", "-acodec", "pcm_s16le",
        "-f", "segment", "-segment_time", str(chunk_ms/1000.0),
        "-segment_format", "wav", "-reset_timestamps", "1",
        str(TMP / "continuous_%03d.wav")
    ]

    # FIX v8.0.16: Función para sincronizar con la posición real de ffmpeg
    # Usa glob UNA SOLA VEZ (al inicio o tras reinicio) para encontrar el índice actual
    def _sync_to_ffmpeg():
        """Encuentra el índice del archivo continuous_*.wav más reciente (por mtime).
        Se llama UNA VEZ al inicio y tras reinicio de ffmpeg. O(N stat) pero solo al inicio."""
        try:
            candidates = list(TMP.glob("continuous_*.wav"))
            if not candidates:
                return -1
            newest = max(candidates, key=lambda f: f.stat().st_mtime)
            return int(newest.stem.split("_")[1])
        except Exception:
            return -1

    chunk_counter = 0
    consecutive_failures = 0
    max_failures = 10  # Más tolerante
    proc = None  # Inicializar proc
    stderr_buffer = ""  # Buffer para stderr
    last_processed = -1  # último índice procesado
    zombie_check_last_file = 0.0  # FIX v8.0.14: timestamp del último archivo nuevo
    zombie_threshold = 15.0  # segundos sin audio nuevo → ffmpeg zombie

    def kill_ffmpeg_process(p):
        """
        Mata ffmpeg de forma segura en proot/Android.
        Usa process groups + pkill como fallback.
        NUNCA llama proc.wait() directamente — se congela en proot.
        """
        if p is None:
            return
        pgid = None
        try:
            pgid = os.getpgid(p.pid)
        except (ProcessLookupError, OSError):
            pgid = None

        # Intentar matar por process group primero
        if pgid:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, OSError):
                pass

        # Intentar kill directo (puede fallar en proot pero no bloquea)
        try:
            os.kill(p.pid, signal.SIGKILL)
        except (ProcessLookupError, OSError):
            pass

        # Fallback: usar subprocess para pkill de hijos
        try:
            subprocess.run(
                ["pkill", "-9", "--parent", str(p.pid)],
                capture_output=True, timeout=3
            )
        except Exception:
            pass

        # También matar cualquier ffmpeg zombie de pulse
        try:
            subprocess.run(
                ["pkill", "-9", "-f", "ffmpeg.*pulse.*continuous"],
                capture_output=True, timeout=3
            )
        except Exception:
            pass

    try:
        # Iniciar primer proceso ffmpeg con process group propio
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True  # FIX v8.0.11: process group propio
        )
        time.sleep(0.5)  # Esperar inicio
        # FIX v8.0.16: Sincronizar con posición real de ffmpeg (glob UNA VEZ)
        last_processed = _sync_to_ffmpeg()
        zombie_check_last_file = time.time()  # FIX v8.0.14: timer para detección zombie
        if last_processed >= 0:
            log(f"[GRABADORA] Sincronizado: último archivo continuo #{last_processed}")
        else:
            log(f"[GRABADORA] Esperando primer archivo de ffmpeg...")

        while not stop_event.is_set():
            # Heartbeat cada 10 segundos - watchdog usa esto
            if chunk_counter % 10 == 0:
                log(f"[GRABADORA] Heartbeat #{chunk_counter} - OK")

            # Verificar que ffmpeg inició correctamente
            if proc.poll() is not None:
                # Leer stderr acumulado
                if proc.stderr:
                    try:
                        stderr_buffer += proc.stderr.read().decode('utf-8', errors='replace')
                    except:
                        pass
                log(f"[GRABADORA] FATAL: ffmpeg murió. stderr: {stderr_buffer or 'sin stderr'}")
                consecutive_failures += 1

                if consecutive_failures >= max_failures:
                    log(f"[GRABADORA] FATAL: {max_failures} fallos. Esperando 10s...")
                    time.sleep(10)
                    consecutive_failures = 0

                # Reintentar
                time.sleep(1)
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    start_new_session=True
                )
                time.sleep(0.5)
                # FIX v8.0.16: Sincronizar tras reinicio (glob UNA VEZ)
                last_processed = _sync_to_ffmpeg()
                zombie_check_last_file = time.time()  # FIX v8.0.14
                log(f"[GRABADORA] ffmpeg reiniciado, sincronizado en índice {last_processed}")
                continue

            # FIX v8.0.15: Buscar archivos NUEVOS por índice, NO por glob+stat
            # glob() + max(stat()) en 6555+ archivos tarda 2.4s → grabadora no produce a tiempo
            # ffmpeg produce continuous_NNN.wav con índice secuencial 000-999 cada ~100ms
            # Solución: probar directamente el siguiente índice esperado (O(1), sin glob)
            chunk_path = None
            try:
                next_idx = (last_processed + 1) % 1000
                next_file = TMP / f"continuous_{next_idx:03d}.wav"

                if next_file.exists():
                    # Verificar que el archivo esté completo (ffmpeg ya cerró)
                    # Esperar brevemente para que ffmpeg termine de escribir
                    time.sleep(0.02)
                    size_before = next_file.stat().st_size
                    time.sleep(0.02)
                    size_after = next_file.stat().st_size
                    if size_before == size_after and size_before > 0:
                        chunk_path = next_file
                        last_processed = next_idx
                        zombie_check_last_file = time.time()
                    # Si el tamaño cambió, ffmpeg aún escribe → esperar próxima iteración
                elif time.time() - zombie_check_last_file > zombie_threshold:
                    # FIX v8.0.16: Antes de matar ffmpeg, intentar re-sincronizar
                    # Puede ser que ffmpeg ya pasó de largo el índice esperado
                    synced = _sync_to_ffmpeg()
                    if synced > last_processed:
                        # Estábamos desincronizados, ffmpeg va adelante
                        skipped = synced - last_processed
                        log(f"[GRABADORA] Re-sync: saltando {skipped} índices (estábamos en {last_processed}, ffmpeg en {synced})")
                        last_processed = synced
                        zombie_check_last_file = time.time()
                    else:
                        # ffmpeg realmente zombie — no produce archivos nuevos
                        log(f"[GRABADORA] FFMPEG ZOMBIE: sin archivo nueva por {time.time() - zombie_check_last_file:.0f}s — reiniciando")
                        kill_ffmpeg_process(proc)
                        proc = subprocess.Popen(
                            cmd,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE,
                            start_new_session=True
                        )
                        time.sleep(0.5)
                        last_processed = _sync_to_ffmpeg()
                        zombie_check_last_file = time.time()
            except Exception:
                pass

            if chunk_path:
                # Leer el chunk y ponerlo en la queue
                with open(chunk_path, "rb") as f:
                    audio_data = f.read()

                # FIX v8.0.9: Timestamp de CREACIÓN del archivo
                mtime = os.path.getmtime(chunk_path)
                chunk_dt = datetime.fromtimestamp(mtime, tz=ZoneInfo(TZ_NAME))
                chunk_ts = chunk_dt.strftime("%H%M%S_%f")[:-3]

                # Poner en queue con timeout - si está llena, saltar chunk viejo
                # FIX v8.0.13: queue.put con timeout para evitar bloqueo del hilo
                try:
                    audio_queue.put((chunk_path, audio_data, chunk_ts), block=True, timeout=1.0)
                    chunk_counter += 1
                except queue_module.Full:
                    # Queue llena - bucle ML atrasado, saltar este chunk
                    pass

                # FIX v8.0.6: Limpieza diferida conservadora - no borrar nada
                # ffmpeg reinicia cada 60s, así que dejamos que limpie naturalmente

            # Pequeña pausa para no consumir CPU
            time.sleep(0.05)

    except Exception as e:
        log(f"[GRABADORA] Error: {e}")
        if proc and proc.stderr:
            try:
                stderr_output = proc.stderr.read().decode('utf-8', errors='replace')
                log(f"[GRABADORA] stderr ffmpeg: {stderr_output}")
            except:
                pass
    finally:
        if proc:
            kill_ffmpeg_process(proc)
        log("[GRABADORA] Detenida")

# Variable global para control del hilo grabador
GRABADORA_THREAD = None
GRABADORA_QUEUE = None
GRABADORA_STOP_EVENT = None

def iniciar_grabadora_continua():
    """Inicia el hilo de grabación continua. Debe llamarse una vez al inicio."""
    global GRABADORA_THREAD, GRABADORA_QUEUE, GRABADORA_STOP_EVENT

    GRABADORA_QUEUE = queue_module.Queue(maxsize=500)  # 500 chunks = 50 segundos buffer
    GRABADORA_STOP_EVENT = threading.Event()

    GRABADORA_THREAD = threading.Thread(
        target=grabadora_continua,
        args=(GRABADORA_QUEUE, GRABADORA_STOP_EVENT),
        daemon=True,
        name="GrabadoraContinua"
    )
    GRABADORA_THREAD.start()
    log("[GRABADORA] Hilo ffmpeg activo exitosamente (pulse audio)")
    return GRABADORA_QUEUE

def detener_grabadora_continua():
    """Detiene el hilo de grabación continua."""
    global GRABADORA_STOP_EVENT
    if GRABADORA_STOP_EVENT:
        GRABADORA_STOP_EVENT.set()
        log("[GRABADORA] Señal de detención enviada")

# =============================================================================

def en_horario_activo():
    # Horario de monitoreo: 19:00 - 06:00 (13 horas)
    return datetime.now(ZoneInfo(TZ_NAME)).hour >= 19 or datetime.now(ZoneInfo(TZ_NAME)).hour < 6

def main():
    global RUNNING

    # === PROTECCION: Evitar multiples instancias ===
    PID_FILE = TMP / ".monitor.pid"

    # Verificar si hay instancia previa corriendo
    if PID_FILE.exists():
        try:
            old_pid = int(PID_FILE.read_text().strip())
            # Verificar si proceso existe (enviar señal 0)
            os.kill(old_pid, 0)
            log(f"[ERROR] Monitor ya esta corriendo (PID: {old_pid}). No se inicia.")
            sys.exit(1)
        except (ValueError, OSError, ProcessLookupError):
            # PID invalido o proceso no existe - continuar normal
            pass

    # Registrar PID actual
    PID_FILE.write_text(str(os.getpid()))

    # Limpiar archivos continuous viejos para evitar confusion de contadores
    for old_continuous in TMP.glob("continuous_*.wav"):
        old_continuous.unlink(missing_ok=True)
    for old_list in TMP.glob("lst_*.txt"):
        old_list.unlink(missing_ok=True)
    log("[OK] Archivos temporales continuous limpiados")

    # Registrar cleanup al salir
    def cleanup_pid():
        PID_FILE.unlink(missing_ok=True)
    import atexit
    atexit.register(cleanup_pid)

    # ================================================

    ensure_dirs()
    log("=" * 70)
    log(f"MONITOR FORENSE {VERSION}")
    log("FIX v8.0.12: Sin reinicio preventivo (cero pérdida de audio por cortes)")
    log("Ventana: 4 chunks pre + 3 post (~7s único, ~12s ráfaga)")
    log("Email: Tabla con TODOS los pitos | Gráfica: Marcadores por intensidad")
    log("FIX: Buffer preserva chunks | SOSP: max 20 | Features: 365 dim")
    log("Horario: 19:00-06:00 | Cadena de custodia activa")
    log("=" * 70)

    init_ml_model()
    cargar_cadena_custodia()  # CRITICO: Restaurar cadena de custodia
    cfg = dict(ENV_CACHE)
    log(f"Listo. Eventos previos: {CADENA['contador']}")

    # [v8.0] INICIAR GRABADORA CONTINUA - Cero pérdida de audio
    audio_queue = iniciar_grabadora_continua()
    log("[v8.0] Grabadora continua activa - Sin gaps de audio")

    log("Monitoreando... Ctrl+C para detener.")

    # Buffer circular para secuencias de silbatos
    chunk_buffer = []  # Lista de (wav_path, prob, db_rms)
    BUFFER_SIZE = CONFIG["buffer_chunks"]  # 4 chunks pre-detección (sin default)
    POST_SILBATO = CONFIG["post_silbato_chunks"]  # 3 chunks post sin actividad
    UMBRAL_SOSPECHOSO = CONFIG["umbral_sospechoso"]

    capturando_secuencia = False
    secuencia_chunks = []
    chunks_sin_actividad = 0
    prev_chunk = None

    while RUNNING:
        if not en_horario_activo():
            log("Fuera de horario (19:00-06:00). Esperando...")
            time.sleep(60)
            continue

        # MEDICIÓN TEMPORAL: Inicio de iteración completa
        t_iter_inicio = time.time_ns()

        # [v8.0] LEER DE GRABADORA CONTINUA - Acumular 10 chunks de 100ms = 1s
        t_grab_inicio = time.time_ns()
        micro_chunks = []
        chunk_ts_real = None  # FIX v8.0.13: timestamp real de grabación
        try:
            # Acumular 10 micro-chunks de 100ms cada uno = 1 segundo total
            for i in range(10):
                chunk_path, chunk_data, chunk_ts = audio_queue.get(timeout=2.0)
                micro_chunks.append((chunk_path, chunk_data))
                if chunk_ts_real is None:
                    chunk_ts_real = chunk_ts  # Timestamp del primer micro-chunk
        except queue_module.Empty:
            log("[ERROR] Grabadora continua no entregó audio")
            time.sleep(0.1)
            continue

        # FIX v8.0.13: Usar hora real de grabación del chunk, no hora de proceso
        ts_short = chunk_ts_real[:6]  # "HHMMSS" del audio real
        cur_chunk = TMP / f"chk_{ts_short}.wav"

        # Concatenar micro-chunks en un chunk de 1 segundo
        if len(micro_chunks) == 10:
            # Usar ffmpeg para concatenar los 10 micro-chunks
            list_file = TMP / f"lst_{ts_short}.txt"
            with open(list_file, "w") as f:
                for path, _ in micro_chunks:
                    f.write(f"file '{path.resolve()}'\n")

            concat_cmd = [
                "ffmpeg", "-nostdin", "-y", "-f", "concat", "-safe", "0",
                "-i", str(list_file), "-c", "copy", str(cur_chunk)
            ]
            try:
                subprocess.run(concat_cmd, check=True, capture_output=True, timeout=5)
                list_file.unlink(missing_ok=True)
            except Exception as e:
                log(f"[ERROR] Concatenando chunks: {e}")
                continue
        else:
            continue

        t_grab_fin = time.time_ns()
        t_grab_ms = (t_grab_fin - t_grab_inicio) / 1_000_000

        # MEDICIÓN: Tiempo de ML
        t_ml_inicio = time.time_ns()
        prediction = predict_ml(cur_chunk)
        t_ml_fin = time.time_ns()
        t_ml_ms = (t_ml_fin - t_ml_inicio) / 1_000_000
        if "error" in prediction:
            log(f"[{ts_short}] ERROR: {prediction['error']}")
            if prev_chunk and Path(prev_chunk).exists():
                Path(prev_chunk).unlink(missing_ok=True)
            prev_chunk = cur_chunk
            # LOG TIMING
            t_iter_fin = time.time_ns()
            t_total_ms = (t_iter_fin - t_iter_inicio) / 1_000_000
            t_overhead_ms = t_total_ms - t_grab_ms
            log(f"[TIMING] Grabación: {t_grab_ms:.0f}ms | ML: {t_ml_ms:.0f}ms | Total: {t_total_ms:.0f}ms | OVERHEAD: {t_overhead_ms:.0f}ms")
            continue

        prob = prediction["prob_silbato"]
        conf = prediction["confidence"]
        db_cur = calcular_db_rms(cur_chunk)
        log(f"[{ts_short}] ML -> Prob: {prob:.3f} | dB: {db_cur:+.1f}")

        # === MODO CAPTURA DE SECUENCIA ===
        if capturando_secuencia:
            # Agregar chunk a la secuencia
            secuencia_chunks.append((cur_chunk, prob, db_cur, ts_short))

            # FIX v8.0.2: Cierre de secuencia robusto - evita bloqueo por ruido persistente
            # Condición 1: Silencio post-detección (prob < 0.20 por N chunks consecutivos)
            # Condición 2: Límite máximo de seguridad (20 chunks = ~20s) - evita secuencias infinitas
            MAX_SECUENCIA_CHUNKS = 20  # Límite absoluto de seguridad

            if len(secuencia_chunks) >= MAX_SECUENCIA_CHUNKS:
                # Forzar cierre por límite de tiempo - hay actividad persistente
                log(f"[{ts_short}] FIN SECUENCIA FORZADO | {len(secuencia_chunks)} chunks (límite {MAX_SECUENCIA_CHUNKS})")
                capturando_secuencia = False
            elif prob < 0.20:
                chunks_sin_actividad += 1
                if chunks_sin_actividad >= POST_SILBATO:
                    # Cierre normal por silencio
                    capturando_secuencia = False
                    log(f"[{ts_short}] FIN SECUENCIA | {len(secuencia_chunks)} chunks")
            else:
                chunks_sin_actividad = 0  # Resetear contador si hay actividad

            # Procesar secuencia si se cerró (normal o forzado)
            if not capturando_secuencia:
                # === DEBUG: Ver contenido exacto de secuencia_chunks ===
                for i, c in enumerate(secuencia_chunks):
                    log(f"[DEBUG] Chunk #{i}: ts={c[3]}, prob={c[1]:.3f}, dB={c[2]:+.1f}")

                # === EXTRAER TODOS LOS PITOS DE LA SECUENCIA ===
                # Un "pito" es un chunk con prob >= 0.20
                pitos = [(c[1], c[2], c[3], c[0]) for c in secuencia_chunks if c[1] >= 0.20]

                if not pitos:
                    log("[ADVERTENCIA] No hay pitos reales (prob>=0.20) en la secuencia")
                    # Fallback: usar todo el secuencia_chunks
                    pitos = [(c[1], c[2], c[3], c[0]) for c in secuencia_chunks]

                # Encontrar el pito MÁS FUERTE (máximo dB entre los pitos reales)
                mas_fuerte = max(pitos, key=lambda x: x[1])  # x[1] = dB
                db_max = mas_fuerte[1]
                prob_max = mas_fuerte[0]
                ts_fuerte = mas_fuerte[2]
                log(f"[DEBUG] mas_fuerte: ts={ts_fuerte}, prob={prob_max:.3f}, dB={db_max:+.1f} (de {len(pitos)} pitos)")

                # Ordenar pitos por timestamp para el reporte (orden cronológico forense)
                pitos.sort(key=lambda x: x[2])  # Ordenar por timestamp (índice 2)

                # Concatenar TODOS los chunks de la secuencia
                evidencia = TMP / f"ev_sec_{ts_fuerte}.wav"
                lista_wavs = [c[0] for c in secuencia_chunks]

                if concatenar_wavs(lista_wavs, evidencia):
                        # Guardar como EVT
                        CADENA["contador"] += 1
                        num = CADENA["contador"]
                        hash_anterior = CADENA.get("ultimo_hash", "0"*64)
                        delta = round(db_max - secuencia_chunks[0][2], 2)
                        nombre = f"EVT{num:04d}_{ts_fuerte}_ML{prob_max:.3f}_dB{db_max:+.1f}_SEQ{len(secuencia_chunks)}ch_PITOS{len(pitos)}"
                        final_wav = DIR_AUD / f"{nombre}.wav"
                        shutil.move(str(evidencia), str(final_wav))

                        # Espectrograma con marcadores de pitos
                        png_path = DIR_AUD / f"{nombre}.png"
                        pitos_info = [{"ts": p[2], "prob": p[0], "db": p[1]} for p in pitos]
                        generar_espectrograma(final_wav, png_path, f"SILBATO #{num:04d} | SEC{len(secuencia_chunks)}ch | {len(pitos)} PITOS | MAX:{db_max:+.1f}dB", pitos_info=pitos_info)

                        # Hashes
                        hash_cont = sha256_file(final_wav)
                        hash_cadena = hashlib.sha256((hash_anterior + hash_cont).encode()).hexdigest()
                        CADENA["ultimo_hash"] = hash_cadena
                        guardar_cadena_custodia()  # CRITICO: Persistir immediately después de actualizar cadena

                        # Intensidad del archivo completo
                        intensidad = calcular_intensidad_maxima(final_wav)

                        # FIX v8.0.4: Timestamp basado en hora real del silbato (ts_fuerte), no en hora de procesamiento
                        # ts_fuerte ej: "231027" → "2026-05-11T23:10:27-0500"
                        # Si la hora del silbato es > hora actual, asume que cruzó medianoche (usar fecha de ayer)
                        ahora = datetime.now(ZoneInfo(TZ_NAME))
                        fecha_sistema = ahora.strftime("%Y%m%d")
                        hh = ts_fuerte[:2]
                        mm = ts_fuerte[2:4]
                        ss = ts_fuerte[4:6]
                        hora_silbato = int(hh) * 10000 + int(mm) * 100 + int(ss)
                        hora_sistema = ahora.hour * 10000 + ahora.minute * 100 + ahora.second
                        # Si silbato fue "después" en hora pero sistema dice que es antes → cruzó medianoche
                        if hora_silbato > hora_sistema + 100:  # +100 para margen de procesamiento
                            # Usar fecha de ayer
                            ayer = ahora - timedelta(days=1)
                            fecha_silbato = ayer.strftime("%Y%m%d")
                        else:
                            fecha_silbato = fecha_sistema
                        timestamp_real = f"{fecha_silbato[:4]}-{fecha_silbato[4:6]}-{fecha_silbato[6:8]}T{hh}:{mm}:{ss}-0500"

                        meta = {
                            "sistema": "MONITOR_FORENSE_v7.1_SECUENCIA",
                            "version": VERSION,
                            "hostname": socket.gethostname(),
                            "timestamp": timestamp_real,  # FIX: Hora exacta del silbato, no del procesamiento
                            "ml_prediction": {"prob_silbato": prob_max, "confidence": 1.0 - (1.0 - prob_max)**2},
                            "db_previo": secuencia_chunks[0][2],
                            "db_trigger": db_max,
                            "db_posterior": secuencia_chunks[-1][2],
                            "delta_db": delta,
                            "intensidad": intensidad,
                            "secuencia": {
                                "chunks_totales": len(secuencia_chunks),
                                "chunk_fuerte_ts": ts_fuerte,
                                "db_max": db_max,
                                "prob_max": prob_max,
                                "pitos_detectados": len(pitos),
                                "pitos_detalle": [{"prob": p[0], "db": p[1], "ts": p[2]} for p in pitos]
                            },
                            "cadena": {
                                "numero": num,
                                "hash_contenido": hash_cont,
                                "hash_cadena": hash_cadena,
                                "hash_anterior": hash_anterior,
                                "primera_ejecucion": CADENA["primera_ejecucion"]
                            },
                            "archivos": {
                                "audio": f"{nombre}.wav",
                                "espectrograma": f"{nombre}.png",
                                "metadata": f"{nombre}.json"
                            }
                        }

                        # Guardar metadata
                        json_path = DIR_AUD / f"{nombre}.json"
                        generar_metadata_completa(final_wav, meta)

                        # Firmar
                        hash_sig_wav, sig_wav = firmar_archivo(final_wav)
                        hash_sig_json, sig_json = firmar_archivo(json_path)

                        # Inventario
                        inventario_data = {
                            'numero_registro': num,
                            'fecha_hora': timestamp_real,  # FIX v8.0.4: Hora exacta del silbato
                            'archivo_audio': f"{nombre}.wav",
                            'hash_audio': hash_cont,
                            'archivo_json': f"{nombre}.json",
                            'hash_json': sha256_file(json_path),
                            'archivo_png': f"{nombre}.png",
                            'hash_png': sha256_file(png_path) if png_path.exists() else 'N/A',
                            'firma_audio': hash_sig_wav if hash_sig_wav else 'N/A',
                            'firma_json': hash_sig_json if hash_sig_json else 'N/A',
                            'probabilidad_ml': round(prob_max, 6),
                            'db_rms': db_max,
                            'hash_cadena': hash_cadena,
                            'hash_anterior': hash_anterior,
                            'es_perturbador': intensidad.get('es_perturbador', False),
                            'secuencia_chunks': len(secuencia_chunks)
                        }
                        actualizar_inventario_maestro(inventario_data)

                        # Email con TODOS los archivos
                        archivos_envio = [final_wav, png_path, json_path]
                        if sig_wav and Path(sig_wav).exists():
                            archivos_envio.append(sig_wav)
                        if sig_json and Path(sig_json).exists():
                            archivos_envio.append(sig_json)

                        enviar_email(cfg, archivos_envio, meta)
                        log(f"[INFO] Email enviado - EVT #{num:04d} | {len(secuencia_chunks)} chunks | {len(pitos)} PITOS | MAX: {db_max:+.1f} dB")

                        # Auto-subida a Hugging Face Space
                        try:
                            subir_a_huggingface(nombre, final_wav, png_path, json_path, inventario_data)
                            log(f"[HF] EVT #{num:04d} subido a Hugging Face Space")
                        except Exception as e:
                            log(f"[HF] Error subiendo EVT #{num:04d}: {e}")

                        # FIX v8.0.5: Auto-commit y push a GitHub después de cada evento
                        # FIX v8.0.7: Verificar returncode de cada comando git
                        try:
                            result = subprocess.run(
                                ["git", "add", "evidencia/INVENTARIO_MAESTRO.csv"],
                                cwd=BASE, capture_output=True, text=True, timeout=10
                            )
                            if result.returncode != 0:
                                log(f"[GIT] Error add: {result.stderr}")
                                raise Exception(result.stderr)

                            result = subprocess.run(
                                ["git", "commit", "-m", f"EVT{num:04d} capturado - {timestamp_real} | {db_max:+.1f}dB | {len(pitos)} pitos"],
                                cwd=BASE, capture_output=True, text=True, timeout=10
                            )
                            if result.returncode != 0:
                                log(f"[GIT] Error commit: {result.stderr}")
                                raise Exception(result.stderr)

                            result = subprocess.run(
                                ["git", "push", "origin", "main"],
                                cwd=BASE, capture_output=True, text=True, timeout=30
                            )
                            if result.returncode != 0:
                                log(f"[GIT] Error push: {result.stderr}")
                                raise Exception(result.stderr)

                            log(f"[GIT] EVT #{num:04d} commiteado y subido a GitHub")
                        except Exception as e:
                            log(f"[GIT] Error en commit/push EVT #{num:04d}: {e}")

                # Limpiar chunks de la secuencia (ya fueron guardados/copiados)
                for chunk_data in secuencia_chunks:
                    cleanup_chunk(chunk_data[0], chunk_buffer, secuencia_chunks)
                # Limpiar buffer
                secuencia_chunks = []
                chunks_sin_actividad = 0

            if prev_chunk and Path(prev_chunk).exists() and not chunk_en_uso(prev_chunk, chunk_buffer, secuencia_chunks):
                Path(prev_chunk).unlink(missing_ok=True)
            prev_chunk = cur_chunk
            # LOG TIMING (en modo captura de secuencia)
            t_iter_fin = time.time_ns()
            t_total_ms = (t_iter_fin - t_iter_inicio) / 1_000_000
            t_overhead_ms = t_total_ms - t_grab_ms
            log(f"[TIMING] Grabación: {t_grab_ms:.0f}ms | ML: {t_ml_ms:.0f}ms | Total: {t_total_ms:.0f}ms | OVERHEAD: {t_overhead_ms:.0f}ms")
            continue

        # === MODO NORMAL (no capturando secuencia) ===

        # Umbral - Descartar solo ruido absoluto
        if prob < 0.12:
            log(f"[{ts_short}] DESCARTADO")
            cleanup_chunk(prev_chunk, chunk_buffer, secuencia_chunks)
            prev_chunk = cur_chunk
            # LOG TIMING
            t_iter_fin = time.time_ns()
            t_total_ms = (t_iter_fin - t_iter_inicio) / 1_000_000
            t_overhead_ms = t_total_ms - t_grab_ms
            log(f"[TIMING] Grabación: {t_grab_ms:.0f}ms | ML: {t_ml_ms:.0f}ms | Total: {t_total_ms:.0f}ms | OVERHEAD: {t_overhead_ms:.0f}ms")
            continue

        # === PRE-SILBATO (0.12 <= prob < 0.20) → Solo buffer, no guardar ===
        if prob < 0.20:
            log(f"[{ts_short}] PRE-SILBATO: {prob:.3f} | dB: {db_cur:+.1f}")
            chunk_buffer.append((cur_chunk, prob, db_cur, ts_short))
            if len(chunk_buffer) > BUFFER_SIZE:
                old = chunk_buffer.pop(0)
                cleanup_chunk(old[0], chunk_buffer, secuencia_chunks)
            cleanup_chunk(prev_chunk, chunk_buffer, secuencia_chunks)
            prev_chunk = cur_chunk
            # LOG TIMING
            t_iter_fin = time.time_ns()
            t_total_ms = (t_iter_fin - t_iter_inicio) / 1_000_000
            t_overhead_ms = t_total_ms - t_grab_ms
            log(f"[TIMING] Grabación: {t_grab_ms:.0f}ms | ML: {t_ml_ms:.0f}ms | Total: {t_total_ms:.0f}ms | OVERHEAD: {t_overhead_ms:.0f}ms")
            continue

        # === SOSPECHOSO (0.20 <= prob < 0.35) → Guardar por prudencia ===
        if prob < CONFIG["umbral_probabilidad"]:
            log(f"[{ts_short}] SOSPECHOSO: {prob:.3f} | dB: {db_cur:+.1f}")
            # Guardar SOSP con límite (max 20 por sesión)
            sosp_count = len(list(DIR_SOS.glob("SOSP_*.wav")))
            if sosp_count < 20:
                nombre_sosp = f"SOSP_{ts_short}_ML{prob:.3f}_dB{db_cur:+.1f}"
                sosp_path = DIR_SOS / f"{nombre_sosp}.wav"
                shutil.copy(str(cur_chunk), str(sosp_path))
                log(f"   → Guardado (SOSP #{sosp_count+1}/20)")
            else:
                log(f"   → SKIP (límite 20 SOSP alcanzado)")
            cleanup_chunk(prev_chunk, chunk_buffer, secuencia_chunks)
            prev_chunk = cur_chunk
            # LOG TIMING
            t_iter_fin = time.time_ns()
            t_total_ms = (t_iter_fin - t_iter_inicio) / 1_000_000
            t_overhead_ms = t_total_ms - t_grab_ms
            log(f"[TIMING] Grabación: {t_grab_ms:.0f}ms | ML: {t_ml_ms:.0f}ms | Total: {t_total_ms:.0f}ms | OVERHEAD: {t_overhead_ms:.0f}ms")
            continue

        # === SILBATO CONFIRMADO (prob >= 0.35) → INICIAR captura de secuencia ===
        log(f"[{ts_short}] SILBATO DETECTADO - Iniciando captura de secuencia...")
        log(f"[{ts_short}] Buffer actual: {len(chunk_buffer)} chunks | dB: {db_cur:+.1f}")
        capturando_secuencia = True
        chunks_sin_actividad = 0

        # Incluir chunks del buffer (contexto ANTES del silbato)
        secuencia_chunks = list(chunk_buffer)
        for i, c in enumerate(secuencia_chunks):
            log(f"[BUFFER] #{i}: ts={c[3]}, prob={c[1]:.3f}, dB={c[2]:+.1f}")
        # Agregar chunk actual
        secuencia_chunks.append((cur_chunk, prob, db_cur, ts_short))
        log(f"[ACTUAL] ts={ts_short}, prob={prob:.3f}, dB={db_cur:+.1f}")

        cleanup_chunk(prev_chunk, chunk_buffer, secuencia_chunks)
        prev_chunk = cur_chunk
        # LOG TIMING (silbato detectado - inicia captura)
        t_iter_fin = time.time_ns()
        t_total_ms = (t_iter_fin - t_iter_inicio) / 1_000_000
        t_overhead_ms = t_total_ms - t_grab_ms
        log(f"[TIMING] Grabación: {t_grab_ms:.0f}ms | ML: {t_ml_ms:.0f}ms | Total: {t_total_ms:.0f}ms | OVERHEAD: {t_overhead_ms:.0f}ms")
        continue

def handle_signal(s, f):
    global RUNNING
    RUNNING = False

signal.signal(signal.SIGINT, handle_signal)
signal.signal(signal.SIGTERM, handle_signal)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as e:
        log(f"FATAL: {e}")
        raise
    finally:
        detener_grabadora_continua()
        log("[v8.0.12] Sistema detenido correctamente")
