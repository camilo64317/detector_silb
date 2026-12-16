#!/bin/sh
# Supervisor local del detector. Se lanza desde el hook de DHCP del Ubuntu persistente.
set -u
root=/opt/research-platform
project="$root/detector_silb"
python="$root/.venv-detector/bin/python"
output="$root/evidence/a12-v006/operacion-48k24"
log="$root/logs/detector-a12-service.log"
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

exec 9>/run/detector-a12-service.lock
flock -n 9 || exit 0
echo "$$" >/run/detector-a12-service.pid
stopping=0
child=''
on_stop() {
    stopping=1
    if [ -n "$child" ]; then
        kill -TERM "$child" 2>/dev/null || true
    fi
}
trap on_stop TERM INT

# El chroot comparte el reloj del dispositivo. Comprobarlo antes de fechar audio.
for attempt in 1 2 3; do
    if /usr/bin/python3 "$project/sistema/verificar_hora_a12.py" --set >> "$log" 2>&1; then
        break
    fi
    echo "$(date -u +%FT%TZ) comprobación NTP falló, intento=$attempt" >> "$log"
    sleep 2
done

while [ "$stopping" -eq 0 ]; do
    hour=$(TZ=America/Bogota date +%H)
    if [ "$hour" -ge 19 ] || [ "$hour" -lt 6 ]; then
        if [ ! -x "$python" ]; then
            echo "$(date -u +%FT%TZ) falta entorno Python: $python" >> "$log"
        elif ! sh "$project/sistema/preparar_audio_a12.sh" >> "$log" 2>&1; then
            echo "$(date -u +%FT%TZ) preparación de audio falló" >> "$log"
        else
            echo "$(date -u +%FT%TZ) iniciando monitor nocturno" >> "$log"
            runuser -u microlinux -- env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
                "$python" "$project/sistema/monitor_a12.py" \
                --seconds 0 --night-only --threshold 0.25 --minimum-free-gb 4 \
                --output "$output" >> "$log" 2>&1 &
            child=$!
            wait "$child"
            result=$?
            child=''
            echo "$(date -u +%FT%TZ) monitor terminó código=$result" >> "$log"
        fi
    fi
    if [ "$stopping" -eq 0 ]; then
        sleep 30 &
        child=$!
        wait "$child" || true
        child=''
    fi
done
rm -f /run/detector-a12-service.pid
echo "$(date -u +%FT%TZ) supervisor detenido" >> "$log"
