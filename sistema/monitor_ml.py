#!/usr/bin/env python3
"""
MONITOR FORENSE v6.4 - Sistema de Monitoreo Acústico Judicial
F1: 0.8006 | Corpus: 95 positivos + 388 negativos | Horario: 19:00-06:00 Bogotá
Validado con K-Fold Cross Validation | Features: 184 (MFCCs + Espectral + Temporal)
"""

import csv, hashlib, json, math, os, shutil, signal, smtplib, subprocess, sys, time, traceback, wave, struct
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path
from zoneinfo import ZoneInfo
import pickle, numpy as np

sys.path.insert(0, str(Path.home() / "sonido-monitor"))
from detector import extract_features as detector_extract, score_match
from sistema.detector_ml.features_exquisitos import extract_features_exquisitos, features_to_vector
from auditoria.firma_digital import sha256_file, firmar_archivo, actualizar_inventario_maestro, generar_metadata_completa
import socket

VERSION = "6.4_FUNDACIONAL_95POS_388NEG_F1_8006"
BASE = Path.home() / "sonido-monitor"
CODE = BASE / "sistema"
ENV_FILE = BASE / "sistema" / "config" / "gmail.env"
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
ML_MODEL_PATH = BASE / "sistema" / "detector_ml" / "modelo_v6_4_fundacional.pkl"

# Umbrales calibrados para modelo v6.4 (F1=0.8006, mejor generalización)
# - Descartado: < 0.35 (ruido ambiente)
# - Sospechoso: 0.35 - 0.65 (guardar para revisión)
# - Silbato: >= 0.65 (alerta + firma digital)
CONFIG = {"umbral_probabilidad": 0.65, "chunk_segundos": 1.0, "framerate": 44100}
RUNNING = True
CADENA = {"ultimo_hash": "0"*64, "contador": 0, "primera_ejecucion": START_TIME}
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

def generar_espectrograma(wav_path, output_path, titulo, es_forense=True):
    """Genera espectrograma forense de alta calidad"""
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
    """Envía email con formato forense completo para tribunal"""
    try:
        pred = meta['ml_prediction']
        prob, conf = pred['prob_silbato'], pred['confidence']
        intensidad = meta.get('intensidad', {})
        es_pert = intensidad.get('es_perturbador', False)
        nivel = intensidad.get('nivel', 'NORMAL')
        cadena = meta.get('cadena', {})

        num_registro = cadena.get('numero', 0)
        fecha_iso = meta.get('timestamp', 'N/A')

        msg = EmailMessage()
        msg["From"] = cfg.get("SMTP_USER", "")
        msg["To"] = cfg.get("EMAIL_DESTINO", "")
        msg["Date"] = formatdate(localtime=True)

        if es_pert:
            msg["Subject"] = f"[Registro forense #{num_registro}] Perturbacion acustica nocturna"
        else:
            msg["Subject"] = f"[Registro forense #{num_registro}] Evento acustico detectado"

        body = f"""Se remite registro forense de perturbacion acustica nocturna correspondiente a un evento detectado, documentado y preservado mediante el sistema de monitoreo tecnico implementado para la observacion sistematica de esta clase de incidencias.

La presente constancia reune en un solo asiento los datos de identificacion temporal del evento, sus metricas acusticas relevantes, la evaluacion comparativa frente a las firmas de referencia configuradas y los elementos de trazabilidad, integridad criptografica y conservacion disponibles para su verificacion posterior.

Referencia del registro: {num_registro}
Fecha y hora del registro: {fecha_iso}
Equipo de captura: {meta.get('hostname', 'localhost')}

Evaluacion comparativa
Coincidencia con firma positiva: {pred.get('score_pos_orig', 0):.6f}
Coincidencia con firma negativa: {pred.get('score_neg_orig', 0):.6f}
Probabilidad ML (silbato): {prob:.6f}
Confianza de prediccion: {conf:.6f}

Indicadores acusticos del evento
Nivel previo: {meta.get('db_previo', -100):.2f} dBFS
Nivel del evento: {meta.get('db_trigger', -100):.2f} dBFS
Nivel posterior: {meta.get('db_posterior', -100):.2f} dBFS
Variacion registrada: {meta.get('delta_db', 0):+.2f} dB
Intensidad RMS: {intensidad.get('db_rms', -100):.2f} dB
Intensidad Peak: {intensidad.get('db_peak', -100):.2f} dB
Nivel de perturbacion: {nivel}
{'⚠️ PERTURBACION GRAVE DETECTADA' if es_pert else 'Nivel dentro de parametros normales'}

Elementos de trazabilidad
Hash de contenido: {cadena.get('hash_contenido', 'N/A')}
Hash encadenado: {cadena.get('hash_cadena', 'N/A')}
Hash anterior: {cadena.get('hash_anterior', 'N/A')}

Documentos y soportes adjuntos
{chr(10).join(['- ' + Path(a).name + ' | SHA-256: ' + sha256_file(Path(a))[:32] + '...' for a in archivos if Path(a).exists()])}

La presente comunicacion se emite como constancia tecnica automatizada del evento registrado y de los soportes asociados a su identificacion, conservacion y verificacion.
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

def en_horario_activo():
    return datetime.now(ZoneInfo(TZ_NAME)).hour >= 19 or datetime.now(ZoneInfo(TZ_NAME)).hour < 6

def main():
    global RUNNING
    ensure_dirs()
    log("=" * 70)
    log(f"MONITOR FORENSE {VERSION}")
    log("F1: 0.8006 | Horario: 19:00-06:00 | Cadena de custodia activa")
    log("=" * 70)
    
    init_ml_model()
    cfg = dict(ENV_CACHE)
    log(f"Listo. Eventos previos: {CADENA['contador']}")
    log("Monitoreando... Ctrl+C para detener.")
    
    prev_chunk = None
    
    while RUNNING:
        if not en_horario_activo():
            log("Fuera de horario (19:00-06:00). Esperando...")
            time.sleep(60)
            continue
        
        ts_short = datetime.now(ZoneInfo(TZ_NAME)).strftime("%H%M%S")
        cur_chunk = TMP / f"chk_{ts_short}.wav"
        
        if not grabar_chunk(cur_chunk, CONFIG["chunk_segundos"]):
            time.sleep(0.5)
            continue
        
        prediction = predict_ml(cur_chunk)
        if "error" in prediction:
            log(f"[{ts_short}] ERROR: {prediction['error']}")
            prev_chunk = cur_chunk
            continue
        
        prob = prediction["prob_silbato"]
        conf = prediction["confidence"]
        log(f"[{ts_short}] ML -> Prob: {prob:.3f} (conf: {conf:.3f})")
        
        # Umbral descartado ajustado para v6.4 (mejor separación ruido/silbato)
        if prob < 0.35:
            log(f"[{ts_short}] DESCARTADO")
            if prev_chunk and Path(prev_chunk).exists():
                Path(prev_chunk).unlink(missing_ok=True)
            prev_chunk = cur_chunk
            continue

        if prob < CONFIG["umbral_probabilidad"]:
            log(f"[{ts_short}] SOSPECHOSO: {prob:.3f}")
            post = TMP / f"sosp_post_{ts_short}.wav"
            grabar_chunk(post, CONFIG["chunk_segundos"])
            db_prev = calcular_db_rms(prev_chunk) if prev_chunk else -100.0
            db_cur = calcular_db_rms(cur_chunk)
            delta = round(db_cur - db_prev, 2)
            evidencia = TMP / f"sosp_ev_{ts_short}.wav"
            if concatenar_wavs([prev_chunk, cur_chunk, post], evidencia):
                nombre = f"SOSP_{ts_short}_ML{prob:.3f}_dB{delta:+.1f}"
                final_wav = DIR_SOS / f"{nombre}.wav"
                shutil.move(str(evidencia), str(final_wav))
                generar_espectrograma(final_wav, DIR_SOS / f"{nombre}.png", f"SOSPECHOSO {prob:.1%}")
            if prev_chunk and Path(prev_chunk).exists():
                Path(prev_chunk).unlink(missing_ok=True)
            prev_chunk = cur_chunk
            continue
        
        # SILBATO CONFIRMADO - Procesamiento forense completo
        log(f"[{ts_short}] SILBATO: {prob:.3f}")
        post = TMP / f"post_{ts_short}.wav"
        grabar_chunk(post, CONFIG["chunk_segundos"])

        db_prev = calcular_db_rms(prev_chunk) if prev_chunk else -100.0
        db_cur = calcular_db_rms(cur_chunk)
        db_post = calcular_db_rms(post)
        delta = round(db_cur - db_prev, 2)

        evidencia = TMP / f"ev_{ts_short}.wav"
        if not concatenar_wavs([prev_chunk, cur_chunk, post], evidencia):
            prev_chunk = cur_chunk
            continue

        CADENA["contador"] += 1
        num = CADENA["contador"]
        hash_anterior = CADENA.get("ultimo_hash", "0"*64)
        nombre = f"EVT{num:04d}_{ts_short}_ML{prob:.3f}_dB{delta:+.1f}"
        final_wav = DIR_AUD / f"{nombre}.wav"
        shutil.move(str(evidencia), str(final_wav))

        # Generar espectrograma forense
        png_path = DIR_AUD / f"{nombre}.png"
        generar_espectrograma(final_wav, png_path, f"SILBATO #{num:04d} - Registro Forense")

        # Calcular hashes criptográficos
        hash_cont = sha256_file(final_wav)
        hash_cadena = hashlib.sha256((hash_anterior + hash_cont).encode()).hexdigest()
        CADENA["ultimo_hash"] = hash_cadena

        # Calcular intensidad acústica
        intensidad = calcular_intensidad_maxima(final_wav)

        # Metadata forense completa
        meta = {
            "sistema": "MONITOR_FORENSE_v6.4",
            "version": VERSION,
            "hostname": socket.gethostname(),
            "timestamp": datetime.now(ZoneInfo(TZ_NAME)).strftime("%Y-%m-%dT%H:%M:%S%z"),  # ISO 8601 con offset -0500
            "ml_prediction": prediction,
            "db_previo": db_prev,
            "db_trigger": db_cur,
            "db_posterior": db_post,
            "delta_db": delta,
            "intensidad": intensidad,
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

        # Guardar metadata JSON forense
        json_path = DIR_AUD / f"{nombre}.json"
        generar_metadata_completa(final_wav, meta)

        # Firmar digitalmente archivos (GPG)
        hash_sig_wav, sig_wav = firmar_archivo(final_wav)
        hash_sig_json, sig_json = firmar_archivo(json_path)

        # Actualizar inventario maestro forense
        inventario_data = {
            'numero_registro': num,
            'fecha_hora': meta['timestamp'],
            'archivo_audio': f"{nombre}.wav",
            'hash_audio': hash_cont,
            'archivo_json': f"{nombre}.json",
            'hash_json': sha256_file(json_path),
            'archivo_png': f"{nombre}.png",
            'hash_png': sha256_file(png_path) if png_path.exists() else 'N/A',
            'firma_audio': hash_sig_wav if hash_sig_wav else 'N/A',
            'firma_json': hash_sig_json if hash_sig_json else 'N/A',
            'probabilidad_ml': round(prob, 6),
            'db_rms': intensidad.get('db_rms', -100),
            'hash_cadena': hash_cadena,
            'hash_anterior': hash_anterior,
            'es_perturbador': intensidad.get('es_perturbador', False)
        }
        actualizar_inventario_maestro(inventario_data)

        # Preparar lista de archivos para email/inventario
        archivos_envio = [final_wav, png_path, json_path]
        if sig_wav and Path(sig_wav).exists():
            archivos_envio.append(sig_wav)
        if sig_json and Path(sig_json).exists():
            archivos_envio.append(sig_json)

        # Solo enviar email si es perturbación acústica grave
        if intensidad.get("es_perturbador", False):
            enviar_email(cfg, archivos_envio, meta)
            log(f"[INFO] Email forense enviado - Perturbación grave #{num:04d}")
        else:
            log(f"[INFO] Evento forense #{num:04d} guardado localmente")
        
        if prev_chunk and Path(prev_chunk).exists():
            Path(prev_chunk).unlink(missing_ok=True)
        prev_chunk = post
    
    log("Sistema detenido.")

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
