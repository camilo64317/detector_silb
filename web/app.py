#!/usr/bin/env python3
"""
Monitor Forense v7.8 - Web App para Hugging Face Spaces
Visualización pública de evidencia acústica con cadena de custodia
"""

import gradio as gr
import pandas as pd
import hashlib
import json
from pathlib import Path
from datetime import datetime

# Configuración
BASE_DIR = Path(__file__).parent
INVENTARIO_CSV = BASE_DIR / "evidencia" / "INVENTARIO_MAESTRO.csv"
AUDIO_DIR = BASE_DIR / "evidencia" / "20260508" / "20260508_222512" / "audio"

def load_inventario():
    """Carga el inventario maestro desde CSV"""
    if not INVENTARIO_CSV.exists():
        return pd.DataFrame()

    df = pd.read_csv(INVENTARIO_CSV)
    # Convertir fecha a formato legible
    df['fecha_hora'] = pd.to_datetime(df['fecha_hora'])
    df['fecha_formateada'] = df['fecha_hora'].dt.strftime('%Y-%m-%d %H:%M:%S')
    df['es_perturbador_str'] = df['es_perturbador'].apply(lambda x: '🔥 SÍ' if x else 'No')
    return df

def filtrar_eventos(df, filtro_fecha, filtro_db_min, filtro_db_max, filtro_ml_min, solo_perturbadores):
    """Filtra eventos según criterios"""
    if df.empty:
        return pd.DataFrame()

    resultado = df.copy()

    if filtro_fecha:
        resultado = resultado[resultado['fecha_hora'].astype(str).str.contains(filtro_fecha)]

    if filtro_db_min is not None:
        resultado = resultado[resultado['db_rms'] >= filtro_db_min]

    if filtro_db_max is not None:
        resultado = resultado[resultado['db_rms'] <= filtro_db_max]

    if filtro_ml_min is not None:
        resultado = resultado[resultado['probabilidad_ml'] >= filtro_ml_min]

    if solo_perturbadores:
        resultado = resultado[resultado['es_perturbador'] == True]

    # Ordenar por fecha (más reciente primero)
    resultado = resultado.sort_values('fecha_hora', ascending=False)

    return resultado

def verificar_hash_audio(nombre_archivo):
    """Verifica el hash SHA-256 de un archivo de audio"""
    archivo_path = AUDIO_DIR / nombre_archivo

    if not archivo_path.exists():
        return f"❌ Archivo no encontrado: {nombre_archivo}"

    # Calcular hash
    sha256_hash = hashlib.sha256()
    with open(archivo_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            sha256_hash.update(chunk)

    hash_calculado = sha256_hash.hexdigest()

    # Buscar en inventario
    df = load_inventario()
    registro = df[df['archivo_audio'] == nombre_archivo]

    if registro.empty:
        return f"⚠️ Archivo no está en inventario\n\nHash calculado: `{hash_calculado}`"

    hash_registrado = registro.iloc[0]['hash_audio']

    if hash_calculado == hash_registrado:
        return f"✅ **HASH VERIFICADO**\n\nEl archivo es íntegro y no ha sido manipulado.\n\n**Hash registrado:** `{hash_registrado}`\n**Hash calculado:** `{hash_calculado}`"
    else:
        return f"❌ **HASH NO COINCIDE**\n\n¡ALERTA! El archivo puede haber sido manipulado.\n\n**Hash registrado:** `{hash_registrado}`\n**Hash calculado:** `{hash_calculado}`"

def verificar_cadena_completa():
    """Verifica toda la cadena de custodia"""
    df = load_inventario()

    if df.empty:
        return "❌ No hay datos en el inventario"

    errores = []
    verificados = 0

    for idx, row in df.iterrows():
        hash_anterior = row.get('hash_anterior', '')
        hash_contenido = row.get('hash_audio', '')
        hash_cadena_registrado = row.get('hash_cadena', '')

        # Calcular hash cadena esperado
        hash_cadena_esperado = hashlib.sha256((hash_anterior + hash_contenido).encode()).hexdigest()

        if hash_cadena_esperado != hash_cadena_registrado:
            errores.append(f"EVT {row['numero_registro']}: Hash cadena no coincide")
        else:
            verificados += 1

    if errores:
        return f"❌ **CADENA ROTA**\n\n{len(errores)} errores encontrados:\n" + "\n".join(errores[:10])
    else:
        return f"✅ **CADENA ÍNTEGRA**\n\n{verificados} eventos verificados correctamente.\n\nLa cadena de custodia es inmutable y todos los hashes coinciden."

def crear_tabla_eventos(df):
    """Crea DataFrame formateado para visualización"""
    if df.empty:
        return pd.DataFrame()

    columnas_mostrar = [
        'numero_registro',
        'fecha_formateada',
        'archivo_audio',
        'probabilidad_ml',
        'db_rms',
        'es_perturbador_str',
        'hash_audio'
    ]

    resultado = df[columnas_mostrar].copy()
    resultado.columns = ['EVT', 'Fecha/Hora', 'Archivo', 'ML Prob', 'dB RMS', 'Perturbador', 'Hash SHA-256']

    # Formatear valores
    resultado['ML Prob'] = resultado['ML Prob'].apply(lambda x: f"{x:.3f}")
    resultado['dB RMS'] = resultado['dB RMS'].apply(lambda x: f"{x:+.1f}")

    return resultado

def obtener_info_evento(numero_registro):
    """Obtiene información detallada de un evento"""
    df = load_inventario()

    if df.empty:
        return "No hay datos disponibles"

    evento = df[df['numero_registro'] == numero_registro]

    if evento.empty:
        return f"Evento EVT{numero_registro} no encontrado"

    row = evento.iloc[0]

    # Construir audio path
    audio_path = AUDIO_DIR / row['archivo_audio']
    png_path = AUDIO_DIR / row['archivo_audio'].replace('.wav', '.png')

    info = f"""
### 📋 Información del Evento #{numero_registro}

| Campo | Valor |
|-------|-------|
| **Número** | EVT{numero_registro:04d} |
| **Fecha/Hora** | {row['fecha_hora']} |
| **Probabilidad ML** | {row['probabilidad_ml']:.4f} ({row['probabilidad_ml']*100:.2f}%) |
| **Intensidad (dB)** | {row['db_rms']:+.2f} dB |
| **Perturbador** | {'🔥 SÍ' if row['es_perturbador'] else 'No'} |
| **Chunks en secuencia** | {row.get('secuencia_chunks', 'N/A')} |
| **Hash Audio** | `{row['hash_audio']}` |
| **Hash Cadena** | `{row['hash_cadena']}` |
"""

    return info, str(audio_path) if audio_path.exists() else None, str(png_path) if png_path.exists() else None

# Interfaz Gradio
def crear_interfaz():
    df = load_inventario()

    with gr.Blocks(title="Monitor Forense v7.8 - Evidencia Pública", theme=gr.themes.Soft()) as app:
        gr.Markdown("""
        # 🔍 Monitor Forense v7.8 - Evidencia Pública de Perturbación Acústica

        **Sistema de Monitoreo Acústico con Cadena de Custodia Inmutable**

        Este portal muestra la evidencia técnica recolectada por el sistema de monitoreo forense v7.8,
        operado por **Camilo Eduardo González Guerrero** desde su domicilio en Colombia.

        **Características:**
        - 🔗 Cadena de custodia SHA-256 verificable
        - 📊 365 features de Machine Learning (F1=0.7349)
        - 🎯 Captura del silbato MÁS FUERTE (no el primero)
        - 📅 Orden cronológico forense
        """)

        # Pestañas
        with gr.Tabs():
            # Pestaña 1: Tabla de Eventos
            with gr.TabItem("📊 Tabla de Eventos"):
                gr.Markdown("### Explore y filtre todos los eventos capturados")

                with gr.Row():
                    with gr.Column(scale=1):
                        gr.Markdown("#### Filtros")
                        filtro_fecha = gr.Textbox(label="Buscar por fecha (YYYY-MM-DD)", placeholder="2026-05-08")
                        filtro_db_min = gr.Slider(minimum=-70, maximum=20, value=-60, step=1, label="dB Mínimo")
                        filtro_db_max = gr.Slider(minimum=-70, maximum=20, value=20, step=1, label="dB Máximo")
                        filtro_ml_min = gr.Slider(minimum=0, maximum=1, value=0, step=0.05, label="Probabilidad ML Mínima")
                        solo_perturbadores = gr.Checkbox(label="Solo eventos perturbadores (dB > -40)", value=False)
                        btn_filtrar = gr.Button("🔍 Aplicar Filtros", variant="primary")

                    with gr.Column(scale=2):
                        tabla_output = gr.Dataframe(
                            label="Eventos Capturados",
                            interactive=False,
                            wrap=True
                        )

                btn_filtrar.click(
                    fn=lambda f, dbmin, dbmax, mlmin, solo: crear_tabla_eventos(
                        filtrar_eventos(load_inventario(), f, dbmin, dbmax, mlmin, solo)
                    ),
                    inputs=[filtro_fecha, filtro_db_min, filtro_db_max, filtro_ml_min, solo_perturbadores],
                    outputs=[tabla_output]
                )

            # Pestaña 2: Verificador de Integridad
            with gr.TabItem("🔐 Verificador de Integridad"):
                gr.Markdown("### Verifique la integridad de la evidencia")

                with gr.Row():
                    with gr.Column():
                        gr.Markdown("#### Verificar Hash de Audio")
                        selector_archivo = gr.Dropdown(
                            label="Seleccionar archivo de audio",
                            choices=sorted(load_inventario()['archivo_audio'].tolist()) if not load_inventario().empty else [],
                            interactive=True
                        )
                        btn_verificar = gr.Button("Verificar Hash", variant="primary")
                        resultado_hash = gr.Textbox(label="Resultado de Verificación", lines=10)

                        btn_verificar.click(
                            fn=verificar_hash_audio,
                            inputs=[selector_archivo],
                            outputs=[resultado_hash]
                        )

                    with gr.Column():
                        gr.Markdown("#### Verificar Cadena Completa")
                        btn_cadena = gr.Button("Verificar Toda la Cadena", variant="secondary")
                        resultado_cadena = gr.Textbox(label="Resultado Cadena de Custodia", lines=10)

                        btn_cadena.click(
                            fn=verificar_cadena_completa,
                            outputs=[resultado_cadena]
                        )

            # Pestaña 3: Certificado
            with gr.TabItem("📜 Certificado"):
                gr.Markdown("""
                ### Certificado Forense V7.8

                **Orquestador:** Camilo Eduardo González Guerrero
                **Correo:** auramla17@gmail.com
                **Dispositivo:** Android con UserLand (Linux en móvil)
                **Ubicación:** Interior del domicilio del orquestador

                Para consultar el certificado completo, visite:
                https://github.com/camilo64317/detector_silb/blob/main/CERTIFICADO_FORENSE_V7.8.md
                """)

                gr.Markdown("""
                #### Especificaciones Técnicas

                | Parámetro | Valor |
                |-----------|-------|
                | **Modelo ML** | Random Forest (F1=0.7349) |
                | **Features** | 365 dimensiones |
                | **Corpus** | 88 positivos + 765 negativos |
                | **Umbral EVT** | ≥ 0.35 probabilidad |
                | **Frecuencia** | 44100 Hz |
                | **Cadena** | SHA-256 encadenado |
                """)

        # Footer
        gr.Markdown("""
        ---
        **Última actualización:** 9 de mayo de 2026
        **Repositorio:** https://github.com/camilo64317/detector_silb
        **Hugging Face Space:** https://huggingface.co/spaces/camilo64317/monitor-forense
        """)

    return app

if __name__ == "__main__":
    app = crear_interfaz()
    app.launch(server_name="0.0.0.0", server_port=7860)
