#!/usr/bin/env python3
"""
Regenera el MANIFEST del corpus con hashes SHA-256 actualizados.
"""

import hashlib
from pathlib import Path
from datetime import datetime

BASE = Path('/home/userland/sonido-monitor')
ENTRENAMIENTO = BASE / 'entrenamiento'
FUNDACIONAL_POS = ENTRENAMIENTO / 'fundacional' / 'positivos'
FUNDACIONAL_NEG = ENTRENAMIENTO / 'fundacional' / 'negativos'
INVENTARIO = ENTRENAMIENTO / 'inventario'

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def main():
    print("=" * 70)
    print("REGENERANDO MANIFEST DEL CORPUS V7.0")
    print("=" * 70)

    INVENTARIO.mkdir(parents=True, exist_ok=True)

    # Positivos
    positivos = sorted(FUNDACIONAL_POS.glob("*.wav"))
    print(f"\n[POSITIVOS] {len(positivos)} archivos")
    hashes_pos = [(f.name, sha256_file(f)) for f in positivos]

    # Negativos
    negativos = sorted(FUNDACIONAL_NEG.glob("*.wav"))
    print(f"[NEGATIVOS] {len(negativos)} archivos")
    hashes_neg = [(f.name, sha256_file(f)) for f in negativos]

    # Generar MANIFEST
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    manifest = f"""# INVENTARIO CORPUS FUNDACIONAL V7.0
# Generado: {timestamp}
# Propósito: Reentrenamiento con positivos verificados por humano
# Total: {len(positivos)} positivos + {len(negativos)} negativos = {len(positivos) + len(negativos)} muestras

# POSITIVOS ({len(positivos)})
"""
    for nombre, hash_val in hashes_pos:
        manifest += f"{hash_val} | positivo_verificado | {nombre}\n"

    manifest += f"\n# NEGATIVOS ({len(negativos)})\n"
    for nombre, hash_val in hashes_neg:
        manifest += f"{hash_val} | negativo_ruido | {nombre}\n"

    manifest_path = INVENTARIO / "MANIFEST.txt"
    with open(manifest_path, 'w') as f:
        f.write(manifest)

    print(f"\n✅ MANIFEST actualizado: {manifest_path}")
    print(f"   Positivos: {len(positivos)}")
    print(f"   Negativos: {len(negativos)}")
    print(f"   Total: {len(positivos) + len(negativos)}")

if __name__ == "__main__":
    main()
