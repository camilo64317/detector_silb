#!/usr/bin/env python3
"""
TRASLADO DE CORPUS V7.0 - Con cadena de custodia forense
Mueve positivos confirmados por humano y negativos (resto de sospechosos)
al corpus fundacional, generando MANIFEST y firmas GPG.
"""

import hashlib
import subprocess
import shutil
from pathlib import Path
from datetime import datetime

BASE = Path('/home/userland/sonido-monitor')
ENTRENAMIENTO = BASE / 'entrenamiento'
FUNDACIONAL_POS = ENTRENAMIENTO / 'fundacional' / 'positivos'
FUNDACIONAL_NEG = ENTRENAMIENTO / 'fundacional' / 'negativos'
FIRMAS_DIR = ENTRENAMIENTO / 'firmas'
INVENTARIO = ENTRENAMIENTO / 'inventario'
GNUPG_HOME = BASE / '.gnupg'

# Positivos confirmados por humano (lista proporcionada)
POSITIVOS_CONFIRMADOS = [
    "SOSP_001253_ML0.239_dB+0.9.wav",
    "SOSP_001310_ML0.421_dB+1.0.wav",
    "SOSP_001325_ML0.326_dB+0.6.wav",
    "SOSP_001513_ML0.353_dB+1.6.wav",
    "SOSP_004058_ML0.443_dB+0.8.wav",
    "SOSP_004113_ML0.210_dB-1.2.wav",
    "SOSP_004235_ML0.372_dB+0.4.wav",
    "SOSP_004854_ML0.202_dB+1.4.wav",
    "SOSP_004914_ML0.211_dB-0.2.wav",
    "SOSP_004926_ML0.232_dB+1.3.wav",
    "SOSP_004943_ML0.278_dB+2.2.wav",
    "SOSP_005041_ML0.434_dB+1.6.wav",
    "SOSP_005117_ML0.406_dB+0.3.wav",
    "SOSP_010015_ML0.254_dB+0.2.wav",
    "SOSP_013846_ML0.401_dB+0.6.wav",
    "SOSP_014004_ML0.210_dB+0.3.wav",
    "SOSP_014017_ML0.311_dB+1.9.wav",
    "SOSP_014028_ML0.407_dB-1.0.wav",
    "SOSP_014036_ML0.203_dB+1.0.wav",
    "SOSP_014044_ML0.220_dB+0.9.wav",
    "SOSP_014711_ML0.253_dB+0.5.wav",
    "SOSP_023201_ML0.444_dB+0.4.wav",
    "SOSP_023221_ML0.219_dB-0.4.wav",
    "SOSP_023229_ML0.227_dB-0.1.wav",
    "SOSP_023240_ML0.205_dB+0.1.wav",
    "SOSP_023429_ML0.274_dB-0.9.wav",
    "SOSP_023540_ML0.236_dB+1.5.wav",
    "SOSP_023555_ML0.464_dB-0.5.wav",
    "SOSP_023704_ML0.428_dB-0.3.wav",
    "SOSP_023715_ML0.361_dB-0.2.wav",
    "SOSP_025131_ML0.267_dB+1.1.wav",
    "SOSP_031219_ML0.319_dB-0.6.wav",
    "SOSP_031229_ML0.276_dB+1.8.wav",
    "SOSP_031237_ML0.419_dB+1.4.wav",
    "SOSP_031351_ML0.394_dB+1.1.wav",
    "SOSP_031401_ML0.411_dB+1.7.wav",
    "SOSP_033124_ML0.254_dB+2.2.wav",
    "SOSP_033142_ML0.370_dB+0.5.wav",
    "SOSP_033303_ML0.478_dB+0.8.wav",
    "SOSP_033223_ML0.217_dB+2.5.wav",
    "SOSP_035200_ML0.472_dB+0.8.wav",
    "SOSP_035317_ML0.222_dB+1.2.wav",
    "SOSP_035338_ML0.412_dB-1.1.wav",
    "SOSP_040258_ML0.458_dB-0.2.wav",
    "SOSP_040322_ML0.438_dB-0.6.wav",
    "SOSP_040415_ML0.228_dB+1.5.wav",
    "SOSP_040436_ML0.207_dB-0.6.wav",
    "SOSP_040514_ML0.320_dB+2.2.wav",
    "SOSP_042210_ML0.343_dB+2.2.wav",
    "SOSP_045842_ML0.255_dB+0.6.wav",
    "SOSP_050034_ML0.211_dB+2.1.wav",
    "SOSP_050111_ML0.202_dB+1.4.wav",
    "SOSP_195723_ML0.306_dB+4.3.wav",
    "SOSP_195743_ML0.252_dB+0.8.wav",
    "SOSP_201615_ML0.200_dB-1.0.wav",
    "SOSP_204744_ML0.395_dB+1.8.wav",
    "SOSP_204756_ML0.203_dB+0.0.wav",
    "SOSP_212704_ML0.289_dB+0.1.wav",
    "SOSP_212814_ML0.389_dB-0.1.wav",
    "SOSP_212942_ML0.255_dB+0.0.wav",
    "SOSP_213447_ML0.244_dB-1.3.wav",
    "SOSP_213356_ML0.302_dB+1.1.wav",
    "SOSP_213456_ML0.363_dB+2.1.wav",
    "SOSP_231028_ML0.368_dB-1.9.wav",
    "SOSP_231156_ML0.498_dB+0.8.wav",
    "SOSP_231710_ML0.244_dB+1.0.wav",
    "SOSP_234507_ML0.208_dB-0.3.wav",
    "SOSP_200118_ML0.399_dB+2.7.wav",
    "SOSP_200330_ML0.345_dB-10.2.wav",
    "SOSP_210135_ML0.463_dB+3.3.wav",
    "SOSP_210145_ML0.228_dB-1.6.wav",
    "SOSP_222105_ML0.224_dB+1.8.wav",
]

# Archivos ya existentes en positivos (para evitar duplicados)
ORIGEN_SOSPECHOSOS = Path('/home/userland/sonido-monitor/evidencia/20260426/20260426_222411/sospechosos')

def sha256_file(path):
    """Calcula SHA-256 de archivo."""
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()

def firmar_con_gpg(archivo_wav, output_sig):
    """Firma archivo con GPG detached signature."""
    try:
        # Verificar si hay clave GPG disponible
        result = subprocess.run(
            ['gpg', '--homedir', str(GNUPG_HOME), '--homedir', str(GNUPG_HOME), '-abs', '--output', str(output_sig), str(archivo_wav)],
            capture_output=True,
            text=True,
            timeout=30
        )
        if result.returncode == 0:
            return True
        else:
            print(f"   ⚠️  GPG falló: {result.stderr[:200]}")
            return False
    except Exception as e:
        print(f"   ⚠️  Error GPG: {e}")
        return False

def main():
    print("=" * 70)
    print("TRASLADO DE CORPUS V7.0 - CON CADENA DE CUSTODIA")
    print("=" * 70)

    # Crear directorios
    for d in [FUNDACIONAL_POS, FUNDACIONAL_NEG, FIRMAS_DIR, INVENTARIO]:
        d.mkdir(parents=True, exist_ok=True)

    # === POSITIVOS ===
    print(f"\n[POSITIVOS] Moviendo {len(POSITIVOS_CONFIRMADOS)} archivos verificados...")
    positivos_movidos = 0
    positivos_firmados = 0
    hashes_positivos = []

    for nombre in POSITIVOS_CONFIRMADOS:
        src = ORIGEN_SOSPECHOSOS / nombre
        dst = FUNDACIONAL_POS / nombre

        if not src.exists():
            print(f"   ⚠️  NO EXISTE: {nombre}")
            continue

        # Copiar archivo (sin metadatos para evitar problemas de permisos)
        shutil.copy(src, dst)
        positivos_movidos += 1

        # Calcular hash
        hash_val = sha256_file(dst)
        hashes_positivos.append((nombre, hash_val))

        # Firmar con GPG
        sig_path = FIRMAS_DIR / f"{nombre}.sig"
        if firmar_con_gpg(dst, sig_path):
            positivos_firmados += 1

        print(f"   ✅ {nombre} (hash: {hash_val[:16]}...)")

    # === NEGATIVOS (resto de sospechosos) ===
    print(f"\n[NEGATIVOS] Identificando resto de sospechosos...")
    todos_sospechosos = list(ORIGEN_SOSPECHOSOS.glob("SOSP_*.wav"))

    # Excluir positivos ya procesados y duplicados
    nombres_existentes = set(POSITIVOS_CONFIRMADOS)
    negativos_movidos = 0
    negativos_firmados = 0
    hashes_negativos = []

    for wav in todos_sospechosos:
        if wav.name in nombres_existentes:
            continue  # Ya es positivo

        # Evitar duplicados en destino
        dst = FUNDACIONAL_NEG / wav.name
        if dst.exists():
            continue

        shutil.copy(wav, dst)
        negativos_movidos += 1

        hash_val = sha256_file(dst)
        hashes_negativos.append((wav.name, hash_val))

        # Firmar
        sig_path = FIRMAS_DIR / f"{wav.name}.sig"
        if firmar_con_gpg(dst, sig_path):
            negativos_firmados += 1

        if negativos_movidos <= 10 or negativos_movidos % 50 == 0:
            print(f"   ✅ {wav.name} (negativo)")

    if negativos_movidos > 10:
        print(f"   ... y {negativos_movidos - 10} más")

    # === GENERAR MANIFEST ===
    print(f"\n[MANIFEST] Generando inventario...")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    manifest_content = f"""# INVENTARIO CORPUS FUNDACIONAL V7.0
# Generado: {timestamp}
# Propósito: Reentrenamiento con positivos verificados por humano
# Total: {positivos_movidos} positivos + {negativos_movidos} negativos = {positivos_movidos + negativos_movidos} muestras

# POSITIVOS ({positivos_movidos})
"""

    for nombre, hash_val in sorted(hashes_positivos, key=lambda x: x[0]):
        manifest_content += f"{hash_val} | positivo_verificado | {nombre}\n"

    manifest_content += f"\n# NEGATIVOS ({negativos_movidos})\n"
    for nombre, hash_val in sorted(hashes_negativos, key=lambda x: x[0]):
        manifest_content += f"{hash_val} | negativo_ruido | {nombre}\n"

    manifest_path = INVENTARIO / "MANIFEST.txt"
    with open(manifest_path, 'w') as f:
        f.write(manifest_content)

    print(f"   ✅ MANIFEST generado: {manifest_path}")

    # Firmar MANIFEST
    manifest_sig = INVENTARIO / "MANIFEST.txt.sig"
    if firmar_con_gpg(manifest_path, manifest_sig):
        print(f"   ✅ MANIFEST firmado con GPG")

    # === RESUMEN ===
    print("\n" + "=" * 70)
    print("RESUMEN DE TRASLADO V7.0")
    print("=" * 70)
    print(f"Positivos movidos:     {positivos_movidos}")
    print(f"Positivos firmados:    {positivos_firmados}")
    print(f"Negativos movidos:     {negativos_movidos}")
    print(f"Negativos firmados:    {negativos_firmados}")
    print(f"Total corpus:          {positivos_movidos + negativos_movidos}")
    print(f"MANIFEST:              {manifest_path}")
    print(f"Firmas GPG:            {FIRMAS_DIR}")
    print("=" * 70)

    # Contar corpus total actual
    total_pos = len(list(FUNDACIONAL_POS.glob("*.wav")))
    total_neg = len(list(FUNDACIONAL_NEG.glob("*.wav")))
    print(f"\nCORPUS ACUMULADO:")
    print(f"  Positivos totales:   {total_pos}")
    print(f"  Negativos totales:   {total_neg}")
    print(f"  Total general:       {total_pos + total_neg}")

    print("\n✅ TRASLADO COMPLETADO - LISTO PARA REENTRENAMIENTO V7.0")

if __name__ == "__main__":
    main()
