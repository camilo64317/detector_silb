#!/usr/bin/env python3
"""
Agregar 27 muestras verificadas al corpus de entrenamiento.
25 perturbadores → entrenamiento/fundacional/positivos/
2 no-silbatos → entrenamiento/fundacional/negativos/
Busca por nombre exacto EVTNNNN en los nombres de archivo.
"""
import shutil, struct, math, wave
from pathlib import Path

BASE = Path("/home/userland/sonido-monitor")
EVIDENCIA = BASE / "evidencia"
CORPUS_POS = BASE / "entrenamiento" / "fundacional" / "positivos"
CORPUS_NEG = BASE / "entrenamiento" / "fundacional" / "negativos"

# Usar formato EVTNNNN completo (4 dígitos con ceros)
POS_NUEVOS = [
    "EVT0085", "EVT0087", "EVT0098", "EVT0105", "EVT0108",
    "EVT0112", "EVT0117", "EVT0116", "EVT0119", "EVT0122",
    "EVT0121", "EVT0127", "EVT0123", "EVT0128", "EVT0130",
    "EVT0134", "EVT0139", "EVT0145", "EVT0151", "EVT0157",
    "EVT0167", "EVT0171", "EVT0175", "EVT0178", "EVT0197",
]
NEG_NUEVOS = ["EVT0193", "EVT0194"]


def calcular_db_rms(wav_path):
    try:
        with wave.open(str(wav_path), "rb") as w:
            raw = w.readframes(w.getnframes())
            sw = w.getsampwidth()
        if sw == 2:
            vals = [s / 32768.0 for s in struct.unpack(f"<{len(raw) // 2}h", raw)]
        elif sw == 1:
            vals = [(b - 128) / 128.0 for b in raw]
        else:
            return -100.0
        if not vals:
            return -100.0
        rms = math.sqrt(sum(x * x for x in vals) / len(vals))
        return 20.0 * math.log10(rms) if rms > 0 else -100.0
    except Exception:
        return -100.0


def buscar_mejor_copia(evt_name, carpeta_raiz):
    """Busca archivos que empiecen con EVTNNNN exacto y retorna el de mayor dB."""
    # Patrón: EVTNNNN_*.wav
    patron = f"{evt_name}_*.wav"
    copias = list(carpeta_raiz.glob(f"**/{patron}"))
    if not copias:
        # Segundo intento: buscar en nombres que contengan el EVT exacto
        # (por si hay prefijos como SOSP_ que no empiezan con EVT)
        copias = []
        for f in carpeta_raiz.glob("**/*.wav"):
            # El nombre del archivo debe contener EVTNNNN_ como token
            if f"{evt_name}_" in f.name or f.name.startswith(f"{evt_name}_"):
                copias.append(f)
    if not copias:
        return None, None
    dbs = [(c, calcular_db_rms(c)) for c in copias]
    mejor = max(dbs, key=lambda x: x[1])
    return mejor[0], mejor[1]


def main():
    print("=" * 60)
    print("AGREGAR MUESTRAS AL CORPUS v7.0")
    print("=" * 60)

    pos_count = 0
    neg_count = 0
    errores = []

    # === PERTURBADORES ===
    print(f"\n[1/2] Copiando {len(POS_NUEVOS)} perturbadores a positivos/")
    for evt in POS_NUEVOS:
        dst = CORPUS_POS / f"{evt}_perturbador.wav"
        if dst.exists():
            print(f"  [EXISTE] {dst.name} — saltando")
            continue
        mejor, db = buscar_mejor_copia(evt, EVIDENCIA)
        if mejor is None:
            print(f"  [ERROR] {evt}: no encontrado")
            errores.append(evt)
            continue
        shutil.copy(mejor, dst)
        print(f"  [OK] {evt} ({db:+.1f} dB) <- {mejor.name}")
        pos_count += 1

    # === NEGATIVOS ===
    print(f"\n[2/2] Copiando {len(NEG_NUEVOS)} no-silbatos a negativos/")
    for evt in NEG_NUEVOS:
        dst = CORPUS_NEG / f"{evt}_no_silbato.wav"
        if dst.exists():
            print(f"  [EXISTE] {dst.name} — saltando")
            continue
        mejor, db = buscar_mejor_copia(evt, EVIDENCIA)
        if mejor is None:
            print(f"  [ERROR] {evt}: no encontrado")
            errores.append(evt)
            continue
        shutil.copy(mejor, dst)
        print(f"  [OK] {evt} ({db:+.1f} dB) <- {mejor.name}")
        neg_count += 1

    # === RESUMEN ===
    total_pos = len(list(CORPUS_POS.glob("*.wav")))
    total_neg = len(list(CORPUS_NEG.glob("*.wav")))

    print(f"\n{'=' * 60}")
    print(f"RESUMEN")
    print(f"  Perturbadores agregados: {pos_count}/25")
    print(f"  Negativos agregados:     {neg_count}/2")
    print(f"  Corpus positivos total:  {total_pos} archivos")
    print(f"  Corpus negativos total:  {total_neg} archivos")
    if errores:
        print(f"  ERRORES: {', '.join(errores)}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
