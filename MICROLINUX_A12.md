# Detector en MicroLinux v006 (Samsung A12)

Esta adaptación usa el extractor y el modelo original de `detector_silb`. El repositorio de UserLAnd, su inventario y el corpus de entrenamiento permanecen intactos. El monitor A12 guarda sus archivos en `/opt/research-platform/evidence/a12-v006`.

La comparación con el ciclo de 100 ms del sistema anterior, las mediciones de rendimiento y el plan de reentrenamiento están en [REENTRENAMIENTO_A12.md](REENTRENAMIENTO_A12.md).

## Audio comprobado en este dispositivo

- ALSA `hw:0,1`, dos canales. Ruta de prueba: ADC1 por preamplificador 1 y ADC3 por preamplificador 2. La asignación física exacta de los dos orificios de micrófono aún debe comprobarse tapando cada uno por separado.
- Captura continua `S32_LE` a 48 000 muestras/s. Las muestras observadas están dentro de 24 bits con información en los bits bajos; el monitor comprueba ese rango y las empaqueta sin cambiar su valor en WAV PCM de 24 bits, estéreo.
- Ganancia fija: canal 1 a 18 dB para conservar margen ante sonidos fuertes; canal 2 a 30 dB para mejorar la sensibilidad a sonidos tenues. La ganancia es un ajuste del circuito anterior a la captura, no un filtro digital posterior. Queda registrada en los metadatos.
- El modelo analiza cada canal en un proceso separado tras convertir una copia a 44 100 muestras/s y 16 bits. Usa la probabilidad más alta para marcar un candidato. El WAV de evidencia conserva ambos canales originales a 48 kHz/24 bits.
- La interfaz ALSA anuncia 96 kHz, pero en las pruebas con 16, 24 y 32 bits entregó sólo ceros. `S24_LE` a 48 kHz tardó aproximadamente el doble del tiempo real. Por eso no se usa ninguno de esos dos modos. Un micrófono o interfaz USB externo que entregue 96 kHz/24 bits de verdad sería una vía distinta, pendiente de prueba.

La configuración es operativa, pero aún no es una calibración acústica con referencia de nivel. En las primeras 1.668 ventanas del 16 de diciembre hubo 13 con muestras próximas a saturación; dos afectaron a ambos canales. Conviene revisar estas señales con una fuente controlada antes de afirmar que todos los niveles quedan cubiertos sin recorte.

## Instalación de dependencias

Se verificó Ubuntu 24.04.5 ARM64 con Python 3.12.3. Paquetes del sistema: `python3-venv`, `alsa-utils`. `ffmpeg` quedó instalado para compatibilidad con el proyecto anterior, aunque el monitor A12 captura mediante `arecord`.

El entorno Python usado es `/opt/research-platform/.venv-detector`. Sus versiones están fijadas en `requirements-a12.txt`:

```sh
python3 -m venv /opt/research-platform/.venv-detector
/opt/research-platform/.venv-detector/bin/python -m pip install --only-binary=:all: -r requirements-a12.txt
```

El modelo fue serializado con scikit-learn 1.6.1; una prueba con 1.4.2 emitió advertencias de incompatibilidad.

## Control del servicio

El supervisor v006 de MicroLinux sigue administrando SSH, Wi-Fi y DHCP. Un hook del cliente DHCP del Ubuntu persistente inicia un supervisor separado para el detector cuando `wlan0` obtiene o renueva su dirección. El hook tarda poco y no sustituye el supervisor de red.

```sh
sudo sh sistema/control_a12.sh start
sudo sh sistema/control_a12.sh status
sudo sh sistema/control_a12.sh stop
```

El servicio activa los nodos ALSA y la ruta de micrófonos mediante `sistema/preparar_audio_a12.sh`, ejecuta el monitor como `microlinux` y reintenta si éste termina. El horario conservado del sistema anterior es 19:00–06:00 en `America/Bogota`. El servicio y los datos persisten en Ubuntu; los nodos de `/dev/snd` se recrean tras cada arranque. El 16 de diciembre se observó un arranque del kernel a las 03:13:34 UTC y el monitor reinició automáticamente a las 03:14:02 UTC. Esto valida ese arranque concreto; conviene seguir vigilando los siguientes.

El chroot comparte el reloj del dispositivo. Antes de iniciar captura, el supervisor consulta dos servidores NTP y sólo corrige el reloj si coinciden dentro de 0,5 s y el desfase es menor de 300 s. Si falla la consulta, registra el error y continúa. El 16 de diciembre se midió un atraso de 10,84 s y se corrigió manualmente a las 03:40:33 UTC; la verificación posterior midió -0,02 s. Las observaciones previas a esa corrección conservan las marcas originales y su incertidumbre temporal. El diario de observaciones se sincroniza a disco en cada línea desde la próxima ejecución del monitor.

Registros y evidencia:

```text
/opt/research-platform/logs/detector-a12-service.log
/opt/research-platform/evidence/a12-v006/operacion-48k24/observations-YYYYMMDD.jsonl
/opt/research-platform/evidence/a12-v006/operacion-48k24/events.jsonl
/opt/research-platform/evidence/a12-v006/operacion-48k24/events/YYYY-MM-DD/
```

Verificación de la cadena local:

```sh
/opt/research-platform/.venv-detector/bin/python auditoria/verificar_a12.py /opt/research-platform/evidence/a12-v006/operacion-48k24
python3 auditoria/revisar_observaciones_a12.py /opt/research-platform/evidence/a12-v006/operacion-48k24
python3 sistema/verificar_hora_a12.py
```

## Alcance de la evidencia

Cada WAV candidato se guarda sin normalización ni filtros, con SHA-256 del audio, metadatos y hash encadenado. La fecha UTC se toma al recibir el bloque de audio; la latencia exacta del dispositivo no está calibrada. Los resultados son **candidatos del modelo sujetos a revisión humana**. Las pruebas disponibles verifican integridad de archivos y continuidad de captura; no establecen por sí solas validez probatoria judicial ni la métrica F1 del entrenamiento.

El archivo `observations-20261212.jsonl` conserva una línea 19 dañada con 9.900 bytes nulos después del cierre abrupto de aquella sesión. No se ha editado ni reparado ese original; el auditor identifica la línea y continúa con el resto. Hasta las 03:59 UTC del 16 de diciembre sólo se archivaban WAV de candidatos; una puntuación baja no demostraba ausencia de un sonido ni permite reconstruir audio anterior.

A petición del usuario se cambió después el umbral de guardado a **0**. Desde el evento 7, el monitor guarda todo el audio nocturno en tramos consecutivos de hasta 20 segundos. Las puntuaciones quedan sólo como referencia para revisión humana. El PCM24 estéreo a 48 kHz ocupa aproximadamente 1,04 GB/h. Para proteger el sistema, el monitor se detiene antes de bajar de 4 GiB libres y no borra grabaciones. Vigilar `df -h /opt/research-platform` y planear archivo externo o una política de retención explícita.

El 16 de diciembre a las **04:37:59 UTC** (23:37:59 en Bogotá), tras la revisión del usuario de los audios de 23:00–23:34, el umbral de guardado subió a **0,25**. En esos 35 minutos, 104 WAV completos fueron etiquetados «No está». Una simulación del registro de probabilidades indicó que 0,25 habría conservado 13 tramos y aproximadamente el 9 % del audio, frente al archivo continuo. Los cuatro «Sí» históricos superaron 0,392, pero aún no hay suficientes ejemplos lejanos para estimar su recuperación con el nuevo umbral. Desde este cambio, los WAV nuevos registran `selection_threshold` en sus metadatos. Los sonidos por debajo de 0,25 sólo dejan puntuaciones y niveles en `observations-YYYYMMDD.jsonl`; su audio no podrá reconstruirse si no activaron un evento.

## Revisión humana local

`sistema/revision_a12.py` sirve una página en **127.0.0.1:8765**, sólo en el teléfono. El mismo hook DHCP la reinicia tras un arranque; `control_a12.sh status` muestra ambos servicios. Desde Windows u otro equipo con el alias SSH, abrir un túnel y luego el navegador:

```sh
ssh -N -L 8765:127.0.0.1:8765 microlinux-a12
# En el navegador local: http://127.0.0.1:8765
```

La página reproduce cada WAV y muestra sólo tres botones: `sí, perturbador`, `sí, lejano` y `no está`. Los dos «sí» indican presencia del sonido; `perturbador` describe la percepción del usuario, sin afirmar origen ni intención. El estado aparece en texto y color al guardar, y puede corregirse pulsando otro botón. Los «sí» antiguos sin tipo siguen en el historial y aparecen como «Sí · falta elegir tipo» hasta que el usuario los precise. El historial se guarda en `review-labels.jsonl`, con SHA-256 del audio y una cadena de hashes propia; no modifica los WAV ni los metadatos. La página no está expuesta en la red local.

Para exportar las últimas etiquetas de cada evento, verificando su cadena y los SHA-256 de los WAV:

```sh
python3 auditoria/exportar_etiquetas_a12.py /opt/research-platform/evidence/a12-v006/operacion-48k24 --output /opt/research-platform/data/etiquetas-a12.csv
```

El reentrenamiento queda pendiente de reunir ejemplos revisados de ambas clases. Para detectar **presencia**, todos los «sí», incluidos los lejanos, son positivos; el subtipo se analiza por separado. Separar entrenamiento y evaluación por sesiones o fechas, para no medir el modelo sobre ventanas del mismo episodio que usó para aprender. Conservar también la puntuación del modelo actual para comparar antes de sustituirlo.

Este monitor no envía correo, no sube archivos a Hugging Face y no modifica `evidencia/INVENTARIO_MAESTRO.csv`. El inventario heredado tiene un esquema distinto del código anterior y se conserva como histórico. La publicación se habilitará sólo después de validar el audio y la clasificación con una sesión real; necesitará su propia comprobación de credenciales y destinos.

## Recuperación

Si el monitor deja de recibir audio, inspeccionar primero el registro, `control_a12.sh status`, los nodos `/dev/snd`, los controles ALSA y el espacio libre. `control_a12.sh stop` desactiva el hook y solicita una parada limpia; `start` lo habilita y lanza un supervisor. El SSH de MicroLinux es independiente del monitor. No usar los antiguos `iniciar-diario.sh` ni `iniciar-watchdog.sh`: conservan rutas de UserLAnd y limpian archivos por nombre.
