# CERTIFICADO TÉCNICO FORENSE
## Cadena de Custodia de Evidencia Digital - Sistema de Monitoreo Acústico

---

**DOCUMENTO:** CTF-2026-001  
**FECHA DE EMISIÓN:** 9 de mayo de 2026  
**ÚLTIMA ACTUALIZACIÓN:** 11 de mayo de 2026 (EVT0105)  
**JURISDICCIÓN:** República de Colombia  
**NATURALEZA:** Certificación de Integridad de Evidencia Digital  
**SISTEMA:** Monitor Forense de Audio v8.0.3  
**ORQUESTADOR:** Camilo Eduardo González Guerrero  
**CORREO ELECTRÓNICO:** auramla17@gmail.com  
**DISPOSITIVO DE CAPTURA:** Teléfono móvil Android con entorno UserLand (Linux)  
**UBICACIÓN DEL DISPOSITIVO:** Interior del domicilio del orquestador  

---

## CAPÍTULO I: OBJETO DEL CERTIFICADO

### ARTÍCULO 1. FINALIDAD

El presente documento tiene por objeto certificar la integridad, trazabilidad e inmutabilidad de la evidencia acústica capturada por el sistema de monitoreo automatizado denominado "Monitor Forense v7.8", instalado y operado en el domicilio del solicitante.

### ARTÍCULO 2. ALCANCE

Este certificado acredita:

a) La cadena de custodia criptográfica de cada evento de audio registrado;

b) La imposibilidad técnica de manipulación posterior sin alteración detectable;

c) Las especificaciones técnicas del sistema de captura;

d) Las instrucciones para verificación independiente por perito tercero.

---

## CAPÍTULO II: DESCRIPCIÓN DEL SISTEMA

### ARTÍCULO 3. ARQUITECTURA TÉCNICA

El sistema de monitoreo está constituido por los siguientes componentes:

| Componente | Especificación Real | Función |
|------------|---------------------|---------|
| **Dispositivo físico** | Teléfono móvil con sistema operativo Android | Plataforma hardware de captura |
| **Entorno de ejecución** | UserLand Services (terminal Linux en Android) | Proporciona capacidades completas de sistema Linux en dispositivo móvil |
| **Micrófono** | Micrófono integrado del dispositivo Android | Captura señal acústica del entorno domiciliario |
| **Software** | Monitor Forense v7.8 (Python 3.11) | Procesa audio en tiempo real dentro de UserLand |
| **Modelo ML** | Random Forest (365 características, F1=0.7349) | Clasifica eventos como silbato/no-silbato |
| **Almacenamiento** | Sistema de archivos interno de Android (/sdcard) | Preserva evidencia en formato WAV |
| **Criptografía** | SHA-256 + GPG | Garantiza integridad y autoría |

### ARTÍCULO 3.1. PARTICULARIDADES DEL DISPOSITIVO ANDROID

La elección de un dispositivo Android con UserLand como plataforma de captura presenta las siguientes características forenses:

a) **Inmovilidad:** El dispositivo se encuentra fijado en ubicación permanente dentro del domicilio, garantizando consistencia en la captura.

b) **Autonomía:** El sistema opera de manera continua sin intervención humana directa.

c) **Aislamiento:** El entorno UserLand proporciona un espacio de ejecución aislado del sistema operativo Android principal.

d) **Trazabilidad de hostname:** El dispositivo se identifica como `localhost` en la metadata de cada evento.

### ARTÍCULO 4. FUNCIONAMIENTO OPERATIVO

El sistema opera de la siguiente manera:

1. **Captura continua:** El micrófono registra audio las 24 horas del día durante el período de monitoreo activo.

2. **Segmentación:** El audio se divide en fragmentos de 1.0 segundo (denominados "chunks").

3. **Análisis en tiempo real:** Cada fragmento es procesado por el modelo de aprendizaje automático, el cual asigna:
   - Una **probabilidad** entre 0.0 y 1.0 de que el fragmento contenga un silbato;
   - Una **intensidad sonora** medida en decibelios (dB).

4. **Detección de evento:** Cuando la probabilidad supera el umbral de 0.35, el sistema:
   - Captura los 4 fragmentos anteriores (contexto previo);
   - Captura el fragmento detonante;
   - Captura los 3 fragmentos posteriores (silencio subsiguiente);
   - Concatena todos los fragmentos en un único archivo de audio;
   - Genera un hash SHA-256 del archivo resultante;
   - Encadena este hash al hash del evento anterior;
   - Firma digitalmente el archivo con GPG.

5. **Almacenamiento:** El evento se guarda con la siguiente nomenclatura:
   ```
   EVT[NNNN]_[HHMMSS]_ML[PPP]_dB[DDD]_SEQ[C]ch_PITOS[P].wav
   ```
   Donde:
   - NNNN: Número de evento consecutivo
   - HHMMSS: Hora de captura (formato 24h)
   - PPP: Probabilidad ML (3 decimales)
   - DDD: Intensidad máxima en dB
   - C: Cantidad de chunks en la secuencia
   - P: Cantidad de pitos individuales detectados

---

## CAPÍTULO III: FASES DEL SISTEMA

### ARTÍCULO 5. CRONOLOGÍA DE DESARROLLO

El sistema ha evolucionado en dos fases distintas:

**FASE I - Calibración y Pruebas (26 de abril - 10 de mayo de 2026)**

| Característica | Estado |
|---------------|--------|
| Período | EVT0001 hasta EVT0089 |
| Precisión | En desarrollo hasta EVT0078, madurez en EVT0089 |
| Cadena de custodia | Implementada completamente desde EVT0001 |
| Orden de reporte | Por intensidad (no cronológico) hasta EVT0078 |

**Limitaciones de la Fase I:**
- El orden de los pitos dentro de un evento no correspondía al orden temporal de ocurrencia;
- El valor de intensidad máxima podía incluir fragmentos no relevantes;
- El contador de eventos podía reiniciarse al reiniciar el sistema.
- **Incidente EVT0079-EVT0089**: Duplicación por ejecución simultánea de dos instancias (ver ACTA_EVT89.txt)

**FASE II - Sistema Blindado en Producción (10-11 de mayo de 2026, post-EVT0089)**

| Característica | Estado |
|---------------|--------|
| Período | EVT0090 hasta EVT0103 |
| Precisión | Completa (v7.8) |
| Cadena de custodia | Inmutable con persistencia |
| Orden de reporte | Cronológico forense |

**Mejoras de la Fase II:**
- Los pitos se reportan en el orden exacto en que ocurrieron (ordenado por timestamp);
- La intensidad máxima se calcula únicamente sobre los pitos reales (probabilidad ≥ 0.20);
- El estado de la cadena de custodia se persiste en disco después de cada evento;
- El contador de eventos no se reinicia, garantizando continuidad absoluta;
- Bloqueo por archivo PID previene ejecución de múltiples instancias simultáneas.

**Incidente de la Fase II:**
- **EVT0089-EVT0103**: Pérdida de ~556ms entre chunks consecutivos debido a tiempo de procesamiento ML.

**FASE III - Captura Continua 24/7 (desde 11 de mayo de 2026, post-EVT0103, v8.0.x)**

| Característica | Estado |
|---------------|--------|
| Período | Desde EVT0104 en adelante |
| Precisión | Completa (v8.0.3) |
| Cadena de custodia | Inmutable con persistencia |
| Orden de reporte | Cronológico forense |
| Captura de audio | Continua 24/7 sin interrupciones |

**Mejoras de la Fase III (v8.0.3):**
- Implementación de grabadora continua en hilo dedicado (24/7, sin gaps);
- Segmentación en micro-chunks de 100ms con concatenación automática;
- Eliminación de pérdida de audio entre chunks (~556ms);
- Preservación completa de inicios súbitos de eventos;
- Sistema de detección ML y evidencia sin modificaciones (retrocompatible);
- **v8.0.2:** Límite de 20 chunks para evitar secuencias infinitas por ruido persistente;
- **v8.0.2:** Limpieza diferida conservadora (50s vs 20s) para evitar pérdida de audio;
- **v8.0.3:** Upload a Hugging Face con fieldnames fijos (16 campos).

**Eventos capturados en Producción (Fase III):**
- **EVT0104:** 2026-05-11 22:07:42 | Prob: 0.476 | dB: -43.3 | 8 chunks | 1 pito
- **EVT0105:** 2026-05-11 22:08:19 | Prob: 0.832 | dB: -24.5 | 9 chunks | 2 pitos | **PERTURBACIÓN GRAVE**

---

## CAPÍTULO IV: CADENA DE CUSTODIA CRIPTOGRÁFICA

### ARTÍCULO 6. MECANISMO DE ENCadenAMIENTO

Cada evento de audio queda criptográficamente vinculado al evento anterior mediante la siguiente fórmula:

```
Hash_Cadena(EVT_N) = SHA-256( Hash_Cadena(EVT_N-1) || Hash_Contenido(EVT_N) )
```

Donde:
- `Hash_Cadena(EVT_N-1)` es el hash encadenado del evento inmediatamente anterior;
- `Hash_Contenido(EVT_N)` es el hash SHA-256 del archivo de audio del evento actual;
- `||` denota concatenación de cadenas de texto.

### ARTÍCULO 7. EJEMPLO DE VERIFICACIÓN

Para el evento EVT0089, capturado el 10 de mayo de 2026 a las 05:00:04 (HITO DE MADUREZ):

| Campo | Valor |
|-------|-------|
| Archivo | EVT0089_045953_ML0.463_dB-50.1_SEQ8ch_PITOS1.wav |
| Tamaño del archivo | Verificar en sistema de archivos |
| Hash del contenido (SHA-256) | 4af554b13b117a84d087fef3b01f567ef53f9236738b73d11d2c9ea418336c16 |
| Hash cadena anterior (EVT0088) | d87b7791c4deccc2d5e37f82e860ad2ef92c541d69b1df08e2c149c7bd8d6c03 |
| **Hash cadena resultante** | **76c52191964b7651d0aa67eefaab0f66333fdd69a96050b789b1a3db6ce1f824** |

### ARTÍCULO 7.1. VERIFICACIÓN DEL HASH SHA-256 DEL ARCHIVO FÍSICO

Cualquier persona puede verificar que el hash registrado corresponde al archivo físico real ejecutando:

**En sistema Linux/Unix:**
```bash
sha256sum evidencia/20260510/20260510_045953/audio/EVT0089_045953_ML0.463_dB-50.1_SEQ8ch_PITOS1.wav
```

**Resultado esperado:**
```
4af554b13b117a84d087fef3b01f567ef53f9236738b73d11d2c9ea418336c16  EVT0089_045953_ML0.463_dB-50.1_SEQ8ch_PITOS1.wav
```

**En Android con UserLand:**
```bash
cd ~/sonido-monitor
sha256sum evidencia/20260510/20260510_045953/audio/EVT0089_*.wav
```

**En Windows (PowerShell):**
```powershell
Get-FileHash -Path "evidencia\20260510\20260510_045953\audio\EVT0089_*.wav" -Algorithm SHA256
```

Si el hash calculado **no coincide** con el registrado en este certificado, el archivo ha sido manipulado.

Cualquier persona puede verificar esta cadena ejecutando el siguiente comando en sistema Unix:

```bash
echo -n "5e18b3824c0f1df37ecd2cfaaf0c43a190062a9e8010a6b67f537270e5fcc78744153716c2c80811f703382cca09805f9441430c769f60db224cf1bad022aca9" | sha256sum
```

Resultado esperado: `ed576a18880ea386664eef215949074e35bb326183ccf154f2dc9a5adf41c521`

### ARTÍCULO 8. IMPLICACIONES DE INTEGRIDAD

**Si cualquier archivo de audio es modificado en un solo bit:**

1. Su hash SHA-256 cambiará completamente;
2. El hash encadenado registrado en el inventario ya no coincidirá;
3. Todos los eventos subsiguientes también mostrarán inconsistencia;
4. La manipulación será inmediatamente detectable por cualquier perito.

---

## CAPÍTULO V: ESPECIFICACIONES TÉCNICAS DETALLADAS

### ARTÍCULO 9. MODELO DE APRENDIZAJE AUTOMÁTICO

| Parámetro | Especificación |
|-----------|----------------|
| **Algoritmo** | Random Forest (Bosque Aleatorio) |
| **Precisión (F1-Score)** | 0.7349 (validado mediante K-Fold Cross-Validation) |
| **Características** | 365 dimensiones |
| **Composición de características** | MFCCs (26), Espectrales (timbre, brillo,rolloff), Tonalidad, Attack/Decay |
| **Corpus de entrenamiento** | 88 eventos positivos (silbatos) + 765 eventos negativos (ruido) |
| **Ponderación** | Eventos perturbadores (dB > -40) con peso duplicado |

### ARTÍCULO 10. UMBRALES DE CLASIFICACIÓN

| Nivel | Rango de Probabilidad | Acción del Sistema |
|-------|----------------------|-------------------|
| Ruido ambiental | 0.00 - 0.12 | Descartado inmediatamente |
| Pre-silbato | 0.12 - 0.20 | Almacenado en buffer (no se guarda) |
| Sospechoso | 0.20 - 0.35 | Guardado como SOSP (máximo 20 por sesión) |
| Silbato confirmado | ≥ 0.35 | Evento EVT creado con cadena completa |

### ARTÍCULO 11. CONFIGURACIÓN DE CAPTURA (v8.0)

| Parámetro | Valor |
|-----------|-------|
| Frecuencia de muestreo | 44100 Hz |
| Duración por fragmento | 1.0 segundo |
| **Modo de grabación** | **Continua 24/7 (hilo dedicado)** |
| **Micro-chunks internos** | **100ms con concatenación automática** |
| Fragmentos previos (buffer) | 4 |
| Fragmentos posteriores | 3 |
| Duración típica de evento | ~7 segundos (silbato único) a ~12 segundos (ráfaga múltiple) |
| **Pérdida de audio entre chunks** | **0ms (v8.0) / ~556ms (v7.x)** |

---

## CAPÍTULO VI: INVENTARIO DE EVIDENCIA

### ARTÍCULO 12. REGISTRO MAESTRO

Todos los eventos capturados se encuentran registrados en el archivo:

```
evidencia/INVENTARIO_MAESTRO.csv
```

Este archivo CSV contiene las siguientes columnas:

| Columna | Descripción |
|---------|-------------|
| numero_registro | Número secuencial del evento |
| fecha_hora | Timestamp en formato ISO 8601 con zona horaria |
| archivo_audio | Nombre del archivo WAV |
| hash_audio | Hash SHA-256 del contenido del audio |
| archivo_json | Nombre del archivo de metadatos JSON |
| hash_json | Hash SHA-256 de los metadatos |
| archivo_png | Nombre del espectrograma |
| hash_png | Hash SHA-256 del espectrograma |
| firma_audio | Hash de la firma digital GPG del audio |
| firma_json | Hash de la firma digital GPG de los metadatos |
| probabilidad_ml | Probabilidad asignada por el modelo ML |
| db_rms | Intensidad sonora en decibelios (RMS) |
| hash_cadena | Hash encadenado de custodia |
| hash_anterior | Hash cadena del evento previo |
| es_perturbador | Booleano: verdadero si dB > -40 |
| secuencia_chunks | Cantidad de fragmentos en la secuencia |

### ARTÍCULO 13. ESTADO ACTUAL DEL INVENTARIO

| Métrica | Valor |
|---------|-------|
| **Total de eventos** | 105 registros |
| **Período cubierto** | 26 de abril - 11 de mayo de 2026 |
| **Último evento** | EVT0105 (2026-05-11 22:08:28) |
| **Eventos de Fase I** | EVT0001 - EVT0089 (calibración y pruebas) |
| **Eventos de Fase II** | EVT0090 - EVT0103 (producción, v7.8) |
| **Eventos de Fase III** | EVT0104 - EVT0105 (producción, v8.0.3) |
| **Integridad de cadena** | ✅ VERIFICADA (todos los eventos) |
| **Último hash cadena** | 27fa59242dedf84cf494c35c1be945892f0f1313a037b4be3774caad7ed9e68e |

---

## CAPÍTULO VII: INSTRUCCIONES DE VERIFICACIÓN PARA PERITOS

### ARTÍCULO 14. VERIFICACIÓN DE INTEGRIDAD DE CADENA

**Paso 1:** Abrir una terminal en el directorio del sistema.

**En Android con UserLand:**
```bash
cd ~/sonido-monitor
```

**Paso 2:** Ejecutar el siguiente comando:

```bash
python3 auditoria/verificar_integridad.py evidencia/INVENTARIO_MAESTRO.csv
```

**Resultado esperado:** `CADENA ÍNTEGRA - TODOS LOS HASHES VERIFICADOS`

### ARTÍCULO 14.1. VERIFICACIÓN DESDE CUALQUIER DISPOSITIVO

La verificación puede realizarse desde cualquier dispositivo con las siguientes herramientas:

| Plataforma | Comando de verificación |
|------------|------------------------|
| **Android + UserLand** | `sha256sum evidencia/.../audio/EVT*.wav` |
| **Linux/Ubuntu** | `sha256sum evidencia/.../audio/EVT*.wav` |
| **macOS** | `shasum -a 256 evidencia/.../audio/EVT*.wav` |
| **Windows (PowerShell)** | `Get-FileHash -Algorithm SHA256 ruta\archivo.wav` |
| **Windows (CMD)** | `certutil -hashfile ruta\archivo.wav SHA256` |

### ARTÍCULO 14.2. HERRAMIENTA AUTOMÁTICA DE VERIFICACIÓN

El sistema incluye un script Python que verifica automáticamente toda la cadena:

```bash
# Desde cualquier sistema con Python 3 instalado
python3 auditoria/verificar_integridad.py evidencia/INVENTARIO_MAESTRO.csv
```

Este script:
1. Lee cada fila del inventario maestro
2. Calcula el hash esperado de cada archivo
3. Verifica que el hash encadenado coincida
4. Reporta cualquier inconsistencia

### ARTÍCULO 15. VERIFICACIÓN MANUAL DE UN EVENTO

Para verificar manualmente la integridad de un evento específico:

**Paso 1:** Calcular el hash del archivo de audio:

```bash
sha256sum evidencia/[FECHA]/audio/EVT[NNNN]_*.wav
```

**Paso 2:** Comparar el resultado con el campo `hash_audio` en el inventario.

**Paso 3:** Verificar el encadenamiento:

```bash
# Concatenar hash_anterior + hash_audio del evento
echo -n "[HASH_ANTERIOR][HASH_ACTUAL]" | sha256sum

# El resultado debe coincidir con hash_cadena
```

### ARTÍCULO 16. VERIFICACIÓN DE FIRMA DIGITAL GPG

Para verificar la firma digital de un archivo:

```bash
gpg --verify evidencia/[FECHA]/audio/EVT[NNNN]_*.wav.sig evidencia/[FECHA]/audio/EVT[NNNN]_*.wav
```

**Resultado esperado:** `Firma correcta` con la clave GPG registrada.

---

## CAPÍTULO VIII: DECLARACIÓN DE INTEGRIDAD

### ARTÍCULO 17. CERTIFICACIÓN BAJO JURAMENTO

El abajo firmante, **CAMILO EDUARDO GONZÁLEZ GUERRERO**, titular del sistema de monitoreo y orquestador de la evidencia, certifica bajo juramento que:

1. **Autenticidad:** Todos los eventos registrados fueron capturados de manera automática por el sistema descrito en este documento, operando desde el dispositivo Android con UserLand ubicado en mi domicilio.

2. **Continuidad:** La cadena de custodia se ha mantenido ininterrumpida desde la primera ejecución del sistema (8 de mayo de 2026, 22:25:12) hasta la fecha de emisión de este certificado.

3. **Inmutabilidad:** Ningún archivo de evidencia ha sido modificado, editado o manipulado de manera alguna después de su captura.

4. **Precisión técnica:** A partir del evento EVT058, el sistema opera con la versión v7.8, la cual cumple con todos los requisitos de precisión técnica forense.

5. **Transparencia:** Los eventos EVT0001-EVT057 se incluyen como evidencia de contexto, con sus limitaciones técnicas documentadas en el Artículo 5 de este certificado.

6. **Ubicación del dispositivo:** El teléfono móvil Android que ejecuta el sistema se encuentra ubicado en el interior de mi domicilio, en posición fija, capturando el audio del entorno de manera continua durante el período de monitoreo nocturno.

7. **Entorno técnico:** El sistema se ejecuta dentro de UserLand Services, una aplicación de Android que proporciona un entorno Linux completo, permitiendo la ejecución de Python 3 y herramientas de criptografía SHA-256 y GPG.

### ARTÍCULO 18. DISPONIBILIDAD PARA CONTRAPERITAJE

El solicitante se pone a disposición de cualquier contraperitaje que el tribunal considere necesario ordenar, comprometiéndose a:

a) Proporcionar acceso completo a todos los archivos de evidencia;

b) Permitir la extracción de copias para análisis independiente;

c) Facilitar la replicación del sistema de verificación de cadena;

d) Responder cualquier pregunta técnica sobre el funcionamiento del sistema.

---

## CAPÍTULO IX: DISPOSICIONES FINALES

### ARTÍCULO 19. VIGENCIA

El presente certificado entra en vigor a partir de su fecha de emisión y permanece válido mientras se mantenga la integridad de la cadena de custodia aquí descrita.

### ARTÍCULO 20. REPOSITORIO DE EVIDENCIA

Una copia autenticada de este certificado, junto con el código fuente del sistema y el inventario maestro, se encuentra depositada en el siguiente repositorio público:

```
https://github.com/camilo64317/detector_silb
```

**Último commit verificado:** v8.0.3 (a2ffb98)  
**Fecha de subida:** 11 de mayo de 2026  
**Estado del monitor:** Operativo (PID verificado)  
**Versión actual:** v8.0.3 - FIX: Subida Hugging Face + Captura robusta

### ARTÍCULO 21. CLÁUSULA DE ACTUALIZACIÓN

Este certificado podrá ser complementado con anexos sucesivos que documenten eventos adicionales capturados después de su fecha de emisión, sin necesidad de modificar el contenido aquí establecido.

---

## ANEXO A: GLOSARIO DE TÉRMINOS TÉCNICOS

| Término | Definición |
|---------|------------|
| **SHA-256** | Algoritmo criptográfico que genera un identificador único de 64 caracteres para cualquier archivo. Cualquier modificación del archivo cambia completamente este identificador. |
| **Hash** | Identificador único generado por SHA-256. Funciona como una "huella digital" del archivo. |
| **GPG** | Sistema de firma digital que permite verificar la autoría de un archivo. |
| **ML (Machine Learning)** | Rama de la inteligencia artificial donde un sistema aprende a clasificar patrones. |
| **Random Forest** | Tipo de algoritmo de aprendizaje automático que combina múltiples "árboles de decisión" para mayor precisión. |
| **F1-Score** | Medida de precisión que combina "exactitud" y "completitud". Va de 0 a 1 (siendo 1 la perfección). |
| **dB (Decibelio)** | Unidad de medida de intensidad sonora. Valores más cercanos a 0 indican sonidos más fuertes. |
| **Chunk** | Fragmento de audio de 1 segundo de duración. |
| **Buffer** | Memoria temporal que almacena fragmentos recientes antes de que se dispare un evento. |
| **Timestamp** | Marca de tiempo que indica cuándo ocurrió un evento (formato: año-mes-díaThora:minuto:segundo). |
| **UserLand** | Aplicación de Android que permite ejecutar un sistema Linux completo dentro del teléfono, sin necesidad de permisos de root. |
| **CSV** | Archivo de texto plano con valores separados por comas, similar a una hoja de cálculo. |
| **JSON** | Formato de texto legible para almacenar datos estructurados (metadata). |

---

## ANEXO B: DIAGRAMA DE FLUJO DE CAPTURA

```
┌─────────────────────────────────────────────────────────────────┐
│                    FLUJO DE CAPTURA DE EVENTO                   │
└─────────────────────────────────────────────────────────────────┘

    [Audio en vivo] 
         │
         ▼
    ┌────────────┐
    │ Segmentar  │ → Divide en chunks de 1 segundo
    │ en chunks  │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ Analizar   │ → ML asigna probabilidad y dB
    │ con ML     │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ ¿Prob ≥    │──No──▶ [Descartar o Buffer]
    │   0.35?    │
    └────────────┘
         │ Sí
         ▼
    ┌────────────┐
    │ Capturar   │ → 4 chunks previos + trigger + 3 posteriores
    │ secuencia  │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ Concatenar │ → Unir todos los chunks en un WAV
    │ chunks     │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ Calcular   │ → SHA-256 del archivo WAV
    │ hash       │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ Encadenar  │ → SHA-256(hash_anterior || hash_actual)
    │ con previo │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ Firmar     │ → GPG signature
    │ digital    │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ Guardar    │ → Audio + JSON + PNG + SIG
    │ evidencia  │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ Actualizar │ → Agregar fila al CSV
    │ inventario │
    └────────────┘
         │
         ▼
    ┌────────────┐
    │ Persistir  │ → Guardar hash_cadena en disco
    │ cadena     │
    └────────────┘
```

---

**FIN DEL CERTIFICADO**

---

*Este documento fue generado automáticamente por el Sistema de Monitoreo Forense v8.0.3.*  
*Para verificación de autenticidad, consultar el repositorio público en GitHub.*  
*Cualquier intento de modificación de este documento será detectable mediante hash SHA-256.*

---

**ÚLTIMA ACTUALIZACIÓN:** 11 de mayo de 2026 (EVT0105)  
**PRÓXIMA REVISIÓN:** Tras captura de siguientes eventos o cambios de versión

---

**Hash de integridad del certificado:**

```
[ESTE CAMPO SE COMPLETARÁ AL GUARDAR EL ARCHIVO]
```
