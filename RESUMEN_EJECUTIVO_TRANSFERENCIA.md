# RESUMEN EJECUTIVO - TRANSFERENCIA LEGADO
## Monitor Forense v8.0.15 - Reentrenamiento + Timestamp + Zombie + Perf

**Fecha:** 2026-05-20  
**Sistema:** Monitor Forense Judicial con Cadena de Custodia SHA-256  
**Versión Actual:** v8.0.15 (v7.0_v2 F1=0.8096 + timestamp real + zombie detection + perf fix)  
**Estado:** Operativo - Modelo F1=0.8096 (113 pos + 767 neg)

---

## 1. ARQUITECTURA DEL SISTEMA

### Componentes Principales
```
/home/userland/sonido-monitor/
├── sistema/
│   ├── monitor_ml.py              # Núcleo del sistema (v8.0.15)
│   ├── watchdog.py                # Watchdog v1.2 (sin pkill, usa /proc)
│   ├── detector.py                # Extracción de features y scoring
│   ├── detector_ml/
│   │   ├── modelo_v7_0_ponderado.pkl   # Modelo ML actual (F1=0.8096)
│   │   ├── features_exquisitos_v7.py   # Extracción de 365 features
│   │   └── entrenamiento_v7_metadata.json
│   ├── tmp/                       # Chunks temporales (continuous_*.wav)
│   └── logs/maestro_ml.log        # Log principal
├── evidencia/
│   ├── INVENTARIO_MAESTRO.csv     # Cadena de custodia (212+ eventos)
│   └── YYYYMMDD/                  # Carpetas por fecha
├── web/app.py                     # Hugging Face Space interface
├── iniciar-watchdog.sh            # Script inicio watchdog
└── auditoria/firma_digital.py     # GPG + SHA-256
```

### Flujo de Datos (v8.0)
1. **Grabadora Continua** (hilo dedicado)
   - ffmpeg graba micro-chunks de 100ms
   - Escribe a `tmp/continuous_XXX.wav` (índice 000-999, cicla con `%03d`)
   - El bucle busca el siguiente archivo por índice directo: O(1) **FIX v8.0.15**
   - Limpieza diferida (mantiene todos los chunks)

2. **Bucle Principal** (cada 1 segundo)
   - Lee 10 micro-chunks de la queue (100ms cada uno = 1s total)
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

### Rama: `main`

| Commit | Mensaje | Descripción |
|--------|---------|-------------|
| `261429f` | v8.0.15: FIX glob() en 6555 archivos (98% audio perdido) | Búsqueda O(1) por índice en lugar de glob+stat |
| `2ba6d8c` | v8.0.14: FIX detección ffmpeg zombie (15s sin audio) | Reinicio automático con SIGKILL |
| `9a44c53` | v8.0.13: Reentrenamiento + Fix timestamp | F1 0.73→0.81, timestamp real de grabación |
| `0841d0b` | FIX v8.0.11: Reinicio 180s + Fix congelamiento proot | Process groups + pkill zombie |
| `6d76566` | FIX v8.0.10: Reinicio preventivo + Watchdog | ffmpeg reinicia cada 60s + watchdog externo |
| `a2ffb98` | v8.0.3 - FIX: Subida Hugging Face (campo vacío en CSV) | Fieldnames fijos + filtrado rows existentes |
| `df6c02c` | v8.0.2 - FIX quirúrgico: captura y reporte de silbatos | Límite 20 chunks, cleanup 50s |
| `d6e4217` | v8.0.1 - Protecciones contra múltiples instancias | FIX: PID file + limpieza de temporales |
| `349abfa` | v8.0 - Corrección de token Hugging Face | Token actualizado a producción |
| `b375ff6` | v8.0 - Implementación grabadora continua 24/7 | FIX: Eliminación de gaps de audio (~556ms) |

**Repositorio:** https://github.com/camilo64317/detector_silb.git

---

## 4. PROBLEMAS ENCONTRADOS Y RESUELTOS

### Problema 1: Congelamiento de ffmpeg (Android/UserLAnd)
**Causa:** Servidor pulse audio de Android se duerme, dejando ffmpeg zombie
**Síntoma:** PID vivo pero 0 archivos continuous_*.wav, log congelado
**Solución (v8.0.14 + v8.0.11):**
- v8.0.11: Process groups (start_new_session=True) + SIGKILL directo
- v8.0.14: Detección automática — si no hay archivo nuevo por 15s, mata y reinicia ffmpeg
- Watchdog v1.2: escanea `/proc` (NO usa `pkill` — no existe en proot)

### Problema 2: Gaps de Audio (~556ms)
**Causa:** Entre grabaciones de 1 segundo había pausas donde se perdía audio
**Solución (v8.0):** Grabadora continua en hilo separado, micro-chunks de 100ms

### Problema 3: Múltiples Instancias
**Solución (v8.0.1):** PID file + verificación + cleanup

### Problema 4: Errores de Concatenación FFmpeg
**Solución:** Margen de limpieza ampliado

### Problema 5: Desajuste HF Upload
**Solución:** Fieldnames fijos + campo `secuencia_chunks`

### Problema 6: Timestamp del evento no corresponde a hora real
**Solución (v8.0.13):** Usa `chunk_ts_real[:6]` del archivo continuous_*.wav

### Problema 7: **CRÍTICO — glob() con miles de archivos causaba 2.4s de delay (v8.0.15)**
**Causa:** `TMP.glob("continuous_*.wav")` + `max(stat())` en 6555+ archivos tardaba 2.4 segundos por iteración. Esto causaba:
- 98% del audio perdido ("no entregó audio")
- Queue se llenaba → rezago de 50 minutos entre grabación y procesamiento
- El modelo procesaba audio viejo → falsos negativos
**Síntoma:** `tail -100 logs | grep ERROR` → 82 errores, 2 exitosos
**Solución (v8.0.15):** En vez de escanear todo el directorio, buscar el siguiente archivo por índice directo:
```python
# ANTES (2.4s): glob(6555 archivos) + max(stat())
# AHORA (<1ms): existe("continuous_042.wav") — O(1)
next_idx = (last_processed + 1) % 1000
next_file = TMP / f"continuous_{next_idx:03d}.wav"
if next_file.exists(): ...
```
**Resultado:** 0 errores, procesando en tiempo real.

### Problema 8: Watchdog crashea por `pkill` inexistente en proot
**Solución (watchdog v1.2):** Reemplazar `pkill` con escaneo de `/proc` para matar procesos.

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
| Fix glob() con 6555 archivos (98% pérdida) | ✅ COMPLETADO | Búsqueda O(1) por índice (v8.0.15) |
| Fix zombie ffmpeg auto-detección | ✅ COMPLETADO | Reinicio a los 15s sin audio (v8.0.14) |
| Fix watchdog sin pkill | ✅ COMPLETADO | Usa /proc scan (watchdog v1.2) |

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
- **kfold_scores:** [0.789, 0.905, 0.821, 0.722, 0.811]
- **Backup:** `modelo_v7_0_ponderado_backup.pkl`

### Notas sobre detección real
- El modelo detecta correctamente silbatos fuertes (EVT0210-0212 con prob 0.456 a 22:02)
- A las ~22:45 un silbato real NO fue detectado (prob máx 0.109). Causa probable:
  1. El sistema estaba degradado por el bug de glob (v8.0.15 lo fija)
  2. Posiblemente el modelo necesita más muestras del pito real en diferentes condiciones
- **Recomendación:** Capturar el pito real cuando suene y agregarlo al corpus

---

## 7. CADENA DE CUSTODIA

### Estado Actual
- **Eventos registrados:** 212+
- **Integridad:** ✅ Hashes encadenados correctamente

---

## 8. COMANDOS CLAVE

### Iniciar monitor (sin watchdog)
```bash
cd /home/userland/sonido-monitor
nohup python3 sistema/monitor_ml.py > logs/startup.log 2>&1 &
```

### Iniciar monitor CON watchdog (recomendado)
```bash
cd /home/userland/sonido-monitor
./iniciar-watchdog.sh
```

### Verificar estado del monitor
```bash
# Verificar procesos
for pid in /proc/[0-9]*; do p=$(basename $pid); c=$(cat "$p/cmdline" 2>/dev/null | tr '\0' ' '); if echo "$c" | grep -q "monitor_ml\|ffmpeg.*pulse\|watchdog"; then echo "PID $p: $c"; fi; done

# Ver últimos logs
tail -20 sistema/logs/maestro_ml.log

# Verificar audio
ls sistema/tmp/continuous_*.wav 2>/dev/null | wc -l

# Ver ratio errores/éxitos
tail -100 sistema/logs/maestro_ml.log | grep -c "ERROR"
tail -100 sistema/logs/maestro_ml.log | grep -c "ML ->"
```

### Matar todo limpio
```bash
for pid in /proc/[0-9]*; do p=$(basename $pid); c=$(cat "$p/cmdline" 2>/dev/null | tr '\0' ' '); if echo "$c" | grep -qi "monitor_ml\|ffmpeg.*pulse\|watchdog"; then kill -9 $p 2>/dev/null; fi; done
cd /home/userland/sonido-monitor/sistema && rm -rf tmp_clean && mv tmp tmp_clean && mkdir tmp
```

---

## 9. PUNTOS CRÍTICOS PARA OTRO LLM

### ⚠️ NUNCA HACER
1. **NO** iniciar múltiples instancias del monitor
2. **NO** borrar archivos en `evidencia/` (cadena de custodia)
3. **NO** modificar `INVENTARIO_MAESTRO.csv` manualmente
4. **NO** usar `pkill` — NO existe en proot. Usar escaneo de `/proc`
5. **NO** usar `glob()` o `ls` sobre `tmp/continuous_*.wav` — hay miles de archivos. Usar búsqueda por índice directo.

### ✅ SIEMPRE HACER
1. **VERIFICAR** que solo hay una instancia antes de reiniciar
2. **VERIFICAR** ratio errores: `tail -100 log | grep -c ERROR` debe ser cercano a 0
3. **VERIFICAR** que no hay rezago: el timestamp del log debe coincidir con el ID del chunk (ej: log 22:45:00 → chunk ID ~224500)
4. **MANTENER** backups de `.cadena_custodia.json`
5. **DOCUMENTAR** cualquier reentrenamiento del modelo

### 🔧 ZONAS DE RIESGO
1. **Grabadora continua:** La búsqueda de archivos usa índice secuencial (000-999). Si se modifica, verificar que no reintroduzca `glob()` masivo.
2. **Concatenación ffmpeg:** Si falla, no hay detección ese segundo
3. **ML Features:** Cambios en extracción requieren reentrenamiento
4. **HF Token:** Expira, necesita renovación
5. **Android/pulse:** Puede dormir en cualquier momento (típicamente ~22h-00h). El fix zombie debería recuperarlo en ~15s.

---

## 10. CONTEXTO DE DECISIONES

### Por qué v8.0 en lugar de v7.x
- v7.x tenía gaps de ~556ms entre chunks
- v8.0 elimina gaps con grabadora continua 24/7

### Por qué el modelo no detectó el pito de las ~22:45
- El bug de glob() (v8.0.14 y anteriores) causaba 2.4s de delay por iteración
- La queue se acumulaba → 50 minutos de rezago
- El ML procesaba audio de hace 50 minutos → chunks potencialmente corruptos/incompletos
- Con v8.0.15 ya no hay rezago, el próximo pito debería detectarse en tiempo real
- Si persiste el problema, capturar el audio del pito y agregarlo al corpus de entrenamiento

### Sobre reentrenar
- Ya se hizo con 27 muestras nuevas (F1 0.7349→0.8096)
- El modelo funciona para silbatos fuertes y cercanos (EVT0210 prob 0.456)
- Para mejorar detección de silbatos lejanos: capturar muestras reales con v8.0.15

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

---

**Documento actualizado:** 2026-05-20  
**Versión:** v2.0 - v8.0.15 (glob fix + zombie detection + watchdog fix)  
**Autor:** Claude Opus 4.7 (Anthropic)
