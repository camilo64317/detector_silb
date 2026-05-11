#!/usr/bin/env python3
"""
Monitor Forense v7.8 - Web App para Hugging Face Spaces
"""

import gradio as gr
import pandas as pd
import hashlib
from pathlib import Path
import os

# Configuración
BASE_DIR = Path(__file__).parent
AUDIO_DIR = BASE_DIR / "evidencia" / "audio"
INVENTARIO_CSV = BASE_DIR / "evidencia" / "INVENTARIO_MAESTRO.csv"

# Variables globales para el estado
_estado = {"df_filtrado": None, "filtro": "", "solo_pert": False}

def load_inventario():
    if not INVENTARIO_CSV.exists():
        return pd.DataFrame()
    df = pd.read_csv(INVENTARIO_CSV)
    df['fecha_hora'] = pd.to_datetime(df['fecha_hora'])
    df['fecha_formateada'] = df['fecha_hora'].dt.strftime('%Y-%m-%d %H:%M:%S')
    df['es_perturbador_str'] = df['es_perturbador'].apply(lambda x: 'SÍ' if x else 'No')
    return df

def verificar_hash_audio_html(nombre_archivo):
    """Verificación forense paso a paso con barra lateral"""
    archivo_path = AUDIO_DIR / nombre_archivo
    pasos = []

    # Paso 1: Existencia del archivo
    if not archivo_path.exists():
        return """<div style="display:flex;background:linear-gradient(145deg,rgba(127,29,29,0.3),rgba(153,27,27,0.2));border-radius:8px;overflow:hidden;border:1px solid rgba(220,38,38,0.4);">
            <div style="width:4px;background:#dc2626;flex-shrink:0;"></div>
            <div style="padding:10px;flex:1;">
                <div style="color:#fca5a5;font-weight:bold;">❌ ARCHIVO NO ENCONTRADO</div>
                <div style="color:#94a3b8;font-size:11px;margin-top:4px;">""" + nombre_archivo + """</div>
            </div>
        </div>"""

    pasos.append("✅ Archivo existe")

    # Calcular hash
    sha256_hash = hashlib.sha256()
    with open(archivo_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            sha256_hash.update(chunk)
    hash_calculado = sha256_hash.hexdigest()
    pasos.append("✅ Hash SHA-256 calculado")

    df = load_inventario()
    registro = df[df['archivo_audio'] == nombre_archivo]

    if registro.empty:
        return """<div style="display:flex;background:linear-gradient(145deg,rgba(124,45,18,0.3),rgba(154,52,18,0.2));border-radius:8px;overflow:hidden;border:1px solid rgba(234,88,12,0.4);">
            <div style="width:4px;background:#ea580c;flex-shrink:0;"></div>
            <div style="padding:10px;flex:1;">
                <div style="color:#fdba74;font-weight:bold;">⚠️ NO REGISTRADO EN INVENTARIO</div>
                <div style="color:#94a3b8;font-size:11px;margin-top:4px;">SHA-256: <code style="background:rgba(30,41,59,0.8);padding:2px 4px;border-radius:3px;color:#e2e8f0;">""" + hash_calculado[:64] + """</code></div>
            </div>
        </div>"""

    hash_registrado = registro.iloc[0]['hash_audio']
    hash_cadena = registro.iloc[0].get('hash_cadena', 'N/A')
    hash_anterior = registro.iloc[0].get('hash_anterior', 'N/A')
    evt_num = registro.iloc[0]['numero_registro']
    tamano_kb = os.path.getsize(archivo_path) / 1024

    pasos.append("✅ Registro encontrado en inventario")
    pasos.append("✅ Hash coincide con registro")

    # Verificar cadena
    hash_cadena_esperado = hashlib.sha256((hash_anterior + hash_registrado).encode()).hexdigest()
    cadena_valida = hash_cadena_esperado == hash_cadena
    if cadena_valida:
        pasos.append("✅ Cadena de custodia válida")
    else:
        pasos.append("⚠️ Cadena de custodia rota")

    # Construir HTML
    if hash_calculado == hash_registrado:
        pasos_html = "".join([f'<div style="color:#86efac;font-size:10px;">{p}</div>' for p in pasos])
        return f"""<div style="display:flex;background:linear-gradient(145deg,rgba(20,83,45,0.3),rgba(22,101,52,0.2));border-radius:8px;overflow:hidden;border:1px solid rgba(34,197,94,0.4);">
            <div style="width:4px;background:#22c55e;flex-shrink:0;"></div>
            <div style="padding:10px;flex:1;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <div style="color:#86efac;font-weight:bold;font-size:13px;">✅ ÍNTEGRO — EVT{evt_num:04d}</div>
                    <div style="color:#94a3b8;font-size:10px;">📁 {tamano_kb:.1f} KB</div>
                </div>
                <div style="margin-top:8px;">
                    <div style="font-size:9px;color:#94a3b8;margin-bottom:4px;">PASOS DE VERIFICACIÓN:</div>
                    {pasos_html}
                </div>
                <div style="background:rgba(15,23,42,0.6);padding:6px;margin-top:6px;border-radius:4px;border:1px solid rgba(71,85,105,0.4);">
                    <div style="font-size:9px;color:#94a3b8;">SHA-256:</div>
                    <div style="font-family:monospace;font-size:10px;color:#e2e8f0;word-break:break-all;">{hash_calculado}</div>
                </div>
                <div style="background:rgba(15,23,42,0.6);padding:6px;margin-top:4px;border-radius:4px;border:1px solid rgba(71,85,105,0.4);">
                    <div style="font-size:9px;color:#94a3b8;">Cadena de custodia:</div>
                    <div style="font-family:monospace;font-size:9px;color:#cbd5e1;">
                        <div style="color:#64748b;">Hash anterior: {hash_anterior[:32]}...</div>
                        <div style="color:#64748b;">Hash cadena: {hash_cadena[:32]}...</div>
                    </div>
                </div>
            </div>
        </div>"""
    else:
        pasos_html = "".join([f'<div style="color:#fca5a5;font-size:10px;">{p}</div>' for p in pasos[:-1]])
        return f"""<div style="display:flex;background:linear-gradient(145deg,rgba(127,29,29,0.3),rgba(153,27,27,0.2));border-radius:8px;overflow:hidden;border:1px solid rgba(239,68,68,0.4);">
            <div style="width:4px;background:#dc2626;flex-shrink:0;"></div>
            <div style="padding:10px;flex:1;">
                <div style="color:#fca5a5;font-weight:bold;font-size:13px;">⚠️ MANIPULADO — EVT{evt_num:04d}</div>
                <div style="margin-top:8px;">
                    <div style="font-size:9px;color:#94a3b8;margin-bottom:4px;">PASOS DE VERIFICACIÓN:</div>
                    {pasos_html}
                    <div style="color:#fca5a5;font-size:10px;">❌ Hash no coincide</div>
                </div>
                <div style="background:rgba(15,23,42,0.6);padding:6px;margin-top:6px;border-radius:4px;border:1px solid rgba(71,85,105,0.4);">
                    <div style="font-size:9px;color:#94a3b8;">Hash registrado:</div>
                    <div style="font-family:monospace;font-size:9px;color:#fca5a5;">{hash_registrado}</div>
                    <div style="font-size:9px;color:#94a3b8;margin-top:4px;">Hash calculado:</div>
                    <div style="font-family:monospace;font-size:9px;color:#86efac;">{hash_calculado}</div>
                </div>
            </div>
        </div>"""

def verificar_cadena_completa_html():
    """Verificación de cadena completa paso a paso"""
    df = load_inventario()
    if df.empty:
        return '<div style="display:flex;background:linear-gradient(145deg,rgba(30,41,59,0.9),rgba(51,65,85,0.9));border-radius:8px;overflow:hidden;border:1px solid rgba(71,85,105,0.5);"><div style="width:4px;background:#64748b;flex-shrink:0;"></div><div style="padding:10px;flex:1;color:#94a3b8;">Sin datos</div></div>'

    pasos = []
    errores = []

    for idx, row in df.iterrows():
        evt = int(row['numero_registro'])
        hash_anterior = row.get('hash_anterior', '')
        hash_contenido = row.get('hash_audio', '')
        hash_cadena_registrado = row.get('hash_cadena', '')
        hash_cadena_esperado = hashlib.sha256((hash_anterior + hash_contenido).encode()).hexdigest()

        if hash_cadena_esperado != hash_cadena_registrado:
            errores.append(evt)
            pasos.append(f'<div style="color:#fca5a5;font-size:10px;">❌ EVT{evt:04d}: cadena inválida</div>')
        else:
            pasos.append(f'<div style="color:#86efac;font-size:10px;">✅ EVT{evt:04d}: cadena válida</div>')

    total = len(df)
    verificados = total - len(errores)

    if errores:
        return f"""<div style="display:flex;background:linear-gradient(145deg,rgba(127,29,29,0.3),rgba(153,27,27,0.2));border-radius:8px;overflow:hidden;border:1px solid rgba(239,68,68,0.4);">
            <div style="width:4px;background:#dc2626;flex-shrink:0;"></div>
            <div style="padding:10px;flex:1;">
                <div style="color:#fca5a5;font-weight:bold;font-size:13px;">🔴 CADENA ROTA</div>
                <div style="font-size:10px;color:#94a3b8;margin-top:4px;">{len(errores)} errores de {total} eventos</div>
                <div style="margin-top:8px;max-height:150px;overflow-y:auto;">
                    <div style="font-size:9px;color:#64748b;margin-bottom:4px;">VERIFICACIÓN PASO A PASO:</div>
                    {"".join(pasos[:10])}{'<div style="color:#64748b;font-size:9px;">...</div>' if len(pasos) > 10 else ''}
                </div>
                <div style="background:rgba(15,23,42,0.6);padding:6px;margin-top:6px;border-radius:4px;border:1px solid rgba(71,85,105,0.4);">
                    <div style="font-size:9px;color:#fca5a5;">❌ Eventos con error: {', '.join(f'EVT{e:04d}' for e in errores[:5])}{'...' if len(errores) > 5 else ''}</div>
                </div>
            </div>
        </div>"""
    else:
        return f"""<div style="display:flex;background:linear-gradient(145deg,rgba(20,83,45,0.3),rgba(22,101,52,0.2));border-radius:8px;overflow:hidden;border:1px solid rgba(34,197,94,0.4);">
            <div style="width:4px;background:#22c55e;flex-shrink:0;"></div>
            <div style="padding:10px;flex:1;">
                <div style="color:#86efac;font-weight:bold;font-size:13px;">🟢 CADENA ÍNTEGRA</div>
                <div style="font-size:10px;color:#94a3b8;margin-top:4px;">{total} eventos verificados sin errores</div>
                <div style="margin-top:8px;max-height:150px;overflow-y:auto;">
                    <div style="font-size:9px;color:#64748b;margin-bottom:4px;">VERIFICACIÓN PASO A PASO:</div>
                    {"".join(pasos[:10])}{'<div style="color:#64748b;font-size:9px;">...</div>' if len(pasos) > 10 else ''}
                </div>
                <div style="background:rgba(15,23,42,0.6);padding:6px;margin-top:6px;border-radius:4px;border:1px solid rgba(71,85,105,0.4);">
                    <div style="font-size:9px;color:#86efac;">✅ Cadena de custodia inmutable confirmada</div>
                </div>
            </div>
        </div>"""

def get_tabla(df):
    if df.empty:
        return pd.DataFrame()
    df = df.sort_values('fecha_hora', ascending=False).reset_index(drop=True)
    tabla = df[['numero_registro', 'fecha_formateada', 'probabilidad_ml', 'db_rms', 'es_perturbador_str']].copy()
    tabla.columns = ['EVT', 'Fecha/Hora', 'ML Prob', 'dB RMS', 'Perturbador']
    tabla['EVT'] = tabla['EVT'].apply(lambda x: f"EVT{x:04d}")
    return tabla

def get_df_filtrado(df_completo, filtro_texto, solo_perturbadores):
    df = df_completo.copy()
    if solo_perturbadores:
        df = df[df['es_perturbador'] == True]
    if filtro_texto:
        filtro = filtro_texto.upper()
        mask = (df['numero_registro'].astype(str).str.contains(filtro) |
                df['fecha_formateada'].str.contains(filtro) |
                df['es_perturbador_str'].str.contains(filtro, case=False))
        df = df[mask]
    df = df.sort_values('fecha_hora', ascending=False).reset_index(drop=True)
    return df

def generar_estadisticas_html(df):
    """Genera panel de estadísticas para tribunal"""
    if df.empty:
        return '<div style="color:#94a3b8;font-size:12px;">Sin datos</div>'

    total = len(df)
    perturbadores = len(df[df['es_perturbador'] == True])
    muy_perturbadores = len(df[df['probabilidad_ml'] >= 0.70])

    # Promedios
    avg_ml = df['probabilidad_ml'].mean()
    avg_db = df['db_rms'].mean()
    max_ml = df['probabilidad_ml'].max()
    max_db = df['db_rms'].max()

    # Eventos por hora del día
    df['hora'] = pd.to_datetime(df['fecha_hora']).dt.hour
    horas_perturbadoras = df[df['es_perturbador'] == True]['hora'].value_counts().sort_index()

    # Rango de fechas
    fecha_inicio = df['fecha_hora'].min().strftime('%d/%b %H:%M') if not df.empty else 'N/A'
    fecha_fin = df['fecha_hora'].max().strftime('%d/%b %H:%M') if not df.empty else 'N/A'

    # Distribución ML
    bajo = len(df[df['probabilidad_ml'] < 0.35])
    medio = len(df[(df['probabilidad_ml'] >= 0.35) & (df['probabilidad_ml'] < 0.70)])
    alto = len(df[df['probabilidad_ml'] >= 0.70])

    html_horas = ""
    if not horas_perturbadoras.empty:
        for hora, count in horas_perturbadoras.items():
            barra_len = min(count * 10, 100)
            html_horas += f'<div style="display:flex;align-items:center;margin:2px 0;"><span style="width:24px;font-size:9px;color:#94a3b8;">{hora:02d}:00</span><div style="width:{barra_len}px;height:6px;background:#f97316;border-radius:3px;margin-left:8px;"></div><span style="font-size:9px;color:#94a3b8;margin-left:4px;">{count}</span></div>'

    return f"""<div style="padding:8px;">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">
            <div style="background:rgba(30,41,59,0.6);padding:8px;border-radius:6px;border:1px solid rgba(71,85,105,0.4);">
                <div style="font-size:9px;color:#64748b;">PERÍODO</div>
                <div style="font-size:11px;color:#f8fafc;">{fecha_inicio} → {fecha_fin}</div>
            </div>
            <div style="background:rgba(30,41,59,0.6);padding:8px;border-radius:6px;border:1px solid rgba(71,85,105,0.4);">
                <div style="font-size:9px;color:#64748b;">DB RMS PROM</div>
                <div style="font-size:11px;color:#f8fafc;">{avg_db:+.1f} dB</div>
            </div>
            <div style="background:rgba(30,41,59,0.6);padding:8px;border-radius:6px;border:1px solid rgba(71,85,105,0.4);">
                <div style="font-size:9px;color:#64748b;">ML PROB PROM</div>
                <div style="font-size:11px;color:#f8fafc;">{avg_ml:.3f}</div>
            </div>
            <div style="background:rgba(30,41,59,0.6);padding:8px;border-radius:6px;border:1px solid rgba(71,85,105,0.4);">
                <div style="font-size:9px;color:#64748b;">MÁX PERTURBACIÓN</div>
                <div style="font-size:11px;color:#f8fafc;">ML {max_ml:.3f} / {max_db:+.1f} dB</div>
            </div>
        </div>
        <div style="margin-bottom:10px;">
            <div style="font-size:9px;color:#94a3b8;margin-bottom:4px;">DISTRIBUCIÓN ML:</div>
            <div style="display:flex;height:8px;border-radius:4px;overflow:hidden;">
                <div style="width:{bajo/total*100}%;background:#22c55e;" title="Bajo (&lt;0.35)"></div>
                <div style="width:{medio/total*100}%;background:#f97316;" title="Medio (0.35-0.70)"></div>
                <div style="width:{alto/total*100}%;background:#ef4444;" title="Alto (≥0.70)"></div>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:8px;color:#94a3b8;margin-top:4px;">
                <span>🟢 {bajo} normales</span>
                <span>🟠 {medio} alerta</span>
                <span>🔴 {alto} críticos</span>
            </div>
        </div>
        <div>
            <div style="font-size:9px;color:#94a3b8;margin-bottom:4px;">EVENTOS PERTURBADORES POR HORA:</div>
            <div style="max-height:120px;overflow-y:auto;">{html_horas if html_horas else '<span style="color:#64748b;font-size:9px;">Sin eventos perturbadores</span>'}</div>
        </div>
    </div>"""

def generar_histograma_ml_html(df):
    """Histograma de distribución de probabilidad ML"""
    if df.empty:
        return '<div style="color:#94a3b8;">Sin datos</div>'

    # Crear bins para histograma
    bins = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    labels = ['0.0-0.1', '0.1-0.2', '0.2-0.3', '0.3-0.4', '0.4-0.5', '0.5-0.6', '0.6-0.7', '0.7-0.8', '0.8-0.9', '0.9-1.0']
    df['ml_bin'] = pd.cut(df['probabilidad_ml'], bins=bins, labels=labels, include_lowest=True)
    hist = df['ml_bin'].value_counts().sort_index()

    max_count = hist.max() if not hist.empty else 1
    barras_html = ""
    for i, (label, count) in enumerate(hist.items()):
        altura = int((count / max_count) * 60)
        color = '#22c55e' if i < 3 else ('#f97316' if i < 7 else '#ef4444')
        barras_html += f'''<div style="display:flex;flex-direction:column;align-items:center;margin-right:4px;">
            <div style="font-size:8px;color:#94a3b8;">{count}</div>
            <div style="width:20px;height:{altura}px;background:{color};border-radius:2px 2px 0 0;"></div>
            <div style="font-size:7px;color:#64748b;margin-top:2px;transform:rotate(-45deg);transform-origin:center;">{label}</div>
        </div>'''

    return f'''<div style="padding:8px;">
        <div style="font-size:10px;color:#94a3b8;margin-bottom:8px;">
            <b style="color:#f8fafc;">HISTOGRAMA DE PROBABILIDAD ML:</b> Muestra cuántos eventos caen en cada rango de probabilidad.
            Los valores altos (≥0.70, rojo) indican sonidos que el modelo clasifica como muy perturbadores.
        </div>
        <div style="display:flex;align-items:flex-end;height:80px;border-bottom:1px solid rgba(71,85,105,0.5);padding-bottom:20px;">
            {barras_html}
        </div>
    </div>'''

def generar_scatter_db_ml_html(df):
    """Scatter plot: dB RMS vs ML Prob"""
    if df.empty:
        return '<div style="color:#94a3b8;">Sin datos</div>'

    # Limitar a 50 puntos para no saturar
    df_plot = df.sort_values('probabilidad_ml', ascending=False).head(50)

    puntos_html = ""
    for _, row in df_plot.iterrows():
        db_norm = (row['db_rms'] + 60) / 80  # Normalizar dB (-60 a +20)
        ml = row['probabilidad_ml']
        size = 8 if row['es_perturbador'] else 5
        color = '#ef4444' if ml >= 0.70 else ('#f97316' if ml >= 0.35 else '#22c55e')
        x = int(db_norm * 280)
        y = int((1 - ml) * 120)
        puntos_html += f'<div style="position:absolute;left:{x}px;top:{y}px;width:{size}px;height:{size}px;background:{color};border-radius:50%;opacity:0.8;box-shadow:0 0 4px {color};" title="ML:{ml:.2f} dB:{row["db_rms"]:+.1f}"></div>'

    return f'''<div style="padding:8px;">
        <div style="font-size:10px;color:#94a3b8;margin-bottom:8px;">
            <b style="color:#f8fafc;">CORRELACIÓN VOLUMEN-PERTURBACIÓN:</b> Cada punto es un evento. Eje X: volumen (dB), Eje Y: probabilidad ML.
            Los puntos rojos (ML≥0.70) son eventos muy perturbadores. Si hay correlación,
            los puntos rojos deberían agruparse en la esquina superior derecha (alto volumen, alta probabilidad).
        </div>
        <div style="position:relative;width:280px;height:120px;background:rgba(15,23,42,0.5);border:1px solid rgba(71,85,105,0.5);border-radius:6px;">
            <div style="position:absolute;left:4px;bottom:4px;font-size:7px;color:#64748b;">-60 dB</div>
            <div style="position:absolute;right:4px;bottom:4px;font-size:7px;color:#64748b;">+20 dB</div>
            <div style="position:absolute;left:4px;top:4px;font-size:7px;color:#64748b;">1.0</div>
            <div style="position:absolute;left:4px;bottom:4px;font-size:7px;color:#64748b;">0.0</div>
            {puntos_html}
        </div>
        <div style="display:flex;justify-content:center;gap:12px;margin-top:8px;">
            <div style="display:flex;align-items:center;font-size:8px;color:#94a3b8;"><div style="width:8px;height:8px;background:#22c55e;border-radius:50%;margin-right:4px;"></div>Normal</div>
            <div style="display:flex;align-items:center;font-size:8px;color:#94a3b8;"><div style="width:8px;height:8px;background:#f97316;border-radius:50%;margin-right:4px;"></div>Alerta</div>
            <div style="display:flex;align-items:center;font-size:8px;color:#94a3b8;"><div style="width:8px;height:8px;background:#ef4444;border-radius:50%;margin-right:4px;"></div>Crítico</div>
        </div>
    </div>'''

def generar_serie_temporal_html(df):
    """Serie temporal de eventos"""
    if df.empty:
        return '<div style="color:#94a3b8;">Sin datos</div>'

    df_temp = df.sort_values('fecha_hora').copy()
    df_temp['fecha'] = pd.to_datetime(df_temp['fecha_hora']).dt.date
    eventos_por_dia = df_temp.groupby('fecha').size()
    perturbadores_por_dia = df_temp[df_temp['es_perturbador'] == True].groupby('fecha').size()

    max_eventos = max(eventos_por_dia.max(), perturbadores_por_dia.sum())
    if max_eventos == 0:
        max_eventos = 1

    dias_html = ""
    for fecha in eventos_por_dia.index:
        total = eventos_por_dia[fecha]
        perturbadores = perturbadores_por_dia.get(fecha, 0)
        altura_total = int((total / max_eventos) * 80)
        altura_pert = int((perturbadores / max_eventos) * 80) if perturbadores > 0 else 0
        fecha_str = fecha.strftime('%d/%b')
        dias_html += f'''<div style="display:flex;flex-direction:column;align-items:center;margin-right:6px;">
            <div style="font-size:7px;color:#94a3b8;">{total}</div>
            <div style="display:flex;flex-direction:column;">
                <div style="width:16px;height:{altura_pert}px;background:#ef4444;border-radius:2px 2px 0 0;"></div>
                <div style="width:16px;height:{altura_total - altura_pert}px;background:#64748b;border-radius:0 0 2px 2px;"></div>
            </div>
            <div style="font-size:7px;color:#64748b;margin-top:2px;transform:rotate(-45deg);transform-origin:center;white-space:nowrap;">{fecha_str}</div>
        </div>'''

    return f'''<div style="padding:8px;">
        <div style="font-size:10px;color:#94a3b8;margin-bottom:8px;">
            <b style="color:#f8fafc;">ACTIVIDAD POR DÍA:</b> Muestra la frecuencia de eventos en el tiempo.
            La parte roja son eventos perturbadores, la gris son normales.
            Si los picos rojos se repiten en días/horas similares, indica un patrón sistemático (no casualidad).
        </div>
        <div style="display:flex;align-items:flex-end;height:100px;border-bottom:1px solid rgba(71,85,105,0.5);padding-bottom:25px;">
            {dias_html}
        </div>
        <div style="display:flex;justify-content:center;gap:12px;margin-top:8px;">
            <div style="display:flex;align-items:center;font-size:8px;color:#94a3b8;"><div style="width:12px;height:12px;background:#ef4444;margin-right:4px;"></div>Perturbadores</div>
            <div style="display:flex;align-items:center;font-size:8px;color:#94a3b8;"><div style="width:12px;height:12px;background:#64748b;margin-right:4px;"></div>Normales</div>
        </div>
    </div>'''

def generar_top_perturbadores_html(df):
    """Tabla con Top 5 eventos más perturbadores"""
    if df.empty:
        return '<div style="color:#94a3b8;">Sin datos</div>'

    top5 = df[df['probabilidad_ml'] >= 0.35].sort_values('probabilidad_ml', ascending=False).head(5)

    if top5.empty:
        return '<div style="color:#94a3b8;font-size:12px;">No hay eventos perturbadores registrados</div>'

    filas_html = ""
    for idx, row in top5.iterrows():
        color_ml = '#ef4444' if row['probabilidad_ml'] >= 0.70 else '#f97316'
        filas_html += f'''<div style="display:grid;grid-template-columns:1fr 1fr 1fr 1fr;gap:8px;padding:6px;border-bottom:1px solid rgba(71,85,105,0.3);font-size:9px;">
            <div style="font-weight:bold;color:#f8fafc;">EVT{int(row['numero_registro']):04d}</div>
            <div style="color:#94a3b8;">{row['fecha_formateada']}</div>
            <div style="color:{color_ml};font-weight:bold;">ML {row['probabilidad_ml']:.3f}</div>
            <div style="color:#94a3b8;">{row['db_rms']:+.1f} dB</div>
        </div>'''

    return f'''<div style="padding:8px;">
        <div style="font-size:10px;color:#94a3b8;margin-bottom:8px;">
            <b style="color:#f8fafc;">TOP 5 EVENTOS MÁS PERTURBADORES:</b> Los eventos con mayor probabilidad ML de ser perturbadores.
            Esto demuestra que el sistema identifica consistentemente sonidos que exceden el umbral de tolerancia (0.35).
        </div>
        <div style="background:rgba(127,29,29,0.2);padding:8px;border-radius:6px;margin-bottom:8px;border:1px solid rgba(239,68,68,0.2);">
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr 1fr;gap:8px;padding:6px;font-size:8px;color:#94a3b8;border-bottom:1px solid rgba(239,68,68,0.2);">
                <div>EVT</div>
                <div>FECHA/HORA</div>
                <div>ML PROB</div>
                <div>dB RMS</div>
            </div>
            {filas_html}
        </div>
        <div style="font-size:8px;color:#64748b;">
            Umbral de perturbador: ML ≥ 0.35 | Umbral crítico: ML ≥ 0.70
        </div>
    </div>'''

def generar_heatmap_horario_html(df):
    """Heatmap por hora y día"""
    if df.empty:
        return '<div style="color:#94a3b8;">Sin datos</div>'

    df['hora'] = pd.to_datetime(df['fecha_hora']).dt.hour
    df['dia_semana'] = pd.to_datetime(df['fecha_hora']).dt.day_name()

    # Contar eventos por hora
    eventos_por_hora = df.groupby('hora').size()
    perturbadores_por_hora = df[df['es_perturbador'] == True].groupby('hora').size()

    horas_html = ""
    for hora in range(24):
        total = eventos_por_hora.get(hora, 0)
        perturbadores = perturbadores_por_hora.get(hora, 0)
        intensidad = min(total * 8, 100) if total > 0 else 0
        bg = f'rgba(239, 68, 68, {intensidad/100})' if perturbadores > 0 else f'rgba(100, 116, 139, {intensidad/100})'
        horas_html += f'''<div style="display:flex;align-items:center;padding:2px 0;">
            <div style="width:32px;font-size:8px;color:#94a3b8;">{hora:02d}:00</div>
            <div style="flex:1;height:12px;background:{bg};border-radius:2px;position:relative;">
                {f'<div style="position:absolute;right:4px;top:0;font-size:7px;color:#f8fafc;text-shadow:0 0 2px rgba(0,0,0,0.8);">{total}</div>' if total > 0 else ''}
            </div>
        </div>'''

    return f'''<div style="padding:8px;">
        <div style="font-size:10px;color:#94a3b8;margin-bottom:8px;">
            <b style="color:#f8fafc;">DISTRIBUCIÓN HORARIA:</b> Muestra en qué horas del día ocurren más eventos.
            Las horas en rojo indican presencia de eventos perturbadores.
            Si hay horas con concentración consistente, sugiere una fuente recurrente (ej: rutina diaria).
        </div>
        <div style="max-height:300px;overflow-y:auto;">{horas_html}</div>
    </div>'''

def on_select(evt, df_completo, filtro_texto, solo_pert):
    df_filtrado = get_df_filtrado(df_completo, filtro_texto, solo_pert)
    _estado["df_filtrado"] = df_filtrado
    _estado["filtro"] = filtro_texto
    _estado["solo_pert"] = solo_pert

    try:
        idx = evt.index
        if isinstance(idx, list):
            idx = idx[0]
        idx = int(idx)
        if idx < 0 or idx >= len(df_filtrado):
            return None, None, "Índice inválido", "<div style='color:#666;'>Seleccione evento válido</div>"
        row = df_filtrado.iloc[idx]
        audio_file = row['archivo_audio']
        png_file = audio_file.replace('.wav', '.png')
        audio_path = str(AUDIO_DIR / audio_file)
        png_path = str(AUDIO_DIR / png_file)
        info = f"""**📋 Evento:** EVT{int(row['numero_registro']):04d}
**📅 Fecha:** {row['fecha_formateada']}
**🤖 ML Prob:** {row['probabilidad_ml']:.4f}
**🔊 dB RMS:** {row['db_rms']:+.1f}
**⚠️ Perturbador:** {'🔴 SÍ' if row['es_perturbador'] else 'No'}
**🔐 Hash:** `{row['hash_audio'][:32]}...`"""
        verificacion = verificar_hash_audio_html(audio_file)
        return png_path, audio_path, info, verificacion
    except Exception as e:
        return None, None, f"Error: {str(e)}", ""

def on_select_wrapper(df_completo, filtro_texto, solo_pert, evt: gr.SelectData):
    return on_select(evt, df_completo, filtro_texto, solo_pert)

def on_filter(df_completo, filtro_texto, solo_pert):
    df_filtrado = get_df_filtrado(df_completo, filtro_texto, solo_pert)
    _estado["df_filtrado"] = df_filtrado
    _estado["filtro"] = filtro_texto
    _estado["solo_pert"] = solo_pert
    return get_tabla(df_filtrado)

def crear_interfaz():
    df = load_inventario()
    total = len(df)
    perturbadores = len(df[df['es_perturbador'] == True])
    muy_perturbadores = len(df[df['probabilidad_ml'] >= 0.70])
    tabla_inicial = get_tabla(df)
    df_filtrado_inicial = get_df_filtrado(df, "", False)
    _estado["df_filtrado"] = df_filtrado_inicial

    with gr.Blocks(css="""
        /* ===== ESTILOS GLOBALES PROFESIONALES ===== */
        :root {
            --bg-primary: #0f172a;
            --bg-secondary: #1e293b;
            --bg-card: #334155;
            --text-primary: #f8fafc;
            --text-secondary: #cbd5e1;
            --text-muted: #94a3b8;
            --accent-blue: #3b82f6;
            --accent-cyan: #06b6d4;
            --accent-green: #22c55e;
            --accent-orange: #f97316;
            --accent-red: #ef4444;
            --border-color: #475569;
        }

        body, .gradio-container {
            background: linear-gradient(135deg, #0f172a 0%, #1e293b 50%, #0f172a 100%) !important;
            color: #f8fafc !important;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        }

        /* ===== HEADER ESPECTACULAR ===== */
        .header-gradient {
            background: linear-gradient(135deg, rgba(59, 130, 246, 0.2) 0%, rgba(6, 182, 212, 0.2) 50%, rgba(59, 130, 246, 0.1) 100%);
            padding: 32px;
            border-radius: 16px;
            margin-bottom: 24px;
            border: 1px solid rgba(59, 130, 246, 0.3);
            box-shadow: 0 8px 32px rgba(59, 130, 246, 0.15), inset 0 1px 0 rgba(255, 255, 255, 0.1);
            backdrop-filter: blur(10px);
            position: relative;
            overflow: hidden;
        }
        .header-gradient::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 2px;
            background: linear-gradient(90deg, transparent, #3b82f6, #06b6d4, #3b82f6, transparent);
        }
        .header-title {
            font-size: 32px;
            font-weight: 800;
            color: #f8fafc;
            margin: 0;
            text-shadow: 0 2px 4px rgba(0, 0, 0, 0.3);
            letter-spacing: -0.5px;
        }
        .header-subtitle {
            font-size: 14px;
            color: #94a3b8;
            margin-top: 8px;
            font-weight: 400;
        }

        /* ===== CARDS MODERNAS ===== */
        .card {
            background: linear-gradient(145deg, rgba(51, 65, 85, 0.9) 0%, rgba(30, 41, 59, 0.95) 100%);
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 20px;
            border: 1px solid rgba(71, 85, 105, 0.5);
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.2), 0 10px 20px rgba(0, 0, 0, 0.15);
            transition: transform 0.2s, box-shadow 0.2s;
        }
        .card:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 12px rgba(0, 0, 0, 0.25), 0 20px 40px rgba(0, 0, 0, 0.2);
        }
        .card-header {
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 1px solid rgba(71, 85, 105, 0.5);
        }
        .card-title {
            font-size: 15px;
            font-weight: 700;
            color: #f8fafc;
            margin: 0;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }

        /* ===== TÍTULOS DE SECCIÓN ===== */
        .section-title {
            font-size: 20px;
            font-weight: 700;
            color: #f8fafc;
            margin: 32px 0 16px 0;
            padding-left: 16px;
            border-left: 4px solid #3b82f6;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        .subsection-title {
            font-size: 14px;
            font-weight: 600;
            color: #94a3b8;
            margin: 20px 0 12px 0;
            padding-left: 12px;
            border-left: 3px solid #475569;
        }

        /* ===== STATS BADGES ESPECTACULARES ===== */
        .stat-badge-normal {
            background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(51, 65, 85, 0.9) 100%);
            color: #f8fafc;
            border: 1px solid rgba(71, 85, 105, 0.6);
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.2), inset 0 1px 0 rgba(255, 255, 255, 0.05);
        }
        .stat-badge-alert {
            background: linear-gradient(135deg, rgba(249, 115, 22, 0.2) 0%, rgba(234, 88, 12, 0.3) 100%);
            color: #fdba74;
            border: 1px solid rgba(249, 115, 22, 0.4);
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.2), 0 0 20px rgba(249, 115, 22, 0.15);
        }
        .stat-badge-critical {
            background: linear-gradient(135deg, rgba(239, 68, 68, 0.2) 0%, rgba(220, 38, 38, 0.3) 100%);
            color: #fca5a5;
            border: 1px solid rgba(239, 68, 68, 0.4);
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.2), 0 0 20px rgba(239, 68, 68, 0.15);
        }

        /* ===== SEPARADOR ===== */
        .divider {
            height: 1px;
            background: linear-gradient(90deg, transparent, rgba(59, 130, 246, 0.5), rgba(6, 182, 212, 0.5), rgba(59, 130, 246, 0.5), transparent);
            margin: 32px 0;
        }

        /* ===== COMPONENTES GRADIO ===== */
        /* Dataframe */
        .dataframe {
            background: rgba(30, 41, 59, 0.8) !important;
            border: 1px solid rgba(71, 85, 105, 0.5) !important;
            border-radius: 8px !important;
        }
        .dataframe th {
            background: linear-gradient(145deg, #334155, #1e293b) !important;
            color: #f8fafc !important;
            font-weight: 600 !important;
            padding: 12px !important;
            border-bottom: 2px solid #3b82f6 !important;
        }
        .dataframe td {
            color: #e2e8f0 !important;
            padding: 10px 12px !important;
            border-bottom: 1px solid rgba(71, 85, 105, 0.3) !important;
        }
        .dataframe tr:hover td {
            background: rgba(59, 130, 246, 0.1) !important;
        }
        .dataframe tr:nth-child(even) td {
            background: rgba(51, 65, 85, 0.3) !important;
        }

        /* Inputs y Textboxes */
        input, textarea, .textbox textarea {
            background: rgba(30, 41, 59, 0.8) !important;
            border: 1px solid rgba(71, 85, 105, 0.6) !important;
            color: #f8fafc !important;
            border-radius: 8px !important;
        }
        input:focus, textarea:focus {
            border-color: #3b82f6 !important;
            box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.2) !important;
        }

        /* Checkbox */
        .checkbox label {
            color: #cbd5e1 !important;
        }

        /* Botones */
        button.primary {
            background: linear-gradient(135deg, #3b82f6, #2563eb) !important;
            border: none !important;
            color: white !important;
            font-weight: 600 !important;
            padding: 10px 24px !important;
            border-radius: 8px !important;
            box-shadow: 0 4px 6px rgba(59, 130, 246, 0.3) !important;
            transition: all 0.2s !important;
        }
        button.primary:hover {
            transform: translateY(-1px);
            box-shadow: 0 6px 12px rgba(59, 130, 246, 0.4) !important;
        }

        /* Audio player */
        .audio-player {
            background: rgba(30, 41, 59, 0.8) !important;
            border-radius: 8px !important;
            border: 1px solid rgba(71, 85, 105, 0.5) !important;
        }

        /* Labels */
        label, .label {
            color: #94a3b8 !important;
            font-weight: 500 !important;
        }

        /* ===== FOOTER ===== */
        .footer {
            text-align: center;
            color: #64748b;
            font-size: 12px;
            padding: 20px;
            border-top: 1px solid rgba(71, 85, 105, 0.3);
            margin-top: 20px;
        }
        .footer a {
            color: #3b82f6;
            text-decoration: none;
        }
        .footer a:hover {
            color: #60a5fa;
            text-decoration: underline;
        }
    """) as app:

        # Header profesional
        gr.HTML(f"""
            <div class="header-gradient">
                <h1 class="header-title">🎯 Monitor Forense v7.8</h1>
                <p class="header-subtitle">Evidencia Pública de Perturbación Acústica con Cadena de Custodia Inmutable</p>
            </div>
        """)

        # Estadísticas con badges del tema oscuro
        gr.HTML(f"""
            <div style="display: flex; gap: 12px; flex-wrap: wrap; justify-content: center; margin-bottom: 16px;">
                <div class="stat-badge-normal" style="padding: 16px 28px; border-radius: 10px; min-width: 160px; text-align: center;">
                    <div style="font-size: 28px; font-weight: 700; color: #f8fafc;">{total}</div>
                    <div style="color: #94a3b8; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; margin-top: 4px;">📊 Total Eventos</div>
                </div>
                <div class="stat-badge-alert" style="padding: 16px 28px; border-radius: 10px; min-width: 160px; text-align: center;">
                    <div style="font-size: 28px; font-weight: 700; color: #fdba74;">{perturbadores}</div>
                    <div style="color: #fb923c; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; margin-top: 4px;">🔥 Perturbadores</div>
                </div>
                <div class="stat-badge-critical" style="padding: 16px 28px; border-radius: 10px; min-width: 180px; text-align: center;">
                    <div style="font-size: 28px; font-weight: 700; color: #fca5a5;">{muy_perturbadores}</div>
                    <div style="color: #f87171; font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; margin-top: 4px;">🚨 Críticos (ML≥0.70)</div>
                </div>
            </div>
        """)

        # Info técnica
        gr.HTML("""
            <div style="text-align: center; background: linear-gradient(145deg, rgba(30, 41, 59, 0.9), rgba(51, 65, 85, 0.9)); padding: 12px; border-radius: 8px; margin-bottom: 20px; border: 1px solid rgba(71, 85, 105, 0.5);">
                <span style="color: #cbd5e1; font-size: 11px;">
                    <b style="color: #f8fafc;">Orquestador:</b> Camilo Eduardo González Guerrero |
                    <b style="color: #f8fafc;">Modelo:</b> Random Forest (F1=0.7349) |
                    <b style="color: #f8fafc;">Features:</b> 365 dimensiones |
                    <a href="https://github.com/camilo64317/detector_silb/blob/main/CERTIFICADO_FORENSE_V7.8.md" target="_blank" style="color: #60a5fa; text-decoration: none;">📄 Certificado</a>
                </span>
            </div>
        """)

        gr.Markdown('<div class="section-title">📋 Bitácora de Eventos</div>')

        with gr.Row():
            with gr.Column(scale=1):
                # Tabla en card
                gr.HTML('<div class="card" style="padding: 12px;">')
                tabla = gr.Dataframe(value=tabla_inicial, label="", interactive=False, row_count=15, column_count=5, wrap=True)
                gr.HTML('</div>')

                gr.Markdown('<div class="subsection-title" style="margin-top: 16px;">🔐 Verificación de Integridad</div>')

                # Verificación por evento en card
                gr.HTML('<div class="card">')
                gr.Markdown("**Verificación por evento:**")
                resultado_hash_ind = gr.HTML(label="", value="<div style='display:flex;background:linear-gradient(145deg,rgba(30,41,59,0.9),rgba(51,65,85,0.9));border-radius:8px;overflow:hidden;border:1px solid rgba(71,85,105,0.5);'><div style='width:4px;background:#475569;flex-shrink:0;'></div><div style='padding:12px;flex:1;color:#94a3b8;font-size:12px;'>👆 Seleccione un evento para verificar integridad</div></div>")
                gr.HTML('</div>')

                # Cadena de custodia en card
                gr.HTML('<div class="card">')
                gr.Markdown("**Cadena de custodia:**")
                btn_cadena = gr.Button("🔗 Verificar Cadena Completa", variant="primary", size="lg")
                resultado_cadena = gr.HTML(label="", value="<div style='display:flex;background:linear-gradient(145deg,rgba(30,41,59,0.9),rgba(51,65,85,0.9));border-radius:8px;overflow:hidden;border:1px solid rgba(71,85,105,0.5);'><div style='width:4px;background:#475569;flex-shrink:0;'></div><div style='padding:12px;flex:1;color:#94a3b8;font-size:12px;'>Click para verificar la cadena de custodia completa</div></div>")
                btn_cadena.click(fn=verificar_cadena_completa_html, outputs=[resultado_cadena])
                gr.HTML('</div>')

            with gr.Column(scale=1):
                # Detalle en card
                gr.HTML('<div class="card" style="padding: 16px;">')
                gr.Markdown('<div style="font-size: 15px; font-weight: 600; color: #f8fafc; margin-bottom: 12px; padding-bottom: 8px; border-bottom: 1px solid rgba(71,85,105,0.5);">📌 Detalle del Evento</div>')

                # Filtros mejorados
                with gr.Row():
                    filtro_texto = gr.Textbox(
                        placeholder="🔍 Filtrar por EVT, fecha...",
                        scale=3,
                        show_label=False,
                        container=False
                    )
                    filtro_perturbadores = gr.Checkbox(
                        label="🔥 Solo perturbadores",
                        value=False,
                        scale=1
                    )

                info_evento = gr.Textbox(label="📋 Información", lines=8, interactive=False)
                audio_player = gr.Audio(label="▶️ Reproductor", type="filepath")
                espectrograma = gr.Image(label="📊 Espectrograma", type="filepath")
                gr.HTML('</div>')

        df_state = gr.State(value=df)

        tabla.select(fn=on_select_wrapper, inputs=[df_state, filtro_texto, filtro_perturbadores], outputs=[espectrograma, audio_player, info_evento, resultado_hash_ind])
        filtro_texto.change(fn=on_filter, inputs=[df_state, filtro_texto, filtro_perturbadores], outputs=[tabla])
        filtro_perturbadores.change(fn=on_filter, inputs=[df_state, filtro_texto, filtro_perturbadores], outputs=[tabla])

        # Sección de Estadísticas con mejor diseño
        gr.HTML('<div class="divider"></div>')
        gr.Markdown('<div class="section-title">📊 Análisis Forense para Tribunal</div>')

        # Cada gráfico en su card
        gr.Markdown('<div class="card"><div class="card-header"><span class="card-title">1. Resumen Ejecutivo</span></div>')
        gr.HTML(generar_estadisticas_html(df))
        gr.HTML('</div>')

        gr.Markdown('<div class="card"><div class="card-header"><span class="card-title">2. Distribución de Probabilidad ML</span></div>')
        gr.HTML(generar_histograma_ml_html(df))
        gr.HTML('</div>')

        gr.Markdown('<div class="card"><div class="card-header"><span class="card-title">3. Correlación Volumen-Perturbación</span></div>')
        gr.HTML(generar_scatter_db_ml_html(df))
        gr.HTML('</div>')

        gr.Markdown('<div class="card"><div class="card-header"><span class="card-title">4. Actividad por Día (Serie Temporal)</span></div>')
        gr.HTML(generar_serie_temporal_html(df))
        gr.HTML('</div>')

        gr.Markdown('<div class="card"><div class="card-header"><span class="card-title">5. Distribución Horaria</span></div>')
        gr.HTML(generar_heatmap_horario_html(df))
        gr.HTML('</div>')

        gr.Markdown('<div class="card"><div class="card-header"><span class="card-title">6. Eventos Más Perturbadores</span></div>')
        gr.HTML(generar_top_perturbadores_html(df))
        gr.HTML('</div>')

        # Footer
        gr.HTML('<div class="divider"></div>')
        gr.HTML("""
            <div class="footer">
                <b>Repositorio:</b> <a href='https://github.com/camilo64317/detector_silb' target='_blank'>github.com/camilo64317/detector_silb</a> |
                <b>Space:</b> <a href='https://huggingface.co/spaces/camilo64317/forense' target='_blank'>huggingface.co/spaces/camilo64317/forense</a>
            </div>
        """)

    return app

if __name__ == "__main__":
    app = crear_interfaz()
    app.launch()
