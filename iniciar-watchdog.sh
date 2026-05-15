#!/bin/bash
# Inicia el watchdog que vigila y reinicia el monitor automáticamente
# El watchdog ejecuta monitor_ml.py y lo reinicia si se congela

cd /home/userland/sonido-monitor

echo "=== Iniciando Watchdog v1.0 ==="
echo "El watchdog vigilará el monitor y lo reiniciará automáticamente si se congela"
echo "Log del watchdog: sistema/logs/watchdog.log"
echo ""

# Ejecutar watchdog en background
nohup python3 sistema/watchdog.py > sistema/logs/watchdog.log 2>&1 &
WATCHDOG_PID=$!

echo "Watchdog iniciado (PID: $WATCHDOG_PID)"
echo ""
echo "Para ver el log en tiempo real:"
echo "  tail -f sistema/logs/watchdog.log"
echo ""
echo "Para detener:"
echo "  kill $WATCHDOG_PID"
echo "  pkill -f watchdog.py"
