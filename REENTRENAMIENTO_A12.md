# Captura, rendimiento y reentrenamiento en el Samsung A12

## Antes y ahora

| Paso | UserLAnd (`monitor_ml.py`) | MicroLinux A12 (`monitor_a12.py`) |
| --- | --- | --- |
| Entrada | PulseAudio por `ffmpeg` | ALSA `hw:0,1` por `arecord` |
| Formato de captura | 44,1 kHz, mono PCM16 | 48 kHz, estéreo PCM24 archivado sin filtro |
| Bloque de captura | Archivo WAV cada ~100 ms | Bloque de 100 ms en memoria |
| Ventana del modelo | `ffmpeg` une 10 WAV de 100 ms en un WAV de 1 s | Python une 10 bloques; cada canal genera una copia mono 44,1 kHz/16 bits |
| Análisis | Un canal y una ruta serial; también calculaba firmas históricas no usadas por el Random Forest | Dos canales, un proceso por canal; se conserva la probabilidad más alta |
| Archivos intermedios | Múltiples WAV por segundo en disco y procesos `ffmpeg` de unión | Dos WAV temporales de análisis por segundo en `/dev/shm`; los eventos quedan en almacenamiento persistente |

El A12 **sigue usando bloques de 100 ms y ventanas de análisis de un segundo**. Al capturar dos canales y más bits procesa más datos que el sistema antiguo, pero evita crear diez archivos de captura y lanzar `ffmpeg` para cada ventana. No existe una medición comparable del rendimiento del teléfono anterior; por eso no se atribuye un porcentaje de mejora entre dispositivos.

## Medición del piloto

El 16 de diciembre, antes de mover los archivos intermedios a `/dev/shm`, las últimas 600 ventanas tuvieron una media de análisis de **0,748 s**, percentil 95 de **0,824 s**, cola máxima de **10 bloques de 100 ms** y **0 bloques descartados**. En todo el diario del día hasta esa medición hubo 5.570 ventanas, media de 0,776 s y 0 bloques descartados. La grabación fue continua durante los tramos observados, salvo paradas y reinicios documentados.

El monitor tiene afinidad para los ocho núcleos. Dos procesos de análisis usaban aproximadamente 74 % de un núcleo cada uno; el proceso principal, cerca de 7 %. El dispositivo tenía **1,3 GiB de memoria disponible**, **sin swap**, y el sensor `mtktscpu` marcaba aproximadamente **68 °C**. VS Code consumía una parte importante de la RAM. Esta máquina tiene margen de CPU para el análisis actual, pero no capacidad ilimitada para ejecutar entrenamiento pesado simultáneamente con la captura nocturna. La frecuencia y temperatura varían con la carga; vigilar ambas durante pruebas largas.

Desde la adaptación de esta fecha, los WAV de análisis se escriben en `/dev/shm` (tmpfs); son copias temporales. Los WAV de evidencia permanecen en `/opt/research-platform/evidence/a12-v006/operacion-48k24`. Esta mejora elimina escrituras periódicas de los archivos de análisis en F2FS sin cambiar la conversión ni el modelo. Hay que seguir midiendo continuidad y temperatura tras el cambio.

## Por qué aún no reemplazar el modelo

El archivo de modelo actual declara **113 positivos y 767 negativos** en su entrenamiento histórico. En el repositorio hay 162 WAV positivos y 765 negativos de la etapa anterior; el corpus presente no coincide exactamente con el resumen del modelo. En la revisión A12 actual hay **cuatro audios «Sí»**, todos de una misma sesión, y **105 «No»**, muchos consecutivos de un intervalo de 35 minutos. Son datos valiosos, pero no equivalen a cuatro positivos y 105 negativos independientes para validación.

Los WAV A12 «Sí» contienen varios segundos de contexto antes y después del sonido. Para entrenar por ventanas de un segundo hay que señalar **en qué segundos está presente** el sonido; no se debe asignar automáticamente «positivo» a todos los segundos del WAV. Los dos tipos (`perturbador`, `lejano`) son percepciones distintas dentro de la presencia. Se necesitan positivos lejanos y negativos de otros días y entornos.

El script antiguo `entrenar_v7_0_ponderado.py` excluye positivos por debajo de -55 dBFS, aunque en el objetivo actual también importan sonidos tenues. Además ajusta `StandardScaler` sobre todo el corpus antes de los pliegues de validación y usa `StratifiedKFold` por archivo; esto no controla la similitud entre ventanas de un mismo episodio. Un entrenamiento A12 debe construir copias de análisis con la misma conversión del monitor, agrupar las ventanas por episodio y fecha, ajustar cualquier transformación dentro de cada pliegue y reservar sesiones completas para la prueba final.

## Secuencia de trabajo

1. Mantener captura y etiquetado en el piloto; añadir marcas temporales de inicio y fin del sonido dentro de los WAV positivos.
2. Congelar un manifiesto de entrenamiento con SHA-256 del audio, etiqueta, tipo, intervalo y grupo de episodio. Conservar los WAV originales inmutables.
3. Medir el modelo actual sobre sesiones A12 etiquetadas, incluyendo sensibilidad para sonidos lejanos y falsas alarmas por hora.
4. Entrenar una variante experimental fuera del horario de captura. Evaluarla por sesiones independientes y comparar contra la línea de base; no sustituir el modelo en vivo sólo por una mejora en el conjunto de entrenamiento.
5. Desplegar un modelo candidato en paralelo o en modo de observación antes de cambiar el umbral o la publicación externa.
