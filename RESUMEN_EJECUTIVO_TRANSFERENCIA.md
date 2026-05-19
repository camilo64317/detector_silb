# RESUMEN EJECUTIVO - TRANSFERENCIA LEGADO
## Monitor Forense v8.0.13 - Reentrenamiento + Timestamp Real

**Fecha:** 2026-05-19  
**Sistema:** Monitor Forense Judicial con Cadena de Custodia SHA-256  
**Versión Actual:** v8.0.13 (Reentrenamiento v7.0_v2 + Fix timestamp real de grabación)  
**Estado:** Operativo - Modelo F1=0.8096 (113 pos + 767 neg)

---

## 1. ARQUITECTURA DEL SISTEMA

### Componentes Principales
```
/home/userland/sonido-monitor/
├── sistema/
│   ├── monitor_ml.py              # Núcleo del sistema (v8.0.11)
│   ├── watchdog.py                # Watchdog v1.1 (reinicio automático + cleanup zombie)
│   ├── detector.py                # Extracción de features y scoring
│   ├── detector_ml/
│   │   ├── modelo_v7_0_ponderado.pkl   # Modelo ML actual (F1=0.7349)
│   │   ├── features_exquisitos_v7.py   # Extracción de 365 features
│   │   └── entrenamiento_v7_metadata.json
│   ├── tmp/                       # Chunks temporales (continuous_*.wav)
│   └── logs/maestro_ml.log        # Log principal
├── evidencia/
│   ├── INVENTARIO_MAESTRO.csv     # Cadena de custodia (105 eventos)
│   └── YYYYMMDD/                  # Carpetas por fecha
├── web/app.py                     # Hugging Face Space interface
├── iniciar-watchdog.sh            # Script inicio watchdog
└── auditoria/firma_digital.py     # GPG + SHA-256
```

### Flujo de Datos (v8.0)
1. **Grabadora Continua** (hilo dedicado)
   - ffmpeg graba micro-chunks de 100ms
   - Escribe a `tmp/continuous_XXX.wav`
   - Coloca en `Queue(maxsize=200)`
   - Limpieza diferida (mantiene últimos 500 chunks = 50s) **FIX v8.0.2**

2. **Bucle Principal** (cada 1 segundo)
   - Lee 10 micro-chunks de la queue
   - Concatena con ffmpeg → `tmp/chk_HHMMSS.wav`
   - Extrae features (365 dims) → ML
   - Si prob >= 0.35: Alerta + Guarda evidencia
   - Si prob 0.20-0.35: Pre-silbato (buffer)

3. **Procesamiento de Secuencia**
   - Buffer: 4 chunks pre-detection
   - Post-detection: 3 chunks sin actividad
   - Ventana total: ~7s (único) a ~12s (ráfaga)

4. **Cadena de Custodia**
   - SHA-256 de cada archivo
   - Hash encadenado (hash anterior → nuevo)
   - Firma GPG (si disponible)
   - Inventario maestro CSV

---

## 2. CREDENCIALES Y CONFIGURACIÓN

### Hugging Face Spaces
- **Repo ID:** `camilo64317/forense`
- **Token:** `[VER sistema/config/hf.env]` ← NO exponer en documentación
- **URL:** https://huggingface.co/spaces/camilo64317/forense

### Email (Gmail SMTP)
- Config en: `sistema/config/gmail.env` ← NO exponer credenciales
- SMTP: smtp.gmail.com:587
- TLS habilitado

### Umbrales de Detección (CONFIG)
```python
{
    "umbral_probabilidad": 0.35,     # Silbato confirmado
    "umbral_sospechoso": 0.20,       # Pre-silbato / buffer
    "chunk_segundos": 1.0,
    "framerate": 44100,
    "buffer_chunks": 4,              # Chunks pre-detection
    "post_silbato_chunks": 3         # Chunks post sin actividad
}
```

### Horario de Monitoreo
- **Activo:** 19:00 - 06:00 (13 horas)
- **Timezone:** America/Bogota
- Función: `en_horario_activo()`

---

## 3. HISTORIA DE COMMITS (GitHub)

### Rama: `main` (antes `master`)

| Commit | Mensaje | Descripción |
|--------|---------|-------------|
| `[por hacer]` | v8.0.13: Reentrenamiento + Fix timestamp | F1 0.73→0.81, timestamp real de grabación |
| `0841d0b` | FIX v8.0.11: Reinicio 180s + Fix congelamiento proot | Process groups + pkill zombie |
| `6d76566` | FIX v8.0.10: Reinicio preventivo + Watchdog | ffmpeg reinicia cada 60s + watchdog externo |
| `a2ffb98` | v8.0.3 - FIX: Subida Hugging Face (campo vacío en CSV) | Fieldnames fijos + filtrado rows existentes |
| `df6c02c` | v8.0.2 - FIX quirúrgico: captura y reporte de silbatos | Límite 20 chunks, cleanup 50s, CONFIG sin defaults |
| `d6e4217` | v8.0.1 - Protecciones contra múltiples instancias | FIX: PID file + limpieza de temporales |
| `349abfa` | v8.0 - Corrección de token Hugging Face | Token actualizado a producción |
| `59d980e` | CERTIFICADO v7.8 - Fase III | Documentación v8.0 implementada |
| `53c6657` | UI Web v7.8 - Tema oscuro | Rediseño completo de interfaz |
| `b375ff6` | v8.0 - Implementación grabadora continua 24/7 | FIX: Eliminación de gaps de audio (~556ms) |

**Repositorio:** https://github.com/camilo64317/detector_silb.git

---

## 4. PROBLEMAS ENCONTRADOS Y RESUELTOS

### Problema 1: Congelamiento de ffmpeg (Android/UserLAnd)
**Causa:** Servidor pulse audio de Android se duerme, dejando ffmpeg zombie
**Síntoma:** PID vivo pero 0 archivos continuous_*.wav, log congelado
**Solución (v8.0.11):**
- Process groups (start_new_session=True) para kill de grupo completo
- `os.killpg(pgid, SIGKILL)` en lugar de `proc.terminate()/wait()`
- Fallback: `pkill --parent <pid>` para limpiar hijos zombie
- Reinicio preventivo cada **180s** (antes 60s) para reducir cortes de audio
- Watchdog v1.1: escanea `/proc` para matar ffmpeg zombie por PID

**Historial del problema:** v8.0.10 intentó reinicio preventivo cada 60s pero
`proc.terminate()` + `proc.wait()` se congela en proot. v8.0.11 usa process
groups + SIGKILL directo sin wait().

### Problema 2: Gaps de Audio (~556ms)
**Causa:** Entre grabaciones de 1 segundo había pausas donde se perdía audio
**Síntoma:** Pitos cortados, detección incompleta
**Solución (v8.0):**
- Grabadora continua en hilo separado
- Micro-chunks de 100ms sin pausa
- Concatenación para ML

### Problema 3: Múltiples Instancias
**Causa:** Usuario inició monitor sin verificar si ya corría
**Síntoma:** Múltiples ffmpeg, contadores desincronizados, errores de concatenación
**Solución (v8.0.1):**
- Archivo PID `/tmp/.monitor.pid`
- Verificación con `os.kill(pid, 0)`
- Limpieza de temporales al inicio
- Registro atexit para cleanup

### Problema 4: Errores de Concatenación FFmpeg
**Causa:** Grabadora eliminaba chunks a los 10s, bucle principal se atraseaba
**Síntoma:** `[ERROR] Concatenando chunks: ffmpeg returned non-zero exit status 1`
**Solución:**
- Margen de limpieza: 100 chunks → 200 chunks (10s → 20s)

### Problema 5: Desajuste HF Upload
**Causa:** Campo `secuencia_chunks` faltaba en upload a Hugging Face
**Síntoma:** CSV local tenía 16 campos, HF tenía 15
**Solución:** Agregado `secuencia_chunks` a `new_row` en `subir_a_huggingface()`

### Problema 6: Timestamp del evento no corresponde a hora real de grabación
**Causa:** `ts_short = datetime.now()` usaba la hora de **procesamiento** ML, no la de **grabación**. Con cuello de botella ML (minutos), el timestamp del EVT podía diferir del evento real.
**Síntoma:** Hora del silbato en email/CSV/json no coincidía con instante real del audio.
**Solución (v8.0.13):**
- `ts_short = chunk_ts_real[:6]` — timestamp del micro-chunk de la grabadora continua
- Se obtiene via `os.path.getmtime()` del archivo `continuous_*.wav` creado por ffmpeg
- Preserva la hora real de grabación para validez probatoria judicial

### Problema 7: Múltiples instancias de monitor compitiendo
**Causa:** Shells de Claude anteriores lanzaban monitores sin verificar PID existente
**Síntoma:** Varios ffmpeg escribiendo continuous_*.wav, colisiones en cola de audio
**Solución:** `pkill -9 -f monitor_ml.py` + `pkill -9 -f ffmpeg.*pulse` antes de iniciar nuevo

---

## 5. PROPUESTAS VS IMPLEMENTACIONES

| Propuesta | Estado | Notas |
|-----------|--------|-------|
| Reentrenar modelo con 25 perturbadores + 2 negativos | ✅ COMPLETADO | F1 0.7349→0.8096 (+10.2%) |
| Reentrenar con chunks de 100ms | ❌ Postergado | Demostrado que concatenación no afecta |
| Ajustar ganancia de micrófono | ⏸️ Pendiente usuario | Si silbatos lejanos no llegan |
| Revertir a v7.x (pre-continua) | ❌ Rechazado | v8.0 funciona, solo necesita ajustes |
| Agregar más perturbadores al corpus | ⏸️ Futuro | Seguir capturando muestras íntegras |
| Fix timestamp para validez judicial | ✅ COMPLETADO | Usa mtime de continuous_*.wav (v8.0.13) |

---

## 6. MODELO ML ACTUAL (v7.0_v2)

### Reentrenamiento (2026-05-19)
- **Muestras nuevas:** 25 perturbadores + 2 negativos verificadas por usuario
- **Positivos:** 113 usados (dB >= -55) de 187 archivos totales
  - Perturbadores (dB > -40): 49 → peso 2x
  - Moderados (dB -55 a -40): 64 → peso 1x
  - Excluidos (dB < -55): 74
- **Negativos:** 767
- **Features:** 365 dimensiones
- **F1 Score:** 0.8096 (K-Fold CV) — antes: 0.7349
- **F1 Std:** 0.0587 — antes: 0.0960 (más estable)
- **kfold_scores:** [0.789, 0.905, 0.821, 0.722, 0.811]
- **Backup:** `modelo_v7_0_ponderado_backup.pkl` (modelo anterior preservado)
- **Documentación:** `auditoria/ACTA_REENTRENAMIENTO_20260519.txt`

### Extracción de Features
- MFCCs (26 coeficientes)
- Características espectrales
- Características tonales
- Attack/Decay
- Goertzel en bandas de frecuencia

---

## 7. CADENA DE CUSTODIA

### Estado Actual
- **Eventos registrados:** 103
- **Último evento:** EVT0103 (2026-05-11 04:20:34)
- **Último hash:** `065a1bb11902810cb73af0e0cf69c2356fcbf45447aae738393f93eb2818fc34`
- **Integridad:** ✅ Hashes encadenados correctamente

### Estructura INVENTARIO_MAESTRO.csv
```csv
numero_registro,fecha_hora,archivo_audio,hash_audio,
archivo_json,hash_json,archivo_png,hash_png,
firma_audio,firma_json,probabilidad_ml,db_rms,
hash_cadena,hash_anterior,es_perturbador,secuencia_chunks
```

---

## 8. COMANDOS CLAVE

### Iniciar monitor con watchdog (recomendado)
```bash
cd /home/userland/sonido-monitor
./iniciar-watchdog.sh
```

### Verificar estado del monitor
```bash
# Verificar PID
cat /home/userland/sonido-monitor/sistema/tmp/.monitor.pid

# Verificar proceso corre
kill -0 <PID> && echo "Activo" || echo "Inactivo"

# Ver últimos logs
tail -50 /home/userland/sonido-monitor/sistema/logs/maestro_ml.log
```

### Iniciar monitor (limpió)
```bash
cd /home/userland/sonido-monitor
nohup python3 sistema/monitor_ml.py > logs/startup.log 2>&1 &
```

### Verificar inventario
```bash
tail -10 evidencia/INVENTARIO_MAESTRO.csv
```

---

## 9. PUNTOS CRÍTICOS PARA OTRO LLM

### ⚠️ NUNCA HACER
1. **NO** iniciar múltiples instancias del monitor (protección PID en v8.0.1)
2. **NO** borrar archivos en `evidencia/` (cadena de custodia)
3. **NO** modificar `INVENTARIO_MAESTRO.csv` manualmente
4. **NO** cambiar el formato de `continuous_*.wav` sin ajustar ML

### ✅ SIEMPRE HACER
1. **VERIFICAR** que solo hay una instancia antes de reiniciar
2. **MANTENER** backups de `.cadena_custodia.json`
3. **PROBAR** cambios en audio antes de deployment
4. **DOCUMENTAR** cualquier reentrenamiento del modelo

### 🔧 ZONAS DE RIESGO
1. **Grabadora continua:** Si se modifica, verificar sincronización queue
2. **Concatenación ffmpeg:** Si falla, no hay detección ese segundo
3. **ML Features:** Cambios en extracción requieren reentrenamiento
4. **HF Token:** Expira, necesita renovación

---

## 10. CONTEXTO DE DECISIONES

### Por qué v8.0 en lugar de v7.x
- v7.x tenía gaps de ~556ms entre chunks
- Esto causaba pitos cortados, evidencia forense incompleta
- v8.0 elimina gaps con grabadora continua 24/7

### Por qué NO reentrenar aún
- ~~Ya se reentrenó~~ → Hecho el 2026-05-19 con 27 muestras nuevas verificadas
- Resultado: F1 mejoró de 0.7349 a 0.8096 (+10.2%)
- Próximos reentrenamientos: acumular más muestras reales capturadas con v8.0

### Por qué 25 perturbadores vs 88 totales
- Los 63 moderados permiten detectar silbatos más débiles
- Los 25 perturbadores son silbatos fuertes (dB > -40)
- Peso 2x en perturbadores los hace más influyentes

---

## 11. CONTACTOS Y RECURSOS

### GitHub
- **Repo:** https://github.com/camilo64317/detector_silb
- **Issues:** Para bugs y mejoras

### Hugging Face
- **Space:** https://huggingface.co/spaces/camilo64317/forense
- **Dataset:** Evidencia pública sincronizada

### Documentación
- **Certificado Forense:** `CERTIFICADO_FORENSE_V7.8.md`
- **README:** Raíz del repositorio
- **Este documento:** `RESUMEN_EJECUTIVO_TRANSFERENCIA.md`
- **Acta reentrenamiento:** `auditoria/ACTA_REENTRENAMIENTO_20260519.txt`
- **Manifest del sistema:** `auditoria/MANIFEST_SISTEMA.txt`
- **Script agregar muestras:** `sistema/herramientas/agregar_muestras_corpus.py`

---

## 12. PRÓXIMOS PASOS SUGERIDOS

1. **Corto plazo:** Monitorear estabilidad de v8.0.13, capturar más silbatos con modelo mejorado
2. **Mediano plazo:** Acumular muestras reales para posible futuro reentrenamiento
3. **Largo plazo:** Investigar congelamiento nocturno (~22h) si persiste
4. **Contínuo:** Verificar integridad de cadena de custodia semanalmente
5. **Operativo:** Usuario ejecuta `pkill -f monitor_ml.py` al cerrar y reinicia cada día

---

**Documento actualizado:** 2026-05-19  
**Versión:** v1.1 - Reentrenamiento v7.0_v2 + Fix timestamp v8.0.13  
**Autor:** Claude Opus 4.7 (Anthropic)
