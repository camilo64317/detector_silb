#!/usr/bin/env python3
"""
WATCHDOG v1.1 - Vigila el monitor forense y lo reinicia si se congela
Detecta:
  - Log file sin actualizacion por > 3 minutos
  - No se crean continuous_*.wav por > 2 minutos
  - PID file existe pero proceso muerto

El monitor (monitor_ml.py) tiene reinicio preventivo cada 60s que evita
la mayoria de congelamientos. El watchdog actua como respaldo adicional.

FIX v1.1: Kill por PID individual + cleanup de ffmpeg zombie en proot
"""
import os, sys, time, subprocess
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ_NAME = "America/Bogota"
BASE = Path.home() / "sonido-monitor"
TMP = BASE / "sistema" / "tmp"
LOGS = BASE / "sistema" / "logs"
PID_FILE = TMP / ".monitor.pid"
LOG_FILE = LOGS / "maestro_ml.log"
MONITOR_SCRIPT = BASE / "sistema" / "monitor_ml.py"

# Umbrales
MAX_LOG_SILENCE_MINUTES = 3  # Log sin actualizar por > 3 min = congelado
MAX_NO_WAV_MINUTES = 2       # No hay continuous_*.wav por > 2 min = congelado
CHECK_INTERVAL_SECONDS = 30  # Revisar cada 30 segundos

def log(msg):
    ts = datetime.now(ZoneInfo(TZ_NAME)).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}")
    sys.stdout.flush()

def get_pid_from_file():
    """Lee PID del archivo, retorna None si no existe o es inválido"""
    if not PID_FILE.exists():
        return None
    try:
        return int(PID_FILE.read_text().strip())
    except (ValueError, OSError):
        return None

def process_is_running(pid):
    """Verifica si proceso con PID está corriendo"""
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False

def get_last_log_time():
    """Obtiene timestamp de última entrada en log"""
    if not LOG_FILE.exists():
        return None
    try:
        # Leer últimas 10 líneas del log
        result = subprocess.run(
            ["tail", "-10", str(LOG_FILE)],
            capture_output=True, text=True
        )
        if not result.stdout.strip():
            return None

        # Buscar timestamp en formato YYYY-MM-DD HH:MM:SS
        for line in reversed(result.stdout.strip().split('\n')):
            if line.startswith("20"):  # Formato año
                parts = line.split("]")
                if len(parts) >= 1:
                    ts_str = parts[0].replace("[", "")
                    try:
                        dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
                        dt = dt.replace(tzinfo=ZoneInfo(TZ_NAME))
                        return dt
                    except:
                        pass
        return None
    except Exception as e:
        log(f"Error leyendo log: {e}")
        return None

def get_newest_continuous_time():
    """Obtiene timestamp del continuous_*.wav más reciente"""
    try:
        continuous_files = list(TMP.glob("continuous_*.wav"))
        if not continuous_files:
            return None

        newest = max(continuous_files, key=lambda f: f.stat().st_mtime)
        mtime = newest.stat().st_mtime
        return datetime.fromtimestamp(mtime, tz=ZoneInfo(TZ_NAME))
    except Exception as e:
        log(f"Error leyendo continuous: {e}")
        return None

def kill_monitor():
    """Mata el proceso monitor y limpia PID file (FIX v1.1: kill directo + cleanup ffmpeg)"""
    pid = get_pid_from_file()
    if pid and process_is_running(pid):
        log(f"Matando proceso monitor {pid}...")
        try:
            os.kill(pid, 9)  # SIGKILL directo
        except Exception as e:
            log(f"Error matando monitor: {e}")

    # Fallback: pkill por nombre
    subprocess.run(["pkill", "-9", "-f", "monitor_ml.py"],
                   capture_output=True, timeout=5, check=False)

    # FIX v1.1: Matar ffmpeg zombie por PID individual
    # Scan /proc para encontrar procesos ffmpeg de pulse
    import glob
    for proc_dir in glob.glob("/proc/[0-9]*"):
        p = proc_dir.split("/")[-1]
        try:
            cmdline = open(f"{proc_dir}/cmdline", "rb").read().decode("utf-8", errors="ignore")
            if "ffmpeg" in cmdline and "pulse" in cmdline and "continuous" in cmdline:
                log(f"Matando ffmpeg zombie PID={p}")
                os.kill(int(p), 9)
        except Exception:
            pass

    # Fallback: pkill de ffmpeg pulse
    subprocess.run(["pkill", "-9", "-f", "ffmpeg.*pulse.*continuous"],
                   capture_output=True, timeout=5, check=False)

    # Limpiar PID file
    if PID_FILE.exists():
        PID_FILE.unlink()
        log("PID file eliminado")

def start_monitor():
    """Inicia el monitor usando python3 directo"""
    log("Iniciando monitor...")
    # FIX v1.1: Limpiar continuous_*.wav viejos antes de iniciar
    for old in TMP.glob("continuous_*.wav"):
        try:
            old.unlink()
        except Exception:
            pass
    subprocess.Popen(
        ["python3", str(MONITOR_SCRIPT)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        cwd=str(BASE)
    )
    log("Comando de inicio enviado")

def main():
    log("=" * 60)
    log("WATCHDOG v1.0 iniciado")
    log(f"Check interval: {CHECK_INTERVAL_SECONDS}s")
    log(f"Max log silence: {MAX_LOG_SILENCE_MINUTES}m")
    log(f"Max no WAV: {MAX_NO_WAV_MINUTES}m")
    log("=" * 60)

    monitor_started_by_us = False
    consecutive_resets = 0
    last_reset_time = None

    while True:
        now = datetime.now(ZoneInfo(TZ_NAME))
        pid = get_pid_from_file()
        running = pid and process_is_running(pid)
        last_log_time = get_last_log_time()
        newest_wav_time = get_newest_continuous_time()

        # Diagnóstico
        log(f"PID: {pid}, Running: {running}, Log: {last_log_time}, WAV: {newest_wav_time}")

        need_restart = False
        reason = ""

        # Caso 1: Monitor no está corriendo
        if not running:
            need_restart = True
            reason = "Monitor no corre"
            consecutive_resets = 0  # Resetear contador

        # Caso 2: Log congelado
        elif last_log_time:
            log_age = now - last_log_time
            if log_age > timedelta(minutes=MAX_LOG_SILENCE_MINUTES):
                need_restart = True
                reason = f"Log congelado ({log_age.total_seconds()/60:.1f}m)"

        # Caso 3: No hay continuous_*.wav recientes
        if not need_restart and newest_wav_time:
            wav_age = now - newest_wav_time
            if wav_age > timedelta(minutes=MAX_NO_WAV_MINUTES):
                need_restart = True
                reason = f"Sin WAV ({wav_age.total_seconds()/60:.1f}m)"

        # Ejecutar restart si necesario
        if need_restart:
            log(f"ALERTA: {reason} - Reiniciando...")

            # Prevenir restart loop infinito
            if last_reset_time and (now - last_reset_time) < timedelta(minutes=5):
                consecutive_resets += 1
                if consecutive_resets >= 3:
                    log(f"ERROR: {consecutive_resets} resets en 5min. Esperando...")
                    time.sleep(60)
                    consecutive_resets = 0
            else:
                consecutive_resets = 0

            last_reset_time = now
            kill_monitor()
            time.sleep(2)  # Esperar a que limpie
            start_monitor()
            monitor_started_by_us = True

        time.sleep(CHECK_INTERVAL_SECONDS)

if __name__ == "__main__":
    main()
