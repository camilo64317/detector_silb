# Monitor Forense v7.8 - Hugging Face Space

## URL Pública

**https://huggingface.co/spaces/camilo64317/forense**

## Descripción

Portal web público para consulta de evidencia acústica forense con cadena de custodia inmutable.

## Características

- **Tabla Cronológica**: Todos los eventos registrados en orden temporal
- **Reproducción de Audio**: Player integrado para cada evento
- **Espectrogramas**: Visualización gráfica de cada evento perturbador
- **Verificador de Hash**: Validación SHA-256 de archivos individuales
- **Cadena de Custodia**: Verificación completa de toda la cadena criptográfica

## Arquitectura

```
web/
├── app.py                      # Aplicación Gradio
├── requirements.txt            # Dependencias (gradio, pandas)
├── README.md                   # Frontmatter para Hugging Face Spaces
└── evidencia/
    ├── INVENTARIO_MAESTRO.csv  # Inventario maestro (15 columnas)
    └── audio/                  # Archivos WAV, PNG, JSON por evento
```

## Configuración del Space

| Parámetro | Valor |
|-----------|-------|
| **SDK** | Gradio 4.44.0 |
| **Python** | 3.10 |
| **Hardware** | CPU Basic |
| **Estado** | RUNNING |

## Estructura de la Interfaz

1. **Panel Superior**: Botones de verificación (hash individual y cadena completa)
2. **Centro**: Tabla de eventos cronológica
3. **Panel Inferior Izquierdo**: Información detallada del evento y hashes
4. **Panel Inferior Derecho**: Reproductor de audio y espectrograma

## Eventos en Prueba (EVT0080-EVT0089)

El Space contiene inicialmente los últimos 10 eventos como demostración:

| EVT | Fecha/Hora | ML Prob | dB RMS | Perturbador |
|-----|------------|---------|--------|-------------|
| 0080 | 2026-05-10T02:45:33 | 0.631 | -47.2 | No |
| 0081 | 2026-05-10T02:46:14 | 0.610 | -43.9 | No |
| 0082 | 2026-05-10T02:46:47 | 0.724 | -52.8 | No |
| 0083 | 2026-05-10T03:56:55 | 0.473 | -55.3 | No |
| 0084 | 2026-05-10T03:57:27 | 0.551 | -56.8 | No |
| 0085 | 2026-05-10T03:57:53 | 0.601 | -31.7 | 🔥 SÍ |
| 0086 | 2026-05-10T04:40:08 | 0.365 | -56.6 | No |
| 0087 | 2026-05-10T04:41:08 | 0.360 | -29.8 | 🔥 SÍ |
| 0088 | 2026-05-10T04:41:49 | 0.353 | -53.7 | No |
| 0089 | 2026-05-10T05:00:04 | 0.463 | -50.1 | No |

**Nota**: EVT0089 marca el hito de madurez del sistema (primer evento post-fase de pruebas).

## Auto-Upload en Tiempo Real

El monitor (`sistema/monitor_ml.py`) está configurado para subir automáticamente cada nuevo evento al Space inmediatamente después del envío del email de alerta.

```python
# Después de cada evento EVT:
subir_a_huggingface(nombre, wav_path, png_path, json_path, inventario_data)
```

## Verificación de Integridad

Cualquier usuario puede verificar la integridad de los archivos directamente desde la interfaz web:

1. Seleccionar un archivo del dropdown "Hash Individual"
2. Click en "Verificar Hash"
3. Comparar hash calculado vs hash registrado

Para verificación de toda la cadena:
1. Click en "Verificar Toda la Cadena"
2. El sistema valida todos los hashes encadenados

## Modelo ML

| Parámetro | Valor |
|-----------|-------|
| **Algoritmo** | Random Forest |
| **Features** | 365 dimensiones |
| **F1-Score** | 0.7349 |
| **Corpus** | 88 positivos + 765 negativos |
| **Umbral EVT** | ≥ 0.35 probabilidad |

## Repositorio

https://github.com/camilo64317/detector_silb

## Certificado Forense Completo

https://github.com/camilo64317/detector_silb/blob/main/CERTIFICADO_FORENSE_V7.8.md
