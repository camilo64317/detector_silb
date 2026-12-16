#!/bin/sh
# Control del monitor A12 sin systemd. Ejecutar con sudo.
set -eu
[ "$(id -u)" -eq 0 ] || { echo 'Se requiere root' >&2; exit 1; }
project=/opt/research-platform/detector_silb
hook=/etc/dhcp/dhclient-exit-hooks.d/detector-a12
pidfile=/run/detector-a12-service.pid
review_pidfile=/run/revision-a12-service.pid

case "${1:-}" in
    start)
        install -m 644 "$project/sistema/dhclient-exit-hook-a12" "$hook"
        reason=BOUND interface=wlan0 /bin/sh -c '. /etc/dhcp/dhclient-exit-hooks.d/detector-a12'
        echo 'Inicio solicitado; comprobar estado en unos segundos.'
        ;;
    stop)
        if [ -f "$hook" ]; then mv "$hook" "$hook.disabled"; fi
        if [ -f "$pidfile" ]; then
            pid=$(cat "$pidfile")
            case "$pid" in ''|*[!0-9]*) echo 'PID inválido' >&2; exit 1;; esac
            cmd=$(tr '\000' ' ' <"/proc/$pid/cmdline" 2>/dev/null || true)
            case "$cmd" in
                *"$project/sistema/servicio_a12.sh"*) kill -TERM "$pid";;
                *) echo 'PID ya no pertenece al supervisor A12' >&2; exit 1;;
            esac
        fi
        if [ -f "$review_pidfile" ]; then
            review_pid=$(cat "$review_pidfile")
            case "$review_pid" in ''|*[!0-9]*) echo 'PID de revisión inválido' >&2; exit 1;; esac
            review_cmd=$(tr '\000' ' ' <"/proc/$review_pid/cmdline" 2>/dev/null || true)
            case "$review_cmd" in
                *"$project/sistema/servicio_revision_a12.sh"*) kill -TERM "$review_pid";;
                *) echo 'PID ya no pertenece a la revisión A12' >&2; exit 1;;
            esac
        fi
        echo 'Parada solicitada; el hook de arranque quedó desactivado.'
        ;;
    status)
        if [ -f "$hook" ]; then echo 'Arranque DHCP: habilitado'; else echo 'Arranque DHCP: deshabilitado'; fi
        if [ -f "$pidfile" ]; then
            pid=$(cat "$pidfile")
            if kill -0 "$pid" 2>/dev/null; then
                echo "Supervisor: activo PID $pid"
            else
                echo "Supervisor: PID obsoleto $pid"
            fi
        else
            echo 'Supervisor: inactivo'
        fi
        if [ -f "$review_pidfile" ] && kill -0 "$(cat "$review_pidfile")" 2>/dev/null; then
            echo "Revisión local: activo PID $(cat "$review_pidfile")"
        else
            echo 'Revisión local: inactiva'
        fi
        ;;
    *)
        echo 'Uso: sudo sh sistema/control_a12.sh start|stop|status' >&2
        exit 2
        ;;
esac
