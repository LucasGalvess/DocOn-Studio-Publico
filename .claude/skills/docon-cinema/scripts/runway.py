"""DocOn · gera vídeo por IA na Runway (API de desenvolvedor) a partir de uma imagem + prompt e baixa o resultado.

uso: python3 runway.py IMAGEM SAIDA.mp4 --prompt "..." [--modelo kling3.0_pro] [--ratio 1080:1920] [--dur 5]
                       [--ref img2.png ...] [--seed N] [--so-custo]
A chave NÃO fica aqui nem em variável: o proxy do ambiente injeta o Authorization em api.dev.runwayml.com
(cadastrada com request_credential). Fora desse ambiente, exporte RUNWAY_KEY.
Custo = créditos/s do modelo × duração (1 crédito = US$ 0,01). Confira com o MCP list_models / get_credit_balance.
"""
import sys, os, json, time, base64, argparse, mimetypes, urllib.request, urllib.error
API = 'https://api.dev.runwayml.com'; VER = '2024-11-06'
CUSTO = {'kling3.0_pro': 12, 'kling3.0_standard': 9, 'klingO3_pro': 17, 'veo3.1': 20, 'veo3.1_fast': 10, 'gen4_turbo': 5, 'gen4.5': 12, 'seedance2': 30, 'hailuo3': 10, 'wan3': 5}

def req(method, path, body=None):
    h = {'X-Runway-Version': VER, 'Content-Type': 'application/json'}
    if os.environ.get('RUNWAY_KEY'): h['Authorization'] = 'Bearer ' + os.environ['RUNWAY_KEY']
    r = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120) as f: return json.loads(f.read() or b'{}')
    except urllib.error.HTTPError as e:
        raise SystemExit(f'Runway {e.code}: {e.read().decode(errors="ignore")[:600]}')

def data_uri(path):
    mt = mimetypes.guess_type(path)[0] or 'image/png'
    b = open(path, 'rb').read()
    if len(b) > 3_300_000:                           # data URI tem limite (~5 MB em base64): reduz antes
        import cv2; im = cv2.imread(path); s = (3_000_000 / len(b)) ** 0.5
        ok, enc = cv2.imencode('.jpg', cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 92]); b, mt = enc.tobytes(), 'image/jpeg'
    return f'data:{mt};base64,' + base64.b64encode(b).decode()

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('imagem'); ap.add_argument('saida')
    ap.add_argument('--prompt', required=True); ap.add_argument('--modelo', default='kling3.0_pro'); ap.add_argument('--ratio', default='1080:1920')
    ap.add_argument('--dur', type=int, default=5); ap.add_argument('--ref', nargs='*', default=[]); ap.add_argument('--seed', type=int)
    ap.add_argument('--so-custo', action='store_true')
    A = ap.parse_args()
    c = CUSTO.get(A.modelo); print(f'modelo {A.modelo} · {A.dur}s · ~{c * A.dur if c else "?"} créditos (~US$ {c * A.dur / 100 if c else "?"})', flush=True)
    if A.so_custo: sys.exit(0)
    body = {'model': A.modelo, 'promptImage': data_uri(A.imagem), 'promptText': A.prompt, 'duration': A.dur}
    if A.ratio: body['ratio'] = A.ratio
    if A.seed is not None: body['seed'] = A.seed
    if A.ref: body['references'] = [{'type': 'image', 'uri': data_uri(p)} for p in A.ref]
    t = req('POST', '/v1/image_to_video', body); tid = t['id']; print('tarefa', tid, flush=True)
    while True:
        time.sleep(6); s = req('GET', f'/v1/tasks/{tid}'); st = s.get('status')
        print(st, s.get('progress', ''), flush=True)
        if st == 'SUCCEEDED': break
        if st in ('FAILED', 'CANCELLED'): raise SystemExit(f'falhou: {s.get("failure")} {s.get("failureCode")}')
    url = s['output'][0]; urllib.request.urlretrieve(url, A.saida); print('ok', A.saida)
