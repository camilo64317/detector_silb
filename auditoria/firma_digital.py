#!/usr/bin/env python3
"""
Sistema de firma digital y cadena de custodia forense
"""

import hashlib
import subprocess
import json
import csv
from pathlib import Path
from datetime import datetime

BASE = Path('/home/userland/sonido-monitor')
CODE = BASE / "sistema"
CODE = BASE / "sistema"
INVENTARIO = BASE / "evidencia" / "INVENTARIO_MAESTRO.csv"

def sha256_file(path):
    """Calcula SHA-256 de archivo"""
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def firmar_archivo(path):
    """Firma archivo con GPG usando clave forense del sistema"""
    try:
        path = Path(path)
        sig_path = path.with_suffix(path.suffix + '.sig')
        gnupghome = Path('/home/userland/sonido-monitor/.gnupg')

        # Firmar detached con homedir explícito
        result = subprocess.run(
            ['gpg', '--homedir', str(gnupghome), '--batch', '--yes', '--detach-sign',
             '-o', str(sig_path), str(path)],
            capture_output=True,
            timeout=10
        )

        if result.returncode == 0 and sig_path.exists():
            return sha256_file(sig_path), str(sig_path)
        print(f"[ADVERTENCIA] Firma falló para {path}: {result.stderr.decode()}")
        return None, None
    except Exception as e:
        print(f"[ERROR] Firmando {path}: {e}")
        return None, None

def actualizar_inventario_maestro(evento_data):
    """Actualiza CSV maestro con nuevo evento"""
    
    # Estructura del inventario
    campos = [
        'numero_registro', 'fecha_hora', 'archivo_audio', 'hash_audio',
        'archivo_json', 'hash_json', 'archivo_png', 'hash_png',
        'firma_audio', 'firma_json', 'probabilidad_ml', 'db_rms',
        'hash_cadena', 'hash_anterior', 'es_perturbador'
    ]
    
    # Crear si no existe
    if not INVENTARIO.exists():
        with open(INVENTARIO, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=campos)
            writer.writeheader()
    
    # Agregar evento
    with open(INVENTARIO, 'a', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writerow(evento_data)
    
    return INVENTARIO

def verificar_cadena_hash(dir_evidencia, hash_anterior="0"*64):
    """Calcula hash encadenado de toda la evidencia"""
    
    # Obtener todos los archivos de audio en orden
    archivos = sorted(Path(dir_evidencia).glob('**/*.wav'))
    
    if not archivos:
        return hash_anterior
    
    # Calcular hash acumulativo
    h = hashlib.sha256()
    h.update(hash_anterior.encode())
    
    for wav in archivos:
        h.update(sha256_file(wav).encode())
    
    return h.hexdigest()

def generar_metadata_completa(wav_path, meta_dict):
    """Genera archivo JSON con metadatos completos forenses"""
    
    json_path = Path(wav_path).with_suffix('.json')
    
    with open(json_path, 'w') as f:
        json.dump(meta_dict, f, indent=2, ensure_ascii=False)
    
    return json_path

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        path = sys.argv[1]
        hash_file = sha256_file(path)
        hash_sig, sig_path = firmar_archivo(path)
        print(f"Archivo: {path}")
        print(f"SHA-256: {hash_file}")
        print(f"Firma: {sig_path}")
        print(f"Hash firma: {hash_sig}")
