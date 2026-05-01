#!/usr/bin/env python3
"""Prueba de envío de correo forense"""

import smtplib
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path
import os

BASE = Path(__file__).parent.parent
ENV_FILE = BASE / "sistema" / "config" / "gmail.env"

def cargar_config():
    cfg = {}
    if ENV_FILE.exists():
        with open(ENV_FILE) as f:
            for line in f:
                if '=' in line and not line.startswith('#'):
                    k, v = line.strip().split('=', 1)
                    cfg[k] = v
    return cfg

def test_email():
    cfg = cargar_config()
    print(f"Configuración cargada:")
    print(f"  SMTP_HOST: {cfg.get('SMTP_HOST', 'NO CONFIGURADO')}")
    print(f"  SMTP_USER: {cfg.get('SMTP_USER', 'NO CONFIGURADO')}")
    print(f"  EMAIL_DESTINO: {cfg.get('EMAIL_DESTINO', 'NO CONFIGURADO')}")

    msg = EmailMessage()
    msg["From"] = cfg.get("SMTP_USER", "")
    msg["To"] = cfg.get("EMAIL_DESTINO", "")
    msg["Date"] = formatdate(localtime=True)
    msg["Subject"] = "[PRUEBA] Sistema Forense - Test de Correo v6.4"

    body = """PRUEBA DE SISTEMA FORENSE
═══════════════════════════════════════════════════════════════

Esta es una prueba del sistema de monitoreo acústico judicial.

FECHA/HORA: Prueba realizada exitosamente
ESTADO: Correo funcionando correctamente

Si recibe este mensaje, el sistema está configurado correctamente
para enviar alertas de silbatos nocturnos.

───────────────────────────────────────────────────────────────
Sistema Forense v6.4 | F1=0.8006
"""
    msg.set_content(body)

    try:
        print(f"\nConectando a {cfg.get('SMTP_HOST')}:{cfg.get('SMTP_PORT', 465)}...")
        with smtplib.SMTP_SSL(cfg.get("SMTP_HOST", ""), int(cfg.get("SMTP_PORT", 465)), timeout=30) as smtp:
            smtp.login(cfg.get("SMTP_USER", ""), cfg.get("SMTP_PASS", ""))
            smtp.send_message(msg)
        print("[OK] Correo de prueba enviado exitosamente!")
        return True
    except Exception as e:
        print(f"[ERROR] Falló el envío: {e}")
        return False

if __name__ == "__main__":
    test_email()
