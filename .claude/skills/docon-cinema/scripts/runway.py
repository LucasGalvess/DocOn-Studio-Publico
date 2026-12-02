"""DocOn · geração por IA na Runway (API de desenvolvedor): vídeo a partir de imagem ou texto e imagem a partir de texto.

Como módulo (usado pelo run_brief no bloco B-roll com "ia"):
    import runway; caminho = runway.gerar(prompt, pasta_cache, imagem=None, modelo='kling3.0_pro', ratio='1080:1920', dur=5, teto=300)
Como comando:
    python3 runway.py video SAIDA.mp4 --prompt "..." [--imagem img.png] [--modelo kling3.0_pro] [--ratio 1080:1920] [--dur 5] [--ref r.png ...] [--audio] [--teto 300]
    python3 runway.py imagem SAIDA.png --prompt "..." [--modelo gen4_image] [--ratio 1080:1920] [--ref r.png ...]
    python3 runway.py saldo

Regras: a chave NÃO fica aqui nem em variável (o proxy do ambiente injeta o Authorization em api.dev.runwayml.com;
fora dele, exporte RUNWAY_KEY). Toda geração custa créditos (1 crédito = US$ 0,01): o custo é estimado antes, o teto
por chamada é respeitado e o resultado vai para um cache por conteúdo (o mesmo pedido nunca é cobrado duas vezes).
Formatos conferidos em https://docs.dev.runwayml.com/api.md (cada modelo aceita campos próprios; ver CAMPOS).
"""
import sys, os, json, time, base64, hashlib, argparse, mimetypes, urllib.request, urllib.error
API = 'https://api.dev.runwayml.com'; VER = '2024-11-06'
# créditos por segundo (vídeo) ou por imagem, da conta DocOn (MCP list_models). Atualize se a Runway mudar.
CUSTO = {'kling3.0_pro': 12, 'kling3.0_standard': 9, 'kling3.0_4k': 43, 'klingO3_pro': 17, 'klingO3_standard': 13, 'kling_4': 15.7,
         'kling_4_flash': 9.4, 'veo3.1': 20, 'veo3.1_fast': 10, 'gen4_turbo': 5, 'gen4.5': 12, 'seedance2': 30, 'seedance2_5': 30,
         'hailuo3': 10, 'hailuo3_lite': 3, 'wan3': 5, 'wan3_prime': 6.8,
         'gen4_image': 8, 'gen4_image_turbo': 2, 'gpt_image_2': 20, 'gemini_image3_pro': 20, 'ideogram_4_6': 1, 'seedream5_pro': 5}
IMAGEM = {'gen4_image', 'gen4_image_turbo', 'gpt_image_2', 'gemini_image3_pro', 'ideogram_4_6', 'seedream5_pro'}
COM_AUDIO = {'kling3.0_pro', 'kling3.0_standard', 'kling3.0_4k', 'klingO3_pro', 'klingO3_standard', 'veo3.1', 'veo3.1_fast'}   # áudio padrão ligado: desligamos no B-roll
COM_REFS = {'klingO3_pro': 'references', 'klingO3_standard': 'references', 'gen4_image': 'referenceImages', 'gen4_image_turbo': 'referenceImages', 'gpt_image_2': 'referenceImages'}

def _req(method, path, body=None, tags='docon'):
    h = {'X-Runway-Version': VER, 'Content-Type': 'application/json', 'X-Runway-Tags': tags}
    if os.environ.get('RUNWAY_KEY'): h['Authorization'] = 'Bearer ' + os.environ['RUNWAY_KEY']
    r = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120) as f: return json.loads(f.read() or b'{}')
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'Runway {e.code}: {e.read().decode(errors="ignore")[:500]}')

def saldo(): return float(_req('GET', '/v1/organization').get('creditBalance', 0))

def _uri(path):
    mt = mimetypes.guess_type(path)[0] or 'image/png'; b = open(path, 'rb').read()
    if len(b) > 3_300_000:                                    # data URI tem limite: reduz antes de enviar
        import cv2; im = cv2.imread(path); s = (3_000_000 / len(b)) ** 0.5
        ok, enc = cv2.imencode('.jpg', cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 92]); b, mt = enc.tobytes(), 'image/jpeg'
    return f'data:{mt};base64,' + base64.b64encode(b).decode()

def custo(modelo, dur=5): c = CUSTO.get(modelo); return None if c is None else (c if modelo in IMAGEM else c * dur)

def gerar(prompt, pasta, imagem=None, modelo='kling3.0_pro', ratio='1080:1920', dur=5, refs=(), audio=False, teto=300, seed=None, tags='docon', log=print):
    """Gera (ou devolve do cache) e retorna o caminho do arquivo. Levanta RuntimeError se passar do teto ou do saldo."""
    os.makedirs(pasta, exist_ok=True); ehimg = modelo in IMAGEM
    h = hashlib.sha1(json.dumps([prompt, modelo, ratio, dur, bool(audio), seed], ensure_ascii=False).encode())
    for p in [imagem, *refs]:
        if p: h.update(open(p, 'rb').read())
    saida = os.path.join(pasta, f'{modelo}_{h.hexdigest()[:12]}.' + ('png' if ehimg else 'mp4'))
    if os.path.exists(saida) and os.path.getsize(saida) > 1000: log(f'runway: do cache {os.path.basename(saida)} (sem custo)'); return saida
    est = custo(modelo, dur)
    if est is None: raise RuntimeError(f'modelo sem preço conhecido: {modelo} (confira com o MCP list_models e acrescente em CUSTO)')
    if est > teto: raise RuntimeError(f'{modelo} {dur}s custaria ~{est:.0f} créditos, acima do teto {teto}')
    sd = saldo()
    if sd < est: raise RuntimeError(f'saldo insuficiente na Runway: {sd:.0f} créditos, precisa de ~{est:.0f}')
    if ehimg:
        body = {'model': modelo, 'promptText': prompt, 'ratio': ratio}
        if refs: body['referenceImages'] = [{'uri': _uri(p)} for p in refs]
        ep = '/v1/text_to_image'
    else:
        body = {'model': modelo, 'promptText': prompt, 'duration': int(dur) if modelo not in ('veo3.1', 'veo3.1_fast') else dur}
        if ratio: body['ratio'] = ratio
        if modelo in COM_AUDIO: body['audio'] = bool(audio)
        if refs and COM_REFS.get(modelo): body[COM_REFS[modelo]] = [{'uri': _uri(p)} for p in refs]
        if imagem: body['promptImage'] = _uri(imagem); ep = '/v1/image_to_video'
        else: ep = '/v1/text_to_video'
    if seed is not None: body['seed'] = seed
    log(f'runway: gerando {modelo} {"imagem" if ehimg else f"{dur}s"} (~{est:.0f} créditos, saldo {sd:.0f})')
    t = _req('POST', ep, body, tags); tid = t['id']
    while True:
        time.sleep(6); s = _req('GET', f'/v1/tasks/{tid}', tags=tags); st = s.get('status')
        if st == 'SUCCEEDED': break
        if st in ('FAILED', 'CANCELLED'): raise RuntimeError(f'Runway falhou ({tid}): {s.get("failure")} {s.get("failureCode")}')
    urllib.request.urlretrieve(s['output'][0], saida)
    json.dump({'tarefa': tid, 'modelo': modelo, 'prompt': prompt, 'dur': dur, 'creditos': (s.get('cost') or {}).get('credits', est)},
              open(saida + '.json', 'w'), ensure_ascii=False)
    log(f'runway: pronto {os.path.basename(saida)} · {(s.get("cost") or {}).get("credits", est)} créditos'); return saida

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('tipo', choices=['video', 'imagem', 'saldo']); ap.add_argument('saida', nargs='?')
    ap.add_argument('--prompt'); ap.add_argument('--imagem'); ap.add_argument('--modelo'); ap.add_argument('--ratio', default='1080:1920')
    ap.add_argument('--dur', type=float, default=5); ap.add_argument('--ref', nargs='*', default=[]); ap.add_argument('--audio', action='store_true')
    ap.add_argument('--teto', type=float, default=300); ap.add_argument('--seed', type=int); ap.add_argument('--so-custo', action='store_true')
    A = ap.parse_args()
    if A.tipo == 'saldo': print(f'{saldo():.0f} créditos'); sys.exit(0)
    mod = A.modelo or ('gen4_image' if A.tipo == 'imagem' else 'kling3.0_pro'); est = custo(mod, A.dur)
    print(f'{mod} · ~{est} créditos (~US$ {est / 100 if est else "?"})')
    if A.so_custo: sys.exit(0)
    try: p = gerar(A.prompt, os.path.join(os.path.dirname(os.path.abspath(A.saida)) or '.', '.runway_cache'), A.imagem, mod, A.ratio, A.dur, A.ref, A.audio, A.teto, A.seed)
    except RuntimeError as e: raise SystemExit(str(e))
    import shutil; shutil.copy(p, A.saida); print('ok', A.saida)
