#!/usr/bin/env python3
"""Predictor supervisado usando Random Forest."""
import json
import pickle
import numpy as np
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from features_exquisitos import extract_features_exquisitos, features_to_vector


class SupervisedPredictor:
    def __init__(self, model_path="modelo_supervisado.pkl"):
        with open(model_path, "rb") as f:
            self.modelo = pickle.load(f)
        self.scaler = self.modelo["scaler"]
        self.clf = self.modelo["classifier"]
        print("[INFO] Modelo supervisado cargado")

    def extract_combined(self, wav_path):
        """Extrae features combinadas (exquisitas + scores originales)."""
        # Features exquisitas
        feats = extract_features_exquisitos(wav_path)
        X_exquisitos, _ = features_to_vector(feats)

        # Scores originales - importar desde directorio padre
        parent_dir = str(Path(__file__).parent.parent.absolute())
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        from detector import score_match, extract_features as detector_extract

        with open(Path(__file__).parent.parent / "firma.json", "r") as f:
            sig_pos = json.load(f)
        with open(Path(__file__).parent.parent / "firma_negativas.json", "r") as f:
            sig_neg = json.load(f)

        feat_detector = detector_extract(Path(wav_path))
        res_pos = score_match(sig_pos, feat_detector)
        res_neg = score_match(sig_neg, feat_detector)

        score_pos = res_pos["similarity"] if isinstance(res_pos, dict) else float(res_pos)
        score_neg = res_neg["similarity"] if isinstance(res_neg, dict) else float(res_neg)

        X_combined = np.concatenate([
            X_exquisitos,
            [score_pos, score_neg, score_pos - score_neg]
        ])

        return X_combined, score_pos, score_neg

    def predict(self, wav_path):
        try:
            X, score_pos_orig, score_neg_orig = self.extract_combined(wav_path)
            X_scaled = self.scaler.transform(X.reshape(1, -1))

            prob = self.clf.predict_proba(X_scaled)[0]
            pred = self.clf.predict(X_scaled)[0]

            return {
                "is_whistle": bool(pred),
                "confidence": round(prob[pred], 4),
                "prob_silbato": round(prob[1], 4),
                "prob_ruido": round(prob[0], 4),
                "score_pos_orig": round(score_pos_orig, 4),
                "score_neg_orig": round(score_neg_orig, 4)
            }
        except Exception as e:
            return {"error": str(e), "is_whistle": False}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python3 predictor_supervisado.py <archivo.wav>")
        sys.exit(1)

    predictor = SupervisedPredictor()
    result = predictor.predict(sys.argv[1])
    print(json.dumps(result, indent=2))
