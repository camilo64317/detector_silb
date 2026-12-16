#!/usr/bin/env python3
"""Revisión local de WAV A12 con etiquetas append-only separadas del audio."""

import argparse
import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

LOCK = threading.Lock()
ROOT = None
LABELS = None
CHOICES = {'si', 'no', 'dudoso'}
SUBTYPES = {'sin_precisar', 'perturbador', 'lejano', 'otro'}


def events():
    manifest = ROOT / 'events.jsonl'
    if not manifest.exists():
        return []
    with manifest.open() as stream:
        return [json.loads(line) for line in stream if line.strip()]


def labels():
    if not LABELS.exists():
        return {}
    current = {}
    prior = '0' * 64
    with LABELS.open() as stream:
        for line in stream:
            if line.strip():
                item = json.loads(line)
                entry_hash = item.pop('entry_sha256')
                expected = hashlib.sha256((prior + json.dumps(item, sort_keys=True,
                                                              ensure_ascii=False)).encode()).hexdigest()
                if item['prior_sha256'] != prior or entry_hash != expected:
                    raise RuntimeError('Cadena de etiquetas inválida')
                item['entry_sha256'] = entry_hash
                prior = entry_hash
                current[item['event_number']] = item
    return current


def append_label(item):
    prior = '0' * 64
    if LABELS.exists():
        with LABELS.open() as stream:
            for line in stream:
                if line.strip():
                    prior = json.loads(line)['entry_sha256']
    item['prior_sha256'] = prior
    item['entry_sha256'] = hashlib.sha256((prior + json.dumps(item, sort_keys=True,
                                                               ensure_ascii=False)).encode()).hexdigest()
    payload = (json.dumps(item, ensure_ascii=False) + '\n').encode()
    descriptor = os.open(LABELS, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        if os.write(descriptor, payload) != len(payload):
            raise OSError('Etiqueta incompleta')
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


PAGE = '''<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Revisión A12</title><style>
body{font:16px system-ui;margin:1.5rem auto;max-width:900px;padding:0 1rem;background:#f7f8fa;color:#16212d}
article{background:white;border:2px solid #ccd3dd;border-radius:8px;padding:1rem;margin:1rem 0}
article.state-perturbador{background:#fff0ed;border-color:#bb4935}
article.state-lejano{background:#ebf5ff;border-color:#3974b5}
article.state-si{background:#ebf7ed;border-color:#408550}
article.state-no{background:#f0f1f3;border-color:#87919e}
article.state-dudoso{background:#fff8df;border-color:#a97913}
.badge{display:inline-block;padding:.3rem .65rem;border-radius:1rem;font-weight:700;background:#dfe5ec}
.state-perturbador .badge{background:#b43123;color:white}
.state-lejano .badge{background:#215c9c;color:white}
.state-si .badge{background:#226c37;color:white}
.state-no .badge{background:#57616f;color:white}
.state-dudoso .badge{background:#8b6200;color:white}
audio{display:block;width:100%;margin:.7rem 0}button{margin:.2rem;padding:.6rem .8rem;cursor:pointer;border:1px solid #6c7784;border-radius:6px;background:white}
button.selected{background:#163e61;color:white;border-color:#163e61;font-weight:700}
.actions{display:flex;flex-wrap:wrap;gap:.25rem;margin:.5rem 0}small{color:#536170}textarea{width:100%;min-height:3rem}
.feedback{min-height:1.4rem;font-weight:700;color:#226c37}
</style><h1>Revisión de audio A12</h1>
<p>Marca lo que escuchas: <strong>sí, perturbador</strong> o <strong>sí, lejano</strong> significan que el sonido está presente. También puedes elegir «sí, sin precisar», «no está» o «dudoso». La etiqueta se guarda aparte; el WAV original no cambia.</p>
<p><label>Mostrar <select id="filter"><option value="pending">Pendientes</option><option value="all">Todos</option><option value="si">Sí</option><option value="no">No</option><option value="dudoso">Dudosos</option></select></label>
<button id="reload">Actualizar</button></p><p id="summary"></p><div id="list"></div><button id="more">Cargar más</button>
<script>
let offset=0,filter='pending'; const size=30;
const escapeHTML=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const choices=[['si','perturbador','Sí · perturbador'],['si','lejano','Sí · lejano'],['si','otro','Sí · otro'],['si','sin_precisar','Sí · sin precisar'],['no',null,'No está'],['dudoso',null,'Dudoso']];
function showState(card,event){
 let kind=event.label==='si'?(event.subtype==='perturbador'?'perturbador':event.subtype==='lejano'?'lejano':'si'):(event.label||'pending');
 card.className='state-'+kind;
 let names={'perturbador':'Sí · perturbador','lejano':'Sí · lejano','otro':'Sí · otro','sin_precisar':'Sí · sin precisar'};
 card.querySelector('.badge').textContent=event.label==='si'?(names[event.subtype||'sin_precisar']||names.sin_precisar):event.label==='no'?'No está':event.label==='dudoso'?'Dudoso':'Pendiente';
 for(const button of card.querySelectorAll('.actions button')){
  let selected=button.dataset.label===event.label&&(event.label!=='si'||button.dataset.subtype===(event.subtype||'sin_precisar'));
  button.classList.toggle('selected',selected);button.setAttribute('aria-pressed',String(selected));
 }
}
async function load(reset=false){if(reset){offset=0;document.querySelector('#list').innerHTML=''}
 let r=await fetch(`/api/events?offset=${offset}&limit=${size}&filter=${filter}`),d=await r.json();
 document.querySelector('#summary').textContent=`${d.total} grabaciones en esta vista. ${d.all_total} en el archivo.`;
 for(const e of d.events){let a=document.createElement('article');
 a.innerHTML=`<strong>#${e.number}</strong> · ${escapeHTML(e.local_time)} · ${e.seconds} s · puntuación máxima ${e.max_probability}<br><small>SHA-256: ${escapeHTML(e.audio_sha256)}</small><audio controls preload="none" src="/audio/${e.number}"></audio><div>Estado: <span class="badge">Pendiente</span></div><div class="actions"></div><textarea maxlength="1000" placeholder="Nota opcional"></textarea><div class="feedback" role="status"></div>`;
 for(const [label,subtype,name] of choices){let button=document.createElement('button');button.textContent=name;button.dataset.label=label;button.dataset.subtype=subtype||'';button.type='button';button.onclick=async()=>{
  button.disabled=true;let feedback=a.querySelector('.feedback');feedback.textContent='Guardando…';
  try{let response=await fetch('/api/label',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({event_number:e.number,label,subtype,note:a.querySelector('textarea').value})});
   if(!response.ok)throw new Error(await response.text());e.label=label;e.subtype=subtype;showState(a,e);feedback.textContent='Guardado. El historial y el WAV original se conservaron.';
  }catch(error){feedback.textContent='No se guardó: '+error.message}finally{button.disabled=false}
 };a.querySelector('.actions').append(button)}
 showState(a,e);
 document.querySelector('#list').append(a)}offset+=d.events.length;
 document.querySelector('#more').hidden=offset>=d.total}
document.querySelector('#filter').onchange=e=>{filter=e.target.value;load(true)};
document.querySelector('#reload').onclick=()=>load(true);
document.querySelector('#more').onclick=()=>load();load(true);
</script></html>'''


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, mime='application/json'):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == '/':
            return self.reply(200, PAGE.encode(), 'text/html; charset=utf-8')
        if url.path == '/api/events':
            query = parse_qs(url.query)
            try:
                offset = max(0, int(query.get('offset', ['0'])[0]))
                limit = min(100, max(1, int(query.get('limit', ['30'])[0])))
            except ValueError:
                return self.reply(400, b'{"error":"pagina invalida"}')
            category = query.get('filter', ['pending'])[0]
            if category not in CHOICES | {'pending', 'all'}:
                return self.reply(400, b'{"error":"filtro invalido"}')
            all_events = events()
            current = labels()
            selected = [r for r in all_events if category == 'all' or
                        (category == 'pending' and r['number'] not in current) or
                        (r['number'] in current and current[r['number']]['label'] == category)]
            selected.reverse()
            result = []
            for record in selected[offset:offset + limit]:
                meta = json.loads((ROOT / record['metadata']).read_text())
                stamp = datetime.fromisoformat(meta['first_window_received_utc'])
                result.append({'number': record['number'],
                               'local_time': stamp.astimezone(__import__('zoneinfo').ZoneInfo('America/Bogota')).strftime('%Y-%m-%d %H:%M:%S'),
                               'seconds': len(meta['probabilities_class_1']),
                               'max_probability': round(max(meta['probabilities_class_1']), 3),
                               'audio_sha256': record['audio_sha256'],
                               'label': current.get(record['number'], {}).get('label'),
                               'subtype': current.get(record['number'], {}).get('subtype')})
            return self.reply(200, json.dumps({'events': result, 'total': len(selected),
                                               'all_total': len(all_events)}).encode())
        if url.path.startswith('/audio/'):
            try:
                number = int(url.path.removeprefix('/audio/'))
            except ValueError:
                return self.reply(404, b'')
            record = next((r for r in events() if r['number'] == number), None)
            if record is None:
                return self.reply(404, b'')
            audio = ROOT / record['audio']
            size = audio.stat().st_size
            start, end = 0, size - 1
            requested = self.headers.get('Range')
            if requested:
                try:
                    bounds = requested.removeprefix('bytes=').split('-', 1)
                    start = int(bounds[0]) if bounds[0] else 0
                    end = min(size - 1, int(bounds[1])) if bounds[1] else size - 1
                    if not 0 <= start <= end < size:
                        raise ValueError()
                except ValueError:
                    return self.reply(416, b'')
            self.send_response(206 if requested else 200)
            self.send_header('Content-Type', 'audio/wav')
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Length', str(end - start + 1))
            if requested:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            with audio.open('rb') as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    block = stream.read(min(65536, remaining))
                    if not block:
                        break
                    self.wfile.write(block)
                    remaining -= len(block)
            return
        self.reply(404, b'')

    def do_POST(self):
        if self.path != '/api/label':
            return self.reply(404, b'')
        origin = self.headers.get('Origin')
        allowed_origins = (f'http://127.0.0.1:{self.server.server_port}',
                           f'http://localhost:{self.server.server_port}')
        if origin and origin not in allowed_origins:
            return self.reply(403, b'{"error":"origen no permitido"}')
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 4096:
                raise ValueError('Tamaño inválido')
            payload = json.loads(self.rfile.read(length))
            number = int(payload['event_number'])
            choice = payload['label']
            note = payload.get('note', '')
            if choice not in CHOICES or not isinstance(note, str) or len(note) > 1000:
                raise ValueError('Etiqueta o nota inválida')
            subtype = payload.get('subtype', 'sin_precisar') if choice == 'si' else None
            if subtype is not None and subtype not in SUBTYPES:
                raise ValueError('Tipo de sonido inválido')
            with LOCK:
                record = next((r for r in events() if r['number'] == number), None)
                if record is None:
                    raise ValueError('Evento inexistente')
                item = {'reviewed_utc': datetime.now(timezone.utc).isoformat(),
                        'event_number': number, 'audio_sha256': record['audio_sha256'],
                        'label': choice, 'subtype': subtype, 'note': note}
                append_label(item)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            return self.reply(400, json.dumps({'error': str(exc)}).encode())
        self.reply(200, json.dumps(item, ensure_ascii=False).encode())


def main():
    global ROOT, LABELS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/opt/research-platform/evidence/a12-v006/operacion-48k24'))
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    ROOT = args.root.resolve()
    LABELS = ROOT / 'review-labels.jsonl'
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Revisión A12 en http://127.0.0.1:{args.port}', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
