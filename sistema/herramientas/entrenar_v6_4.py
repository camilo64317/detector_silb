#!/usr/bin/env python3
"""
Entrenamiento v6.4 - Modelo forense con K-Fold Cross Validation
Corpus: 95 positivos verificados + 388 negativos reales (sin sintéticos)
"""

import json
import numpy as np
import pickle
from pathlib import Path
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report, confusion_matrix
import sys
sys.path.insert(0, str(Path(__file__).parent))
from features_exquisitos import extract_features_exquisitos, features_to_vector

BASE = Path(__file__).parent.parent
CORPUS_POS = BASE / "entrenamiento" / "fundacional" / "positivos"
CORPUS_NEG = BASE / "entrenamiento" / "fundacional" / "negativos"

def cargar_corpus():
    """Carga corpus fundacional sin negativos sintéticos."""
    X, y, metadatos = [], [], []

    # Positivos
    print("[CORPUS] Cargando positivos fundacionales...")
    positivos = list(CORPUS_POS.glob("*.wav"))
    for wav in positivos:
        try:
            feats = extract_features_exquisitos(wav)
            X_vec, _ = features_to_vector(feats)
            X.append(X_vec)
            y.append(1)
            metadatos.append({"file": str(wav), "tipo": "positivo", "source": wav.stem[:10]})
        except Exception as e:
            print(f"  [SKIP] {wav.name}: {e}")
    print(f"[CORPUS] {len([m for m in metadatos if m['tipo']=='positivo'])} positivos cargados")

    # Negativos (solo reales, no sintéticos)
    print("[CORPUS] Cargando negativos reales...")
    negativos = list(CORPUS_NEG.glob("*.wav"))
    for wav in negativos:
        try:
            feats = extract_features_exquisitos(wav)
            X_vec, _ = features_to_vector(feats)
            X.append(X_vec)
            y.append(0)
            metadatos.append({"file": str(wav), "tipo": "negativo_real", "source": wav.stem[:10]})
        except Exception as e:
            print(f"  [SKIP] {wav.name}: {e}")
    print(f"[CORPUS] {len([m for m in metadatos if m['tipo']=='negativo_real'])} negativos reales cargados")

    print(f"\n[CORPUS] Total: {len(y)} muestras ({sum(y)} pos, {len(y)-sum(y)} neg)")
    return np.array(X), np.array(y), metadatos

def entrenar_con_kfold(X, y, n_splits=5):
    """Entrena con K-Fold estratificado (K=5 por defecto)."""
    print(f"\n{'='*70}")
    print(f"ENTRENAMIENTO V6.4 - K-FOLD CROSS VALIDATION (K={n_splits})")
    print(f"{'='*70}")

    # Escalar features
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # K-Fold estratificado
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)

    clf = RandomForestClassifier(
        n_estimators=300,
        max_depth=15,
        min_samples_split=3,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    )

    # Cross-validation
    print(f"\n[K-FOLD] Validando con {n_splits} pliegues estratificados...")
    scores = cross_val_score(clf, X_scaled, y, cv=skf, scoring="f1", n_jobs=-1)

    print(f"\n[K-FOLD RESULTADOS]")
    print(f"  F1 por pliegue: {scores}")
    print(f"  F1 promedio:    {scores.mean():.4f} (+/- {scores.std()*2:.4f})")
    print(f"  F1 mínimo:      {scores.min():.4f}")
    print(f"  F1 máximo:      {scores.max():.4f}")

    # Entrenar modelo final con TODO el corpus
    print(f"\n[ENTRENAMIENTO FINAL] Entrenando con corpus completo...")
    clf.fit(X_scaled, y)

    # Feature importance
    importancias = clf.feature_importances_
    top_idx = np.argsort(importancias)[-10:][::-1]
    print(f"\n[FEATURES TOP 10]")
    for i, idx in enumerate(top_idx, 1):
        print(f"  {i}. Feature {idx}: {importancias[idx]:.4f}")

    return {
        "scaler": scaler,
        "classifier": clf,
        "n_features": X.shape[1],
        "n_positivos": sum(y),
        "n_negativos": len(y) - sum(y),
        "kfold_scores": scores.tolist(),
        "f1_mean": scores.mean(),
        "f1_std": scores.std(),
        "version": "6.4",
        "corpus": "fundacional_95pos_388neg_reales"
    }

def guardar_modelo(modelo, path="modelo_v6_4_fundacional.pkl"):
    with open(path, "wb") as f:
        pickle.dump(modelo, f)
    print(f"\n[OK] Modelo v6.4 guardado: {path}")
    print(f"     F1 promedio: {modelo['f1_mean']:.4f}")

def main():
    X, y, metadatos = cargar_corpus()

    if len(y) < 50:
        print("[FATAL] Corpus insuficiente")
        return

    modelo = entrenar_con_kfold(X, y, n_splits=5)
    guardar_modelo(modelo)

    print(f"\n{'='*70}")
    print("ENTRENAMIENTO COMPLETADO")
    print(f"{'='*70}")

if __name__ == "__main__":
    main()
