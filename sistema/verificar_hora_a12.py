#!/usr/bin/env python3
"""Comprueba dos servidores NTP; opcionalmente ajusta el reloj del dispositivo."""

import argparse
import json
import socket
import struct
import time
from datetime import datetime, timezone

SERVERS = ('time.cloudflare.com', 'time.google.com')
NTP_EPOCH = 2208988800


def sample(server):
    address = socket.getaddrinfo(server, 123, type=socket.SOCK_DGRAM)[0][4]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(3)
        before = time.time()
        sock.sendto(b'\x1b' + b'\0' * 47, address)
        packet, source = sock.recvfrom(48)
        after = time.time()
    if source[0] != address[0] or len(packet) < 48 or packet[1] == 0:
        raise RuntimeError(f'Respuesta NTP inválida de {server}')
    seconds, fraction = struct.unpack('!II', packet[40:48])
    remote = seconds - NTP_EPOCH + fraction / 2**32
    return {'server': server, 'offset_seconds': remote - (before + after) / 2,
            'roundtrip_seconds': after - before}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--set', action='store_true', help='Ajustar si el desfase es fiable y mayor de 1 s')
    args = parser.parse_args()
    results = []
    for server in SERVERS:
        try:
            results.append(sample(server))
        except (OSError, RuntimeError) as exc:
            results.append({'server': server, 'error': str(exc)})
    valid = [item for item in results if 'offset_seconds' in item]
    agreement = len(valid) == 2 and abs(valid[0]['offset_seconds'] - valid[1]['offset_seconds']) <= 0.5
    offset = sum(item['offset_seconds'] for item in valid) / len(valid) if agreement else None
    action = 'check_only'
    if args.set:
        if offset is None or abs(offset) > 300:
            action = 'not_set_unreliable_or_large_offset'
        elif abs(offset) >= 1:
            time.clock_settime(time.CLOCK_REALTIME, time.time() + offset)
            action = 'clock_set'
        else:
            action = 'within_one_second'
    print(json.dumps({'checked_utc': datetime.now(timezone.utc).isoformat(),
                      'samples': results, 'agreement': agreement,
                      'estimated_offset_seconds': offset, 'action': action}), flush=True)
    if not agreement:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
