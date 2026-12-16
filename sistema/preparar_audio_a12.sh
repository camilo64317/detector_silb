#!/bin/sh
# Expone los nodos ALSA presentes en sysfs y activa la ruta ADC1 probada en A12.
set -eu

[ "$(id -u)" -eq 0 ] || { echo 'Se requiere root' >&2; exit 1; }
mkdir -p /dev/snd
# Ubuntu no tiene systemd/udev; multiprocessing necesita POSIX semáforos aquí.
install -d -m 1777 /dev/shm
for name in controlC0 pcmC0D1c timer; do
    sysdev="/sys/class/sound/$name/dev"
    [ -r "$sysdev" ] || { echo "Falta $sysdev" >&2; exit 1; }
    major=$(cut -d: -f1 "$sysdev")
    minor=$(cut -d: -f2 "$sysdev")
    node="/dev/snd/$name"
    if [ -e "$node" ]; then
        [ -c "$node" ] || { echo "$node no es dispositivo de caracteres" >&2; exit 1; }
        expected=$(printf '%x:%x' "$major" "$minor")
        [ "$(stat -c '%t:%T' "$node")" = "$expected" ] || {
            echo "Número de dispositivo inesperado en $node" >&2; exit 1;
        }
    else
        mknod -m 660 "$node" c "$major" "$minor"
    fi
    chown root:microlinux "$node"
    chmod 660 "$node"
done

amixer -c 0 cset numid=27 1 >/dev/null  # Audio_Preamp1_Switch = IN_ADC1
amixer -c 0 cset numid=45 3 >/dev/null  # Audio_Preamp2_Switch = IN_ADC3
amixer -c 0 cset numid=23 1 >/dev/null  # Audio_ADC_1_Switch = On
amixer -c 0 cset numid=24 1 >/dev/null  # Audio_ADC_2_Switch = On
amixer -c 0 cset numid=32 3 >/dev/null  # PGA1 = 18 dB; margen para sonidos fuertes
amixer -c 0 cset numid=33 5 >/dev/null  # PGA2 = 30 dB; canal sensible para sonidos tenues
echo 'A12_AUDIO_READY'
