#!/usr/bin/env python3
"""Subir solo archivos perturbadores al Space de Hugging Face"""

from huggingface_hub import HfApi, list_repo_files

API_TOKEN = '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'
REPO_ID = 'camilo64317/forense'

def main():
    api = HfApi(token=API_TOKEN)

    # Leer el inventario y obtener solo los perturbadores
    perturbadores = set()
    with open('/home/userland/sonido-monitor/web/evidencia/INVENTARIO_MAESTRO.csv', 'r') as f:
        for line in f:
            parts = line.strip().split(',')
            if len(parts) >= 15 and parts[14] == 'True':
                archivo = parts[2]
                base = archivo.replace('.wav', '')
                perturbadores.update([
                    f"evidencia/audio/{base}.wav",
                    f"evidencia/audio/{base}.png",
                    f"evidencia/audio/{base}.json"
                ])

    print(f"Archivos perturbadores a mantener: {len(perturbadores)}")

    # Obtener lista de archivos actuales en el Space
    archivos_actuales = list_repo_files(REPO_ID, repo_type='space')
    archivos_audio = [f for f in archivos_actuales if f.startswith('evidencia/audio/')]

    print(f"Archivos de audio en el Space: {len(archivos_audio)}")

    # Determinar qué archivos subir y cuáles eliminar
    a_subir = perturbadores - set(archivos_audio)
    a_eliminar = set(archivos_audio) - perturbadores

    print(f"Archivos a subir: {len(a_subir)}")
    print(f"Archivos a eliminar: {len(a_eliminar)}")

    # Subir archivos faltantes
    if a_subir:
        print("\nSubiendo archivos...")
        for archivo in sorted(a_subir):
            local_path = f"/home/userland/sonido-monitor/web/{archivo}"
            try:
                api.upload_file(
                    path_or_fileobj=local_path,
                    path_in_repo=archivo,
                    repo_id=REPO_ID,
                    repo_type='space',
                    commit_message='Subir archivos perturbadores'
                )
                print(f"  ✅ {archivo}")
            except Exception as e:
                print(f"  ❌ {archivo}: {e}")

    # Eliminar archivos que no son perturbadores
    if a_eliminar:
        print("\nEliminando archivos no perturbadores...")
        operations = []
        for archivo in sorted(a_eliminar):
            operations.append({
                "key": archivo,
                "operation": "delete"
            })

        if operations:
            api.create_commit(
                repo_id=REPO_ID,
                repo_type='space',
                operations=operations,
                commit_message='Eliminar archivos no perturbadores'
            )
            print(f"  ✅ {len(operations)} archivos eliminados")

    print("\n✅ Proceso completado")

if __name__ == "__main__":
    main()
