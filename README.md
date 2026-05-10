# Sistema Forense de Monitoreo Acústico Judicial v7.8

Sistema de vigilancia acústica forense para la detección automatizada de silbatos de alerta nocturna, con cadena de custodia completa y validez probatoria para procesos judiciales en Colombia.

**HITO DE MADUREZ:** EVT0089 capturado el 10 de mayo de 2026 a las 05:00 AM. El sistema alcanza madurez operativa después de 89 eventos registrados con cadena de custodia ininterrumpida.

**DOCUMENTACIÓN FORENSE COMPLETA:** [CERTIFICADO_FORENSE_V7.8.md](CERTIFICADO_FORENSE_V7.8.md)

![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Forensic](https://img.shields.io/badge/Forense-Cadena%20de%20Custodia-red.svg)
![Model](https://img.shields.io/badge/ML-Random%20Forest%20v6.4-orange.svg)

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
| Features | 184 (MFCCs, espectral, temporal) |
| F1-Score | 0.8006 (K-Fold Cross Validation) |
| Corpus | 483 muestras (95 positivos + 388 negativos) |
| Tasa de muestreo | 16 kHz |
| Ventana de análisis | 1 segundo |
| Clasificación | 3 niveles (Descartado/Sospechoso/Silbato) |

### Clasificación de Eventos

| Categoría | Score | Acción |
|-----------|-------|--------|
| **Descartado** | < 0.35 | Registro en logs, no guarda audio |
| **Sospechoso** | 0.35 - 0.65 | Guarda audio, revisión manual |
| **Silbato Confirmado** | ≥ 0.65 | Guarda audio + alerta email, alta prioridad |

## Estructura del Proyecto

```
sonido-monitor/
├── auditoria/               # Verificación forense y auditoría
│   ├── verificar_integridad.py   # Script de auditoría completa
│   ├── MANIFEST.txt              # Hashes SHA-256 del corpus
│   ├── MANIFEST_SISTEMA.txt      # Hashes de archivos críticos
│   └── clave_publica_sistema.asc # Clave GPG pública
│
├── entrenamiento/           # Corpus fundacional de entrenamiento
│   └── fundacional/
│       ├── positivos/       # 95 muestras de silbatos
│       └── negativos/       # 388 muestras de ruido ambiente
│
├── sistema/                 # Código de producción
│   ├── monitor_ml.py        # Sistema principal de monitoreo
│   ├── detector.py          # Detector base
│   ├── config/              # Configuración (credenciales protegidas)
│   ├── detector_ml/         # Modelo ML y extracción de features
│   ├── logs/                # Logs operativos
│   └── tmp/                 # Archivos temporales
│
└── evidencia/               # Evidencia capturada (no en git)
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

### Iniciar Monitoreo

```bash
cd sistema
python3 monitor_ml.py
```

El sistema:
- Escucha continuamente el micrófono por defecto
- Analiza cada segundo de audio en tiempo real
- Clasifica eventos en 3 categorías
- Guarda evidencia con firma digital
- Genera logs con timestamps ISO 8601

### Verificar Integridad Forense

```bash
python3 auditoria/verificar_integridad.py
```

Este script verifica:
1. Integridad del corpus fundacional
2. Validez de firmas GPG
3. Cadena de custodia de evidencia
4. Autenticidad del modelo ML
5. Estado de la clave GPG

## Evidencia y Cadena de Custodia

### Formato de Evidencia

Cada evento capturado genera:

```
evidencia/YYYYMMDD/
├── evento_XXX.wav          # Audio del evento
├── evento_XXX.wav.sig      # Firma GPG detached
└── session.log             # Log de sesión
```

### Verificación Individual

```bash
# Verificar firma de un evento
gpg --homedir .gnupg --verify evidencia/20260425/evento_001.wav.sig \
    evidencia/20260425/evento_001.wav

# Calcular hash SHA-256
sha256sum evidencia/20260425/evento_001.wav
```

## Modelo ML v6.4

### Metodología

- **Dataset:** 483 muestras reales (sin datos sintéticos)
- **Balance:** 95 positivos / 388 negativos
- **Validación:** 5-Fold Cross-Validation estratificado
- **Métrica objetivo:** F1-Score macro

### Features Extraídas (184 total)

| Tipo | Cantidad | Descripción |
|------|----------|-------------|
| MFCC | 13 | Coeficientes ceptrales |
| Delta MFCC | 13 | Primeras derivadas |
| Delta2 MFCC | 13 | Segundas derivadas |
| Centroide espectral | 1 | Brillo del sonido |
| Rolloff | 1 | Frecuencia de corte |
| ZCR | 1 | Zero-crossing rate |
| RMS | 1 | Energía promedio |

### Rendimiento

```
F1-Score (macro): 0.8006 ± 0.03
Precision (positivos): 0.78
Recall (positivos): 0.82
```

## Seguridad y Protección

### Archivos Protegidos (.gitignore)

- `sistema/config/*.env` - Credenciales
- `.gnupg/private-keys-v1.d/` - Claves GPG privadas
- `sistema/logs/*.log` - Logs operativos
- `sistema/tmp/*.wav` - Archivos temporales
- `evidencia/*` - Evidencia forense real

### Permisos Recomendados

```bash
chmod 600 sistema/config/gmail.env
chmod 700 .gnupg
chmod 755 sistema/monitor_ml.py
```

## Estándares de Validez Judicial

Este sistema cumple con los estándares de admisibilidad de evidencia digital:

- **Integridad:** Hashes SHA-256 verificables
- **Autenticidad:** Firmas GPG con clave de 4096 bits
- **Cadena de custodia:** Timestamps y registros inmutables
- **Reproducibilidad:** Código y modelo versionados
- **Auditoría:** Scripts de verificación independiente

## Licencia

MIT License - Sistema de código abierto para uso forense y judicial.

## Contacto

Para auditorías, verificaciones periciales o consultas forenses:

- Clave GPG: `E9CB032192A10712`
- Fingerprint: `3E6E9EA50530CA3A4B86BE9AE9CB032192A10712`

---

**Nota forense:** Este sistema fue diseñado específicamente para operar bajo estándares judiciales colombianos, con evidencia admisible en procesos legales. La validez probatoria depende del mantenimiento adecuado de la cadena de custodia y la protección de las claves criptográficas privadas.