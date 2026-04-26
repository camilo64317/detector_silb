#!/usr/bin/env python3
"""
Auditoría de sospechosos acumulados.
Clasifica todos los SOSP y EVT recientes y genera lista priorizada.
"""

import json
from pathlib import Path
from predictor import OneClassPredictor
import sys


def encontrar_sospechosos(base_path="../evidencia"):
    """Encuentra todos los archivos SOSP desde el 13 de abril."""
    base = Path(base_path)

    # Buscar SOSP en todas las carpetas de evidencia
    sosp = list(base.rglob("SOSP_*.wav"))

    # También buscar EVT recientes que podrían ser falsos positivos
    evt = list(base.rglob("EVT*.wav"))

    print(f"[INFO] Encontrados: {len(sosp)} SOSP, {len(evt)} EVT")
    return sosp, evt


def clasificar_batch(archivos, predictor, max_archivos=None):
    """Clasifica lista de archivos y ordena por score."""
    if max_archivos:
        archivos = archivos[:max_archivos]

    print(f"[INFO] Clasificando {len(archivos)} archivos...")
    resultados = []

    for i, path in enumerate(archivos):
        if i % 100 == 0:
            print(f"  Progreso: {i}/{len(archivos)}")

        try:
            result = predictor.predict(path)
            result["path"] = str(path)
            resultados.append(result)
        except Exception as e:
            print(f"  [ERROR] {path}: {e}")

    return resultados


def analizar_resultados(resultados):
    """Analiza y categoriza resultados."""

    # Ordenar por score combinado descendente
    ordenados = sorted(resultados, key=lambda x: x.get("score_combined", 0), reverse=True)

    # Categorías
    muy_probables = [r for r in resultados if r.get("score_combined", 0) > 0.7]
    probables = [r for r in resultados if 0.5 <= r.get("score_combined", 0) <= 0.7]
    dudosos = [r for r in resultados if 0.3 <= r.get("score_combined", 0) < 0.5]
    descartados = [r for r in resultados if r.get("score_combined", 0) < 0.3]

    return {
        "ordenados": ordenados,
        "muy_probables": sorted(muy_probables, key=lambda x: x["score_combined"], reverse=True),
        "probables": sorted(probables, key=lambda x: x["score_combined"], reverse=True),
        "dudosos": sorted(dudosos, key=lambda x: x["score_combined"], reverse=True),
        "descartados": descartados
    }


def exportar_candidatos(categorias, output_dir="resultados_auditoria"):
    """Exporta listas de candidatos para revisión manual."""
    out = Path(output_dir)
    out.mkdir(exist_ok=True)

    # Top 50 muy probables
    with open(out / "candidatos_top50.txt", "w") as f:
        f.write("# TOP 50 CANDIDATOS A SILBATO (revisar primero)\n\n")
        for i, r in enumerate(categorias["muy_probables"][:50], 1):
            f.write(f"{i}. {r['path']}\n")
            f.write(f"   Score: {r['score_combined']:.4f} | "
                   f"ISO: {r['score_iso']:.4f} | LOF: {r['score_lof']:.4f}\n\n")

    # Top 100 probables
    with open(out / "candidatos_probables.txt", "w") as f:
        f.write("# CANDIDATOS PROBABLES (scores 0.5-0.7)\n\n")
        for i, r in enumerate(categorias["probables"][:100], 1):
            f.write(f"{i}. {r['path']}\n")
            f.write(f"   Score: {r['score_combined']:.4f}\n\n")

    # Dudosos
    with open(out / "dudosos.txt", "w") as f:
        f.write("# DUDOSOS (scores 0.3-0.5) - Revisar si hay tiempo\n\n")
        for i, r in enumerate(categorias["dudosos"][:50], 1):
            f.write(f"{i}. {r['path']} | Score: {r['score_combined']:.4f}\n")

    # Todos los resultados en JSON
    with open(out / "todos_resultados.json", "w") as f:
        json.dump(categorias["ordenados"], f, indent=2, default=str)

    print(f"\n[OK] Resultados exportados a {out}/")
    print(f"     - candidatos_top50.txt ({len(categorias['muy_probables'][:50])} archivos)")
    print(f"     - candidatos_probables.txt ({len(categorias['probables'][:100])} archivos)")
    print(f"     - dudosos.txt ({len(categorias['dudosos'][:50])} archivos)")


def main():
    print("=" * 70)
    print("AUDITORÍA DE SOSPECHOSOS ACUMULADOS")
    print("=" * 70)

    # 1. Cargar modelo
    print("\n[CARGANDO MODELO...]")
    try:
        predictor = OneClassPredictor()
    except FileNotFoundError:
        print("[ERROR] No se encontró modelo_oneclass.pkl")
        print("[INFO] Ejecute primero: python3 entrenar_oneclass.py")
        sys.exit(1)

    # 2. Encontrar archivos
    print("\n[BUSCANDO ARCHIVOS...]")
    sosp, evt = encontrar_sospechosos()
    todos = sosp + evt

    if not todos:
        print("[INFO] No se encontraron archivos para auditar")
        return

    # 3. Clasificar
    print(f"\n[CLASIFICANDO {len(todos)} ARCHIVOS...]")
    resultados = clasificar_batch(todos, predictor)

    # 4. Analizar
    print("\n[ANALIZANDO RESULTADOS...]")
    categorias = analizar_resultados(resultados)

    # Estadísticas
    print("\n" + "=" * 70)
    print("ESTADÍSTICAS")
    print("=" * 70)
    print(f"Total analizados: {len(resultados)}")
    print(f"Muy probables (>0.7): {len(categorias['muy_probables'])}")
    print(f"Probables (0.5-0.7): {len(categorias['probables'])}")
    print(f"Dudosos (0.3-0.5): {len(categorias['dudosos'])}")
    print(f"Descartados (<0.3): {len(categorias['descartados'])}")

    if categorias["muy_probables"]:
        top = categorias["muy_probables"][0]
        print(f"\nTop candidato: {top['path']}")
        print(f"  Score combinado: {top['score_combined']:.4f}")

    # 5. Exportar
    print("\n[EXPORTANDO RESULTADOS...]")
    exportar_candidatos(categorias)

    print("\n" + "=" * 70)
    print("[LISTO] Revise resultados_auditoria/candidatos_top50.txt")
    print("=" * 70)


if __name__ == "__main__":
    main()
