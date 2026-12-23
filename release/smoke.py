"""手元のサーバーが起動し、新しい音を解析できるところまで確かめる。"""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent


def check(origin, port):
    site = urlsplit(origin)
    if not site.hostname or site.path or site.username or site.password:
        raise ValueError('Use the exact configured origin with no trailing slash')
    def call(path,body=None):
        conn = http.client.HTTPConnection('127.0.0.1',port,timeout=20)
        try:
            headers={'Host': site.netloc, 'Origin':origin, 'X-Takecho':'1','Content-Type':'audio/wav'}
            conn.request('POST' if body is not None else 'GET',path,body=body,headers=headers)
            r=conn.getresponse()
            data=r.read()
            if r.status!=200 or r.getheader('Set-Cookie') or 'no-store' not in r.getheader('Cache-Control',''):
                raise RuntimeError(f'Unexpected status or response policy for {path}, HTTP {r.status}')
            return data
        finally:
            conn.close()
    if 'テイク帳'.encode() not in call('/'):
        raise ValueError('Unexpected homepage')
    labels=json.loads(call('/labels.json'))
    model=json.loads((ROOT/'weights/model.json').read_text(encoding='utf8'))
    with (ROOT/'weights/head.safetensors').open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=model['head_sha256']:
            raise ValueError('Head checksum mismatch')
    for demo, tag in [('bird','Bird'),('beat','Drum_kit')]:
        wav=call('/examples/'+demo+'.wav')
        info=json.loads(call('/api/classify',wav))
        scores=info['scores']
        top=sorted(range(len(scores)),key=lambda i:-scores[i])[:5]
        if (len(scores)!=200 or tag not in [labels[i]['label'] for i in top]
                or model['threshold']!=info['threshold'] or info['seconds']!=3.0):
            raise ValueError('Unexpected inference response for '+demo)
        print(demo,'OK',[(labels[i]['ja'],round(scores[i],3)) for i in top])
    print('Head SHA-256',model['head_sha256'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--origin',default='http://127.0.0.1:8765')
    p.add_argument('--port',type=int,choices=[8765,8865],default=8765)
    a=p.parse_args()
    check(a.origin,a.port)
