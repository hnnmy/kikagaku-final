"""受け取った音は 1 件ずつ CPU で解析する。利用者ごとの一覧はブラウザー側で持つ。"""
import os
for key, value in {'OMP_NUM_THREADS':'2','MKL_NUM_THREADS':'2','OPENBLAS_NUM_THREADS':'1'}.items():
    os.environ[key] = value

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from .examples import synth
from .predict import Predictor
from .wav import MAX_BYTES, AudioError

HERE = Path(__file__).resolve().parent
STATIC = HERE / 'static'
PORT = 8765
LOCAL = '127.0.0.1:' + str(PORT)
ORIGIN = os.getenv('TAKECHO_ORIGIN', 'http://' + LOCAL)
SITE = urlsplit(ORIGIN)
if (not SITE.hostname or SITE.username or SITE.password or SITE.path or SITE.query or SITE.fragment
        or SITE.scheme not in ('https','http') or (SITE.scheme=='http' and SITE.hostname!='127.0.0.1')
        or ORIGIN != SITE.scheme+'://'+SITE.netloc or SITE.netloc != SITE.netloc.lower()):
    raise ValueError('Set TAKECHO_ORIGIN to an exact https origin or a local http://127.0.0.1:port')

HEADERS = [
    (b'cache-control', b'no-store'), (b'x-content-type-options', b'nosniff'),
    (b'referrer-policy', b'no-referrer'), (b'x-frame-options', b'DENY'),
    (b'permissions-policy', b'microphone=(), camera=(), geolocation=()'),
    (b'cross-origin-resource-policy', b'same-origin'),
    (b'content-security-policy', b"default-src 'none'; script-src 'self'; style-src 'self'; "
     b"connect-src 'self'; img-src 'self' data:; media-src 'self' blob:; "
     b"frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"),
]


async def send_bytes(send, status, data, mime='application/json', head=False):
    headers = HEADERS + [(b'content-type',mime.encode()),(b'content-length',str(len(data)).encode())]
    if status == 429:
        headers.append((b'retry-after',b'2'))
    await send({'type':'http.response.start','status':status,'headers':headers})
    await send({'type':'http.response.body','body':b'' if head else data})


async def error(send, status, code):
    await send_bytes(send,status,json.dumps({'error':code}).encode())


async def receive_audio(receive, length):
    body = bytearray()
    while True:
        message = await receive()
        if message['type'] == 'http.disconnect':
            raise ConnectionAbortedError()
        chunk = message.get('body',b'')
        if len(body) + len(chunk) > min(length, MAX_BYTES):
            raise AudioError('size')
        body.extend(chunk)
        if not message.get('more_body',False):
            break
    if len(body) != length:
        raise AudioError('wav')
    return body


class App:
    def __init__(self):
        self.assets = {
            '/': ((STATIC/'index.html').read_bytes(),'text/html; charset=utf-8'),
            '/app.js': ((STATIC/'app.js').read_bytes(),'text/javascript; charset=utf-8'),
            '/app.css': ((STATIC/'app.css').read_bytes(),'text/css; charset=utf-8'),
            '/mark.svg': ((STATIC/'mark.svg').read_bytes(),'image/svg+xml'),
            '/labels.json': ((HERE/'labels.json').read_bytes(),'application/json'),
        }
        for name in ('bird','beat','bell'):
            self.assets['/examples/'+name+'.wav'] = (synth(name),'audio/wav')
        self.model = Predictor()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='inference')
        self.busy = False

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return
        path, method = scope['path'], scope['method']
        headers = dict(scope['headers'])
        host = headers.get(b'host',b'').decode('latin1').lower()
        if scope.get('query_string'):
            return await error(send,400,'request')
        if path == '/healthz' and host in (LOCAL,SITE.netloc) and method=='GET':
            return await send_bytes(send,200,b'{"ready":true}')
        if host != SITE.netloc:
            return await error(send,400,'host')
        if path in self.assets and method in ('GET','HEAD'):
            return await send_bytes(send,200,*self.assets[path],head=(method=='HEAD'))
        if path != '/api/classify':
            return await error(send,404,'missing')
        if method != 'POST':
            return await error(send,405,'method')
        if (headers.get(b'origin') != ORIGIN.encode('ascii') or headers.get(b'x-takecho') != b'1'
                or headers.get(b'sec-fetch-site', b'same-origin') != b'same-origin'):
            return await error(send,403,'origin')
        if (headers.get(b'content-type') != b'audio/wav' or b'content-encoding' in headers
                or b'transfer-encoding' in headers):
            return await error(send,415,'format')
        raw = headers.get(b'content-length',b'')
        if not raw.isdigit() or len(raw)>10:
            return await error(send,411,'length')
        length = int(raw)
        if length > MAX_BYTES:
            return await error(send,413,'size')
        # WAV を何件もメモリにためないよう、混雑時は本文を読む前に再試行を案内する。
        if self.busy:
            return await error(send,429,'busy')
        self.busy = True
        try:
            async with asyncio.timeout(12):
                body = await receive_audio(receive,length)
            loop = asyncio.get_running_loop()
            scores = await loop.run_in_executor(self.pool,self.model.classify,body)
            result = json.dumps(scores,allow_nan=False,separators=(',',':')).encode()
            return await send_bytes(send,200,result)
        except AudioError as exc:
            return await error(send,422,str(exc))
        except TimeoutError:
            return await error(send,408,'timeout')
        except ConnectionAbortedError:
            return
        except Exception:
            # 壊れた入力でも、リクエストの中身や例外の詳細はログに残さない。
            return await error(send,500,'internal')
        finally:
            self.busy = False


def main():
    app = App()
    try:
        uvicorn.run(app,host='127.0.0.1',port=PORT,workers=1,http='h11',ws='none',
                    lifespan='off',access_log=False,log_level='error',server_header=False,
                    proxy_headers=False,timeout_keep_alive=4,timeout_graceful_shutdown=16,
                    limit_concurrency=24,backlog=32,h11_max_incomplete_event_size=16384)
    finally:
        app.pool.shutdown(wait=True, cancel_futures=True)


if __name__ == '__main__':
    main()
