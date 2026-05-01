#!/usr/bin/env python3
"""
ENTRENAMIENTO V7.0 - Modelo forense con ponderación por intensidad
Corpus: Positivos filtrados (dB >= -55) + Perturbadores con peso 2x
Features: 230 dimensiones (184 originales + 46 nuevas)

Estrategia:
- EXCLUIR positivos con dB < -55 (diluyen el modelo)
- PONDERAR 2x perturbadores (dB > -40)
- K-Fold Cross Validation estratificado
"""

import json
import numpy as np
import pickle
from pathlib import Path
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report, confusion_matrix
import wave
import struct
import math
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from sistema.detector_ml.features_exquisitos_v7 import extract_features_exquisitos, features_to_vector

BASE = Path(__file__).parent.parent
CORPUS_POS = BASE.parent / "entrenamiento" / "fundacional" / "positivos"
CORPUS_NEG = BASE.parent / "entrenamiento" / "fundacional" / "negativos"

# Umbrales de intensidad
UMBRAL_EXCLUSION = -55.0  # Excluir positivos más tenues que esto
UMBRAL_PERTURBADOR = -40.0  # Perturbadores reciben peso 2x


def calcular_db_rms(wav_path):
    """Calcula RMS en dB de un archivo WAV."""
    try:
        with wave.open(str(wav_path), "rb") as w:
            raw = w.readframes(w.getnframes())
            sw = w.getsampwidth()
        if sw == 2:
            vals = [s/32768.0 for s in struct.unpack(f"<{len(raw)//2}h", raw)]
        elif sw == 1:
            vals = [(b-128)/128.0 for b in raw]
        else:
            return -100.0
        if not vals:
            return -100.0
        rms = math.sqrt(sum(x*x for x in vals)/len(vals))
        return 20.0*math.log10(rms) if rms > 0 else -100.0
    except:
        return -100.0


def cargar_corpus_con_filtrado():
    """
    Carga corpus con filtrado por intensidad y ponderación.
    - Excluye positivos con dB < -55
    - Marca perturbadores para peso 2x
    """
    X, y, weights, metadatos = [], [], [], []

    # === POSITIVOS (con filtrado) ===
    print("[CORPUS] Cargando positivos (filtrado dB >= -55)...")
    positivos = list(CORPUS_POS.glob("*.wav"))
    positivos_filtrados = 0
    perturbadores = 0

    for wav in positivos:
        db = calcular_db_rms(wav)

        # FILTRAR: excluir muy tenues
        if db < UMBRAL_EXCLUSION:
            print(f"   [EXCLUIDO] {wav.name} ({db:+.1f} dB)")
            positivos_filtrados += 1
            continue

        try:
            feats = extract_features_exquisitos(wav)
            X_vec, _ = features_to_vector(feats)
            X.append(X_vec)
            y.append(1)

            # PONDERAR: perturbadores tienen peso 2x
            if db > UMBRAL_PERTURBADOR:
                weights.append(2.0)
                perturbadores += 1
                tipo = "positivo_perturbador"
            else:
                weights.append(1.0)
                tipo = "positivo_moderado"

            metadatos.append({
                "file": str(wav),
                "tipo": tipo,
                "db": round(db, 2),
                "source": wav.stem[:10]
            })
        except Exception as e:
            print(f"   [ERROR] {wav.name}: {e}")

    print(f"[CORPUS] {len([m for m in metadatos if 'positivo' in m['tipo']])} positivos cargados")
    print(f"   - Perturbadores (dB > -40): {perturbadores} (peso 2x)")
    print(f"   - Moderados (-55 a -40 dB): {len(metadatos) - perturbadores} (peso 1x)")
    print(f"   - Excluidos (dB < -55): {positivos_filtrados}")

    # === NEGATIVOS ===
    print("\n[CORPUS] Cargando negativos...")
    negativos = list(CORPUS_NEG.glob("*.wav"))

    for wav in negativos:
        try:
            feats = extract_features_exquisitos(wav)
            X_vec, _ = features_to_vector(feats)
            X.append(X_vec)
            y.append(0)
            weights.append(1.0)  # Peso normal
            metadatos.append({
                "file": str(wav),
                "tipo": "negativo",
                "db": round(calcular_db_rms(wav), 2),
                "source": wav.stem[:10]
            })
        except Exception as e:
            print(f"   [SKIP] {wav.name}: {e}")

    print(f"[CORPUS] {len([m for m in metadatos if m['tipo']=='negativo'])} negativos cargados")

    print(f"\n[CORPUS] Total: {len(y)} muestras ({sum(y)} pos, {len(y)-sum(y)} neg)")
    return np.array(X), np.array(y), np.array(weights), metadatos


def entrenar_con_kfold_ponderado(X, y, sample_weights, n_splits=5):
    """
    Entrena con K-Fold estratificado y pesos de muestra.
    """
    print(f"\n{'='*70}")
    print(f"ENTRENAMIENTO V7.0 - K-FOLD CON PONDERACIÓN (K={n_splits})")
    print(f"{'='*70}")

    # Escalar features
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # K-Fold estratificado
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)

    # Random Forest con pesos de clase balanceados + sample weights
    clf = RandomForestClassifier(
        n_estimators=300,
        max_depth=15,
        min_samples_split=3,
        min_samples_leaf=2,
        class_weight="balanced",  # Balancea clases (pos/neg)
        random_state=42,
        n_jobs=-1
    )

    # Cross-validation CON PESOS
    print(f"\n[K-FOLD] Validando con {n_splits} pliegues (con pesos)...")

    # cross_val_score no soporta sample_weights directamente,
    # hacemos manual CV
    fold_scores = []
    for train_idx, test_idx in skf.split(X_scaled, y):
        X_train, X_test = X_scaled[train_idx], X_scaled[test_idx]
        y_train, y_test = y[train_idx], y[test_idx]
        w_train = sample_weights[train_idx]

        clf.fit(X_train, y_train, sample_weight=w_train)
        y_pred = clf.predict(X_test)

        from sklearn.metrics import f1_score
        score = f1_score(y_test, y_pred)
        fold_scores.append(score)

    scores = np.array(fold_scores)

    print(f"\n[K-FOLD RESULTADOS]")
    print(f"  F1 por pliegue: {scores}")
    print(f"  F1 promedio:    {scores.mean():.4f} (+/- {scores.std()*2:.4f})")
    print(f"  F1 mínimo:      {scores.min():.4f}")
    print(f"  F1 máximo:      {scores.max():.4f}")

    # Entrenar modelo final con TODO el corpus y pesos
    print(f"\n[ENTRENAMIENTO FINAL] Entrenando con corpus completo (ponderado)...")
    clf.fit(X_scaled, y, sample_weight=sample_weights)

    # Feature importance
    importancias = clf.feature_importances_
    top_idx = np.argsort(importancias)[-10:][::-1]
    print(f"\n[FEATURES TOP 10]")
    for i, idx in enumerate(top_idx, 1):
        print(f"  {i}. Feature {idx}: {importancias[idx]:.4f}")

    # Métricas de clasificación
    y_pred = clf.predict(X_scaled)
    print(f"\n[METRICAS DE CLASIFICACION]")
    print(classification_report(y, y_pred, target_names=["Ruido", "Silbato"], digits=4))

    # Matriz de confusión
    cm = confusion_matrix(y, y_pred)
    print(f"\n[MATRIZ DE CONFUSION]")
    print(f"                Predicho")
    print(f"                Ruido    Silbato")
    print(f"  Real Ruido     {cm[0,0]:5d}    {cm[0,1]:5d}")
    print(f"  Real Silbato   {cm[1,0]:5d}    {cm[1,1]:5d}")

    return {
        "scaler": scaler,
        "classifier": clf,
        "n_features": X.shape[1],
        "n_positivos": sum(y),
        "n_negativos": len(y) - sum(y),
        "kfold_scores": scores.tolist(),
        "f1_mean": float(scores.mean()),
        "f1_std": float(scores.std()),
        "version": "7.0",
        "corpus": f"filtrado_dB{UMBRAL_EXCLUSION}_ponderado_perturbadores",
        "features": "230_dim_v7",
        "umbrales": {
            "exclusion_db": UMBRAL_EXCLUSION,
            "perturbador_db": UMBRAL_PERTURBADOR
        }
    }


def guardar_modelo(modelo, path="modelo_v7_0_ponderado.pkl"):
    model_path = BASE / "detector_ml" / path
    with open(model_path, "wb") as f:
        pickle.dump(modelo, f)
    print(f"\n[OK] Modelo v7.0 guardado: {model_path}")
    print(f"     F1 promedio: {modelo['f1_mean']:.4f}")
    print(f"     Corpus: {modelo['n_positivos']} pos + {modelo['n_negativos']} neg")
    print(f"     Features: {modelo['n_features']} dimensiones")


def main():
    print("=" * 70)
    print("ENTRENAMIENTO V7.0 - MODELO PONDERADO POR INTENSIDAD")
    print("=" * 70)
    print(f"Exclusión: positivos con dB < {UMBRAL_EXCLUSION}")
    print(f"Ponderación: perturbadores (dB > {UMBRAL_PERTURBADOR}) peso 2x")
    print("=" * 70)

    X, y, weights, metadatos = cargar_corpus_con_filtrado()

    if len(y) < 50:
        print("[FATAL] Corpus insuficiente")
        return

    modelo = entrenar_con_kfold_ponderado(X, y, weights, n_splits=5)
    guardar_modelo(modelo)

    print(f"\n{'='*70}")
    print("ENTRENAMIENTO V7.0 COMPLETADO")
    print(f"{'='*70}")
    print(f"Modelo anterior: v6.4 (F1=0.8006, 95+388, 184 features)")
    print(f"Modelo nuevo:    v7.0 (F1={modelo['f1_mean']:.4f}, {modelo['n_positivos']}+{modelo['n_negativos']}, {modelo['n_features']} features)")
    print(f"\nSiguiente paso: Actualizar monitor_ml.py para usar modelo v7.0")

    # Guardar metadatos del entrenamiento
    metadata_path = BASE / "detector_ml" / "entrenamiento_v7_metadata.json"
    with open(metadata_path, 'w') as f:
        json.dump({
            "fecha": str(np.datetime64('now', 's')),
            "f1_mean": float(modelo['f1_mean']),
            "n_positivos": int(modelo['n_positivos']),
            "n_negativos": int(modelo['n_negativos']),
            "excluidos_db": float(UMBRAL_EXCLUSION),
            "perturbador_db": float(UMBRAL_PERTURBADOR)
        }, f, indent=2)
    print(f"\n[OK] Metadata guardada: {metadata_path}")


if __name__ == "__main__":
    main()
