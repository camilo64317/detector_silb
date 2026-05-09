---
title: Monitor Forense v7.8
emoji: 🔍
colorFrom: blue
colorTo: gray
sdk: gradio
sdk_version: 4.44.0
python_version: 3.10
---

# Monitor Forense v7.8 - Evidencia Pública de Perturbación Acústica

## Sistema de Monitoreo Acústico con Cadena de Custodia Inmutable

Este portal muestra la evidencia técnica recolectada por el sistema de monitoreo forense v7.8, operado por **Camilo Eduardo González Guerrero** desde su domicilio en Colombia.

## Características

- **Tabla de Eventos Filtrable**: Explore todos los eventos capturados por fecha, intensidad (dB), probabilidad ML
- **Reproducción de Audio**: Escuche cada evento directamente desde el navegador
- **Espectrogramas**: Visualización gráfica de cada evento perturbador
- **Verificador de Integridad**: Valide hashes SHA-256 de archivos individuales y de la cadena completa

## Especificaciones Técnicas

| Parámetro | Valor |
|-----------|-------|
| **Modelo ML** | Random Forest (F1=0.7349) |
| **Features** | 365 dimensiones |
| **Corpus** | 88 positivos + 765 negativos |
| **Umbral EVT** | ≥ 0.35 probabilidad |
| **Frecuencia** | 44100 Hz |
| **Cadena** | SHA-256 encadenado |

## Repositorio

https://github.com/camilo64317/detector_silb

## Certificado Forense Completo

https://github.com/camilo64317/detector_silb/blob/main/CERTIFICADO_FORENSE_V7.8.md
