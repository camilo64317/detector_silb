# Huella acústica del detector y transición al Samsung A12

## Qué calcula el sistema actual

El monitor A12 conserva PCM estéreo de 24 bits a 48 kHz. Para analizarlo crea una **copia temporal** de cada canal: remuestrea a 44,1 kHz y convierte a PCM mono de 16 bits. El WAV archivado no se filtra ni se remuestrea.

En cada ventana de un segundo, `features_exquisitos_v7.py` aplica preénfasis de 0,97, divide la señal en cuadros de 25 ms cada 10 ms y calcula una FFT de 512 puntos. Su vector ordena alfabéticamente **365 valores**:

| Grupo | Valores | Método |
| --- | ---: | --- |
| MFCC y su primera diferencia | 312 | 26 coeficientes × 6 estadísticas × 2 series |
| Centroide, rolloff, cruces por cero y RMS por cuadro | 24 | 4 series × 6 estadísticas |
| Medidas globales | 4 | RMS, cruces por cero, cuadros y entropía de energía |
| Planitud, prominencia y proporción espectral entre 1–5 kHz | 18 | 3 series × 6 estadísticas |
| Ataque y decaimiento | 4 | Tasa y duración de cada fase |
| Tonalidad derivada de MFCC | 3 | Dispersión y relación entre coeficientes |

El vector pasa por el `StandardScaler` guardado en el modelo y después por un `RandomForestClassifier` de 300 árboles. El monitor calcula una probabilidad por canal y usa la mayor para el registro. El 16 de diciembre se archivó audio continuo con umbral cero desde las 03:59 hasta las 04:37 UTC. Después se elevó el umbral de guardado a **0,25** para reducir los falsos candidatos observados. Esta decisión afecta qué audio futuro se conserva; no cambia el cálculo de la huella ni el WAV original de eventos ya guardados.

El archivo `modelo_v7_0_ponderado.pkl` tiene SHA-256 `d274871ffbded4978eedc56add541bcfd2f5ad6c0dab4baf63ec028603e733a4`, espera 365 valores y declara 113 positivos, 767 negativos y F1 medio de 0,8096 en validación histórica. Esta métrica no mide el rendimiento en el A12.

## Discrepancias históricas

El encabezado de `features_exquisitos_v7.py`, el script `entrenar_v7_0_ponderado.py` y una clave interna del modelo aún dicen “230 dimensiones”. El extractor ejecutado y el `StandardScaler` del modelo usan **365**. El README menciona Goertzel entre las características; Goertzel aparece en `sistema/detector.py`, pero no en el extractor que alimenta el modelo activo. La segunda diferencia de MFCC se calcula en el extractor, pero no entra en el vector final. Los textos históricos no deben usarse como especificación de entrenamiento sin contrastarlos con el código y el modelo.

## Comprobación reproducible

`auditoria/recalcular_huella_a12.py` recupera exactamente las muestras de 24 bits de un WAV archivado, repite la conversión de análisis y recalcula la probabilidad sin tocar el original. En el evento 6 del 16 de diciembre, las ventanas 0 y 4 reprodujeron las dos probabilidades guardadas con diferencia **0,0**.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /opt/research-platform/.venv-detector/bin/python \
  auditoria/recalcular_huella_a12.py \
  /opt/research-platform/evidence/a12-v006/operacion-48k24/events/2026-12-16/EVT_A12_000006_20261216T035349.json \
  --window 4
```

## Próximo entrenamiento

El cambio de micrófonos, ganancia, acústica y formato puede desplazar las características. El evento 6 está etiquetado con **presencia del sonido** por confirmación del usuario; aún no tiene subtipo. La revisión actual ofrece sólo `sí, perturbador`, `sí, lejano` y `no está`. Los «sí» lejanos siguen siendo ejemplos de presencia. Hacen falta más ejemplos independientes de ambas clases, incluidos sonidos parecidos que **no** sean el objetivo. `auditoria/exportar_etiquetas_a12.py` valida la cadena de etiquetas y el SHA-256 de cada WAV antes de exportar el CSV.

Para evaluar un modelo nuevo, separar sesiones o fechas completas entre entrenamiento y prueba. Evitar que ventanas vecinas de una misma grabación aparezcan en ambos conjuntos. Mantener el modelo actual y sus puntuaciones como línea de base hasta que el reemplazo mejore sobre audios A12 no usados para entrenar. Una etiqueta humana identifica lo percibido en la grabación; no demuestra por sí sola la fuente ni la intención de un sonido.
