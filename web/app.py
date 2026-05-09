#!/usr/bin/env python3
"""
Monitor Forense v7.8 - Web App para Hugging Face Spaces
Visualización pública de evidencia acústica con cadena de custodia
"""

import gradio as gr
import pandas as pd
import hashlib
from pathlib import Path
from datetime import datetime

# Configuración
BASE_DIR = Path(__file__).parent
INVENTARIO_CSV = BASE_DIR / "evidencia" / "INVENTARIO_MAESTRO.csv"
AUDIO_DIR = BASE_DIR / "evidencia" / "audio"

def load_inventario():
    """Carga el inventario maestro desde CSV"""
    if not INVENTARIO_CSV.exists():
        return pd.DataFrame()

    df = pd.read_csv(INVENTARIO_CSV)
    df['fecha_hora'] = pd.to_datetime(df['fecha_hora'])
    df['fecha_formateada'] = df['fecha_hora'].dt.strftime('%Y-%m-%d %H:%M:%S')
    df['es_perturbador_str'] = df['es_perturbador'].apply(lambda x: '🔥 SÍ' if x else 'No')
    return df

def verificar_hash_audio(nombre_archivo):
    """Verifica el hash SHA-256 de un archivo de audio"""
    archivo_path = AUDIO_DIR / nombre_archivo

    if not archivo_path.exists():
        return f"❌ Archivo no encontrado: {nombre_archivo}"

    sha256_hash = hashlib.sha256()
    with open(archivo_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            sha256_hash.update(chunk)

    hash_calculado = sha256_hash.hexdigest()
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

        hash_cadena_esperado = hashlib.sha256((hash_anterior + hash_contenido).encode()).hexdigest()

        if hash_cadena_esperado != hash_cadena_registrado:
            errores.append(f"EVT {row['numero_registro']}: Hash cadena no coincide")
        else:
            verificados += 1

    if errores:
        return f"❌ **CADENA ROTA**\n\n{len(errores)} errores encontrados:\n" + "\n".join(errores[:10])
    else:
        return f"✅ **CADENA ÍNTEGRA**\n\n{verificados} eventos verificados correctamente.\n\nLa cadena de custodia es inmutable y todos los hashes coinciden."

def crear_tabla(df):
    """Crea tabla para visualización"""
    if df.empty:
        return pd.DataFrame()

    resultado = df[[
        'numero_registro',
        'fecha_formateada',
        'archivo_audio',
        'probabilidad_ml',
        'db_rms',
        'es_perturbador_str'
    ]].copy()

    resultado.columns = ['EVT', 'Fecha/Hora', 'Archivo', 'ML Prob', 'dB RMS', 'Perturbador']
    resultado['ML Prob'] = resultado['ML Prob'].apply(lambda x: f"{x:.3f}")
    resultado['dB RMS'] = resultado['dB RMS'].apply(lambda x: f"{x:+.1f}")

    return resultado

def obtener_detalle(numero_registro):
    """Obtiene audio, gráfica e info de un evento"""
    df = load_inventario()

    if df.empty:
        return None, None, "No hay datos"

    evento = df[df['numero_registro'] == numero_registro]

    if evento.empty:
        return None, None, f"EVT{numero_registro} no encontrado"

    row = evento.iloc[0]

    audio_path = AUDIO_DIR / row['archivo_audio']
    png_path = AUDIO_DIR / row['archivo_audio'].replace('.wav', '.png')

    info = f"""
### 📋 EVT{numero_registro:04d}

| Campo | Valor |
|-------|-------|
| **Fecha/Hora** | {row['fecha_hora']} |
| **Probabilidad ML** | {row['probabilidad_ml']:.4f} ({row['probabilidad_ml']*100:.1f}%) |
| **Intensidad** | {row['db_rms']:+.2f} dB |
| **Perturbador** | {row['es_perturbador_str']} |
| **Hash Audio** | `{row['hash_audio']}` |
| **Hash Cadena** | `{row['hash_cadena']}` |

**Verificar este archivo:**
"""

    return str(audio_path) if audio_path.exists() else None, str(png_path) if png_path.exists() else None, info

# Interfaz
def crear_interfaz():
    df = load_inventario()

    # Ordenar cronológicamente
    if not df.empty:
        df = df.sort_values('fecha_hora', ascending=True)

    with gr.Blocks(title="Monitor Forense v7.8", theme=gr.themes.Soft()) as app:
        gr.Markdown("""
        # 🔍 Monitor Forense v7.8 - Evidencia Pública de Perturbación Acústica

        **Sistema de Monitoreo Acústico con Cadena de Custodia Inmutable**

        **Orquestador:** Camilo Eduardo González Guerrero | **Correo:** auramla17@gmail.com
        **Dispositivo:** Android con UserLand (Linux en móvil) | **Ubicación:** Interior del domicilio

        **Modelo ML:** Random Forest (F1=0.7349) | **Features:** 365 dimensiones | **Corpus:** 88 positivos + 765 negativos

        Certificado completo: https://github.com/camilo64317/detector_silb/blob/main/CERTIFICADO_FORENSE_V7.8.md
        """)

        with gr.Row():
            # Columna izquierda: Verificaciones
            with gr.Column(scale=1, min_width=300):
                gr.Markdown("### 🔐 Verificar Integridad")

                gr.Markdown("**Hash Individual**")
                selector_archivo = gr.Dropdown(
                    label="Seleccionar archivo",
                    choices=sorted(load_inventario()['archivo_audio'].tolist()) if not load_inventario().empty else [],
                    interactive=True
                )
                btn_verificar = gr.Button("Verificar Hash", variant="primary")
                resultado_hash = gr.Textbox(label="Resultado", lines=6)

                btn_verificar.click(
                    fn=verificar_hash_audio,
                    inputs=[selector_archivo],
                    outputs=[resultado_hash]
                )

                gr.Markdown("---")
                gr.Markdown("**Cadena de Custodia**")
                btn_cadena = gr.Button("Verificar Toda la Cadena", variant="secondary")
                resultado_cadena = gr.Textbox(label="Resultado", lines=6)

                btn_cadena.click(
                    fn=verificar_cadena_completa,
                    outputs=[resultado_cadena]
                )

            # Columna centro: Tabla de eventos
            with gr.Column(scale=2, min_width=500):
                gr.Markdown("### 📊 Eventos (orden cronológico)")
                tabla_output = gr.Dataframe(
                    label="Eventos Capturados",
                    interactive=True,  # Permitir selección
                    wrap=True
                )

            # Columna derecha: Audio y espectrograma
            with gr.Column(scale=1, min_width=400):
                gr.Markdown("### 🎵 Detalle del Evento")

                selector_evt = gr.Dropdown(
                    label="Seleccionar evento",
                    choices=[],
                    interactive=True
                )

                audio_player = gr.Audio(label="Reproducir audio")
                spectrogram = gr.Image(label="Espectrograma")
                detalle_info = gr.Markdown()

        # Footer
        gr.Markdown("""
        ---
        **Repositorio:** https://github.com/camilo64317/detector_silb
        **Hugging Face Space:** https://huggingface.co/spaces/camilo64317/forense
        """)

        # Cargar datos iniciales
        if not df.empty:
            tabla_df = crear_tabla(df.copy())
            tabla_output.value = tabla_df
            evt_nums = sorted(df['numero_registro'].tolist())
            selector_evt.choices = evt_nums
            selector_evt.value = evt_nums[-1] if evt_nums else None
            # Cargar el último evento por defecto
            audio_path, png_path, info = obtener_detalle(evt_nums[-1])
            audio_player.value = audio_path
            spectrogram.value = png_path
            detalle_info.value = info

        # Conectar selección de evento con panel derecho
        selector_evt.change(
            fn=obtener_detalle,
            inputs=[selector_evt],
            outputs=[audio_player, spectrogram, detalle_info]
        )

if __name__ == "__main__":
    app = crear_interfaz()
    app.launch(server_name="0.0.0.0", server_port=7860)
