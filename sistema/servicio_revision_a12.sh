#!/bin/sh
# Página de revisión local; la mantiene el hook DHCP sin exponerla en la LAN.
set -u
project=/opt/research-platform/detector_silb
log=/opt/research-platform/logs/revision-a12-service.log
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
exec 9>/run/revision-a12-service.lock
flock -n 9 || exit 0
echo "$$" >/run/revision-a12-service.pid
stopping=0
child=''
on_stop() {
    stopping=1
    if [ -n "$child" ]; then kill -TERM "$child" 2>/dev/null || true; fi
}
trap on_stop TERM INT
while [ "$stopping" -eq 0 ]; do
    echo "$(date -u +%FT%TZ) iniciando revisión local" >> "$log"
    runuser -u microlinux -- /usr/bin/python3 "$project/sistema/revision_a12.py" >> "$log" 2>&1 &
    child=$!
    wait "$child" || true
    child=''
    if [ "$stopping" -eq 0 ]; then
        sleep 30 & child=$!
        wait "$child" || true
        child=''
    fi
done
rm -f /run/revision-a12-service.pid
echo "$(date -u +%FT%TZ) revisión detenida" >> "$log"
