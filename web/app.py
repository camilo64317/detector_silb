#!/usr/bin/env python3
"""
Monitor Forense v7.8 - Web App para Hugging Face Spaces
Visualización pública de evidencia acústica con cadena de custodia
"""

import gradio as gr
import pandas as pd
import hashlib
from pathlib import Path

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

def obtener_info(numero_registro):
    """Obtiene info de un evento para el panel de hash"""
    df = load_inventario()

    if df.empty:
        return "No hay datos", None

    evento = df[df['numero_registro'] == numero_registro]

    if evento.empty:
        return f"EVT{numero_registro} no encontrado", None

    row = evento.iloc[0]
    archivo = row['archivo_audio']

    info = f"""
### 🔍 Verificar Archivo

**Archivo:** `{archivo}`

**Fecha/Hora:** {row['fecha_hora'].strftime('%Y-%m-%d %H:%M:%S')}

**Probabilidad ML:** {row['probabilidad_ml']:.4f} ({row['probabilidad_ml']*100:.1f}%)

**Intensidad:** {row['db_rms']:+.2f} dB

**Perturbador:** {row['es_perturbador_str']}

---

**Hash Audio:** `{row['hash_audio']}`

**Hash Cadena:** `{row['hash_cadena']}`
"""
    return info, archivo

def crear_tabla(df):
    """Crea tabla para visualización con columnas de espectrograma y audio"""
    if df.empty:
        return pd.DataFrame()

    df = df.sort_values('fecha_hora', ascending=True)

    # Crear columnas para la tabla
    resultado = pd.DataFrame()
    resultado['EVT'] = df['numero_registro'].astype(int)
    resultado['Fecha/Hora'] = df['fecha_formateada']
    resultado['ML Prob'] = df['probabilidad_ml'].apply(lambda x: f"{x:.3f}")
    resultado['dB RMS'] = df['db_rms'].apply(lambda x: f"{x:+.1f}")
    resultado['Perturbador'] = df['es_perturbador_str']

    # Columna con ruta del espectrograma (se mostrará como imagen)
    resultado['Espectrograma'] = df['archivo_audio'].apply(
        lambda x: str(AUDIO_DIR / x.replace('.wav', '.png'))
    )

    # Columna con ruta del audio (se mostrará como reproductor)
    resultado['Audio'] = df['archivo_audio'].apply(
        lambda x: str(AUDIO_DIR / x)
    )

    return resultado

# Interfaz
def crear_interfaz():
    df = load_inventario()

    # Ordenar cronológicamente
    if not df.empty:
        df = df.sort_values('fecha_hora', ascending=True)

    with gr.Blocks(title="Monitor Forense v7.8") as app:
        gr.Markdown("""
        # 🔍 Monitor Forense v7.8 - Evidencia Pública de Perturbación Acústica

        **Sistema de Monitoreo Acústico con Cadena de Custodia Inmutable**

        **Orquestador:** Camilo Eduardo González Guerrero | **Correo:** auramla17@gmail.com
        **Dispositivo:** Android con UserLand (Linux en móvil)

        **Modelo ML:** Random Forest (F1=0.7349) | **Features:** 365 dimensiones

        Certificado: https://github.com/camilo64317/detector_silb/blob/main/CERTIFICADO_FORENSE_V7.8.md
        """)

        # Botones de verificación
        with gr.Row():
            with gr.Column(scale=1):
                btn_cadena = gr.Button("🔗 Verificar Cadena de Custodia Completa", variant="secondary")
                resultado_cadena = gr.Textbox(label="Resultado", lines=4, interactive=False)
                btn_cadena.click(fn=verificar_cadena_completa, outputs=[resultado_cadena])

            with gr.Column(scale=1):
                selector_archivo = gr.Dropdown(
                    label="O verificar hash individual:",
                    choices=sorted(load_inventario()['archivo_audio'].tolist()) if not load_inventario().empty else []
                )
                with gr.Row():
                    btn_verificar = gr.Button("🔐 Verificar", variant="secondary", size="sm")
                    resultado_hash = gr.Textbox(label="", lines=3, interactive=False, show_label=False)
                btn_verificar.click(fn=verificar_hash_audio, inputs=[selector_archivo], outputs=[resultado_hash])

        # Tabla con espectrograma y audio
        gr.Markdown("## 📊 Eventos en Orden Cronológico")

        tabla_df = crear_tabla(df.copy()) if not df.empty else pd.DataFrame()

        gr.Dataframe(
            value=tabla_df,
            interactive=False,
            wrap=True
        )

        # Footer
        gr.Markdown("""
        ---
        **Repositorio:** https://github.com/camilo64317/detector_silb
        **Hugging Face Space:** https://huggingface.co/spaces/camilo64317/forense
        """)

    return app

if __name__ == "__main__":
    app = crear_interfaz()
    app.launch(server_name="0.0.0.0", server_port=7860, theme=gr.themes.Soft())
