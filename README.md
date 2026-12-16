# Sistema Forense de Monitoreo Acústico Judicial v8.0.3

> **Samsung A12 / MicroLinux (diciembre de 2026):** la adaptación actual se documenta en [MICROLINUX_A12.md](MICROLINUX_A12.md). La generación real de la huella acústica y el plan de reentrenamiento están en [HUELLA_A12.md](HUELLA_A12.md). Las cifras y rutas históricas de este README corresponden a etapas anteriores.

Sistema de vigilancia acústica forense para la detección automatizada de silbatos de alerta nocturna, con cadena de custodia completa y validez probatoria para procesos judiciales en Colombia.

**HITO DE MADUREZ:** EVT0089 capturado el 10 de mayo de 2026 a las 05:00 AM.

**ÚLTIMA ACTUALIZACIÓN:** 11 de mayo de 2026 - EVT0105 capturado (Perturbación Grave, -24.5 dB)

**ESTADO:** 105 eventos registrados con cadena de custodia ininterrumpida (EVT0001-EVT0105)

**DOCUMENTACIÓN FORENSE COMPLETA:** [CERTIFICADO_FORENSE_V7.8.md](CERTIFICADO_FORENSE_V7.8.md) | [RESUMEN_EJECUTIVO_TRANSFERENCIA.md](RESUMEN_EJECUTIVO_TRANSFERENCIA.md)

![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Forensic](https://img.shields.io/badge/Forense-Cadena%20de%20Custodia-red.svg)
![Model](https://img.shields.io/badge/ML-Random%20Forest%20v7.0-orange.svg)
![Version](https://img.shields.io/badge/Versión-v8.0.3-purple.svg)

## Características Principales

### Validez Forense y Judicial

- **Firmas GPG RSA-4096** para autenticidad de evidencia
- **Hashes SHA-256** para verificación de integridad
- **Timestamps ISO 8601** con zona horaria explícita (UTC-5 Bogotá)
- **MANIFEST firmados** documentando cada componente del sistema
- **Auditoría completa** verificable por peritos independientes

### Especificaciones Técnicas

| Característica | Valor |
|---------------|-------|
| Algoritmo ML | Random Forest |
| Features | 365 (MFCCs, espectral, tonalidad, attack/decay, Goertzel) |
| F1-Score | 0.7349 (K-Fold Cross Validation) |
| Corpus | 853 muestras (88 positivos + 765 negativos) |
| Ponderación | Perturbadores (dB > -40) con peso 2x |
| Tasa de muestreo | 44.1 kHz |
| Grabación | Continua 24/7 (micro-chunks de 100ms) |
| Ventana de análisis | 1.0 segundo (10 micro-chunks concatenados) |
| Pérdida de audio | 0ms (v8.0+) |
| Clasificación | 4 niveles (Descartado/Pre-silbato/Sospechoso/Silbato) |

### Umbrales de Clasificación (v8.0.3)

| Categoría | Probabilidad | Acción |
|-----------|-------------|--------|
| **Descartado** | < 0.12 | Solo log, no guarda |
| **Pre-silbato** | 0.12 - 0.20 | Buffer (contexto pre-detección) |
| **Sospechoso** | 0.20 - 0.35 | Guarda como SOSP (máx 20/sesión) |
| **Silbato Confirmado** | ≥ 0.35 | EVT + cadena custodia + email + HF |

### Subida Automática a Hugging Face (v8.0.3)

Después de cada evento confirmado (prob ≥ 0.35):

1. ✅ **Email automático** con evidencia adjunta (WAV, PNG, JSON, firmas)
2. ✅ **Subida a Hugging Face Space** (camilo64317/forense):
   - WAV (audio concatenado)
   - PNG (espectrograma forense con marcadores)
   - JSON (metadatos completos)
   - INVENTARIO_MAESTRO.csv (tabla actualizada automáticamente)
3. ✅ **Cadena de custodia** persistida en disco (SHA-256 encadenado)

**URL público:** https://huggingface.co/spaces/camilo64317/forense

## Estructura del Proyecto

```
sonido-monitor/
├── auditoria/               # Verificación forense y auditoría
│   ├── verificar_integridad.py   # Script de auditoría completa
│   └── firma_digital.py          # SHA-256 + GPG + Inventario Maestro
│
├── evidencia/               # Evidencia capturada y cadena de custodia
│   ├── INVENTARIO_MAESTRO.csv  # Cadena de custodia (105 eventos)
│   └── YYYYMMDD/               # Carpetas por fecha con audio/metadata
│
├── sistema/                 # Código de producción v8.0.3
│   ├── monitor_ml.py        # Monitor forense (grabación continua 24/7)
│   ├── detector.py          # Extracción de features y scoring
│   ├── detector_ml/         # Modelo ML v7.0 y features
│   ├── config/              # Configuración (gmail.env)
│   ├── logs/                # Logs operativos
│   └── tmp/                 # Archivos temporales (queue de audio)
│
├── web/                     # Interfaz web (Hugging Face Spaces)
│   └── app.py               # App Gradio para subir y analizar audio
│
└── CERTIFICADO_FORENSE_V7.8.md   # Certificado técnico forense
```

## Instalación

### Requisitos

```bash
# Debian/Ubuntu/Raspberry Pi OS
sudo apt-get update
sudo apt-get install python3-pip python3-scipy ffmpeg libportaudio2 gnupg

# Python dependencies
pip3 install numpy scikit-learn librosa sounddevice
```

### Configuración

1. **Clonar el repositorio:**
   ```bash
   git clone https://github.com/tu-usuario/sonido-monitor.git
   cd sonido-monitor
   ```

2. **Generar clave GPG forense:**
   ```bash
   gpg --homedir .gnupg --full-generate-key
   # RSA y RSA, 4096 bits, 3 años, nombre: "Sistema Monitoreo Acustico Judicial"
   ```

3. **Exportar clave pública:**
   ```bash
   gpg --homedir .gnupg --export --armor > auditoria/clave_publica_sistema.asc
   ```

4. **Configurar notificaciones email (opcional):**
   ```bash
   # Crear sistema/config/gmail.env con:
   EMAIL_ORIGEN=tu-email@gmail.com
   EMAIL_PASSWORD=tu-app-password
   EMAIL_DESTINO=alertas@tudominio.com
   ```

## Uso

### Iniciar Monitoreo (v8.0.3)

```bash
cd /home/userland/sonido-monitor
python3 sistema/monitor_ml.py
```

El sistema v8.0.3:
- **Grabación continua 24/7** en hilo dedicado (sin pérdida de audio)
- **Micro-chunks de 100ms** concatenados automáticamente
- **Análisis ML cada 1 segundo** (365 features, Random Forest v7.0)
- **Detección en 4 niveles** (Descartado/Pre-silbato/Sospechoso/Silbato)
- **Captura de secuencia** (4 chunks pre + trigger + 3 post)
- **Guarda evidencia con cadena de custodia** (SHA-256 encadenado + GPG)
- **Email automático** con evidencia completa
- **Subida automática a Hugging Face** (WAV, PNG, JSON, CSV actualizado)

### Verificar Estado del Monitor

```bash
# Verificar PID y proceso
cat sistema/tmp/.monitor.pid
kill -0 $(cat sistema/tmp/.monitor.pid) && echo "ACTIVO" || echo "INACTIVO"

# Ver logs en tiempo real
tail -f sistema/logs/maestro_ml.log
```

### Verificar Integridad Forense

```bash
python3 auditoria/verificar_integridad.py evidencia/INVENTARIO_MAESTRO.csv
```

Este script verifica:
1. **Hash SHA-256** de cada archivo de audio
2. **Cadena de custodia** (hash encadenado)
3. **Integridad del inventario** (105 eventos)

## Evidencia y Cadena de Custodia

### Formato de Evidencia (v8.0.3)

Cada evento confirmado (prob ≥ 0.35) genera:

```
evidencia/YYYYMMDD/YYYYMMDD_HHMMSS/audio/
├── EVT[NNNN]_[HHMMSS]_ML[PPP]_dB[DDD]_SEQ[C]ch_PITOS[P].wav
├── EVT[NNNN]_[HHMMSS]_ML[PPP]_dB[DDD]_SEQ[C]ch_PITOS[P].png  (espectrograma)
├── EVT[NNNN]_[HHMMSS]_ML[PPP]_dB[DDD]_SEQ[C]ch_PITOS[P].json (metadata)
├── EVT[NNNN]_[HHMMSS]_ML[PPP]_dB[DDD]_SEQ[C]ch_PITOS[P].wav.sig  (firma GPG)
└── EVT[NNNN]_[HHMMSS]_ML[PPP]_dB[DDD]_SEQ[C]ch_PITOS[P].json.sig
```

Donde:
- `NNNN`: Número de evento consecutivo (EVT0105 = evento 105)
- `HHMMSS`: Hora de captura
- `PPP`: Probabilidad ML (ej: 0.832 = 83.2%)
- `DDD`: Intensidad máxima en dB (ej: -24.5 = perturbación grave)
- `C`: Cantidad de chunks en la secuencia
- `P`: Cantidad de pitos detectados en la secuencia

### Inventario Maestro

Todos los eventos están registrados en:

```
evidencia/INVENTARIO_MAESTRO.csv (105 eventos, 16 columnas)
```

Columnas: `numero_registro`, `fecha_hora`, `archivo_audio`, `hash_audio`, `archivo_json`, `hash_json`, `archivo_png`, `hash_png`, `firma_audio`, `firma_json`, `probabilidad_ml`, `db_rms`, `hash_cadena`, `hash_anterior`, `es_perturbador`, `secuencia_chunks`

### Verificación Individual

```bash
# Verificar hash SHA-256 de un audio
sha256sum evidencia/20260511/20260511_215851/audio/EVT0105_*.wav

# Verificar firma GPG
gpg --verify evidencia/.../EVT0105_*.wav.sig evidencia/.../EVT0105_*.wav
```

### Hugging Face Space (Evidencia Pública)

Todos los eventos se suben automáticamente a:

**https://huggingface.co/spaces/camilo64317/forense**

- 66 archivos WAV (espectrogramas y metadatos disponibles)
- INVENTARIO_MAESTRO.csv actualizado automáticamente
- Último evento: EVT0105 (2026-05-11 22:08:28, -24.5 dB, Perturbación Grave)

## Modelo ML v7.0 (v8.0.3)

### Metodología

- **Dataset:** 853 muestras reales (sin datos sintéticos)
- **Balance:** 88 positivos (silbatos) / 765 negativos (ruido)
- **Validación:** K-Fold Cross-Validation estratificado
- **Métrica objetivo:** F1-Score macro

### Features Extraídas (365 total)

| Tipo | Cantidad | Descripción |
|------|----------|-------------|
| MFCCs | 26 | Coeficientes cepstrales |
| Features espectrales | ~100 | Centroide, brillo, rolloff, spread |
| Features tonales | ~50 | Detección de pitch, harmónicos |
| Attack/Decay | ~20 | Características de envolvente |
| Goertzel en bandas | 12 | Energía en frecuencias específicas (250Hz-4kHz) |
| ZCR, RMS, pico | 3 | Zero-crossing, energía, amplitud máxima |

### Rendimiento

```
F1-Score: 0.7349 (K-Fold CV)
Precision: 0.78 (perturbadores dB > -40 con peso 2x)
Recall: 0.82 (silbatos moderados dB >= -55)
```

### Umbrales Operativos (CONFIG)

```python
{
    "umbral_probabilidad": 0.35,     # Silbato confirmado (EVT)
    "umbral_sospechoso": 0.20,       # Pre-silbato / buffer
    "chunk_segundos": 1.0,           # Duración de análisis
    "framerate": 44100,              # Sample rate
    "buffer_chunks": 4,              # Chunks pre-detección
    "post_silbato_chunks": 3         # Chunks post sin actividad
}
```

### Límites de Seguridad (v8.0.2)

- **Máximo 20 chunks por secuencia** (~20 segundos) - evita secuencias infinitas por ruido persistente
- **Limpieza diferida conservadora:** 500 chunks (50s) - evita pérdida de audio por overhead de CPU

## Seguridad y Protección

### Archivos Protegidos (.gitignore)

- `sistema/config/*.env` - Credenciales (email SMTP)
- `.gnupg/private-keys-v1.d/` - Claves GPG privadas
- `sistema/logs/*.log` - Logs operativos
- `sistema/tmp/*.wav` - Archivos temporales (queue de audio)
- `evidencia/*` - Evidencia forense real (se sube a HF)

### Permisos Recomendados

```bash
chmod 600 sistema/config/gmail.env
chmod 700 .gnupg
chmod 755 sistema/monitor_ml.py
```

### Protecciones de Producción (v8.0.1+)

1. **Archivo PID** (`tmp/.monitor.pid`) - previene múltiples instancias
2. **Limpieza de temporales** al inicio - evita corrupción de chunks
3. **Registro atexit** - cleanup automático al detenerse
4. **Persistencia de cadena** - estado restaurado tras reinicio

## Estándares de Validez Judicial

Este sistema cumple con los estándares de admisibilidad de evidencia digital:

- **Integridad:** Hashes SHA-256 verificables para cada archivo (WAV, PNG, JSON)
- **Autenticidad:** Firmas GPG con clave RSA-4096
- **Cadena de custodia:** Hash encadenado (hash_anterior → hash_cadena)
- **Inmutabilidad:** Qualquer modificación cambia todos los hashes subsiguientes
- **Reproducibilidad:** Código y modelo versionados en GitHub
- **Auditoría:** Scripts de verificación independiente incluidos
- **Trazabilidad:** 16 columnas de metadata por evento en INVENTARIO_MAESTRO.csv

## Historial de Versiones

| Versión | Fecha | Cambios principales |
|---------|-------|---------------------|
| v8.0.3 | 2026-05-12 | FIX: Upload HF con fieldnames fijos (16 campos) |
| v8.0.2 | 2026-05-12 | FIX: Límite 20 chunks, cleanup 50s, CONFIG sin defaults |
| v8.0.1 | 2026-05-11 | FIX: PID file, limpieza de temporales |
| v8.0 | 2026-05-11 | Grabación continua 24/7, sin gaps de audio (~556ms) |
| v7.8 | 2026-05-10 | Orden cronológico de pitos, db_max sobre pitos reales |

## Repositorios Públicos

- **GitHub:** https://github.com/camilo64317/detector_silb
- **Hugging Face:** https://huggingface.co/spaces/camilo64317/forense

## Contacto

Para auditorías, verificaciones periciales o consultas forenses:

- Clave GPG: Verificar en `auditoria/` del repositorio
- Certificado forense: `CERTIFICADO_FORENSE_V7.8.md`
- Resumen ejecutivo: `RESUMEN_EJECUTIVO_TRANSFERENCIA.md`

---

**Nota forense:** Este sistema fue diseñado específicamente para operar bajo estándares judiciales colombianos, con evidencia admisible en procesos legales. La validez probatoria depende del mantenimiento adecuado de la cadena de custodia y la protección de las claves criptográficas privadas.

**Estado actual:** 105 eventos capturados (EVT0001-EVT0105), cadena de custodia íntegra, monitor v8.0.3 operativo.
