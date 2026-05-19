#!/bin/bash
# Inicio diario del monitor forense - Ejecutar al despertar UserLand
# Limpia procesos zombies y arranca monitor v8.0.12

cd /home/userland/sonido-monitor

echo "[1/4] Matando procesos anteriores..."
pkill -9 -f monitor_ml.py 2>/dev/null
pkill -9 -f ffmpeg.*pulse 2>/dev/null
sleep 2

echo "[2/4] Limpiando temporales..."
find sistema/tmp -name "*.wav" -delete 2>/dev/null
find sistema/tmp -name "lst_*.txt" -delete 2>/dev/null
rm -f sistema/tmp/.monitor.pid

echo "[3/4] Iniciando monitor..."
nohup python3 sistema/monitor_ml.py > /dev/null 2>&1
sleep 5

echo "[4/4] Verificando..."
if [ -f sistema/tmp/.monitor.pid ]; then
    PID=$(cat sistema/tmp/.monitor.pid)
    if kill -0 $PID 2>/dev/null; then
        echo "OK - Monitor activo (PID: $PID)"
        tail -3 sistema/logs/maestro_ml.log
    else
        echo "ERROR - PID existe pero proceso no corre"
    fi
else
    echo "ERROR - No se creo archivo PID"
fi
