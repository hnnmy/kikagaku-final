"""ローカルのサーバーで、入力の上限や同時に送った場合の応答を試す。"""
import argparse
import concurrent.futures
import hashlib
import http.client
import json
from pathlib import Path
import statistics
import threading
import time
from .fixtures import signal, with_metadata

HOST = '127.0.0.1'
ORIGIN = 'http://127.0.0.1:8865'
MAX = 5*1024*1024
API = '/api/classify'


def call(body=None, port=8765, path=API, headers=None, method=None):
    conn = http.client.HTTPConnection(HOST,port,timeout=20)
    h = {'Host':'127.0.0.1:8865','Origin':ORIGIN,'Content-Type':'audio/wav',
         'X-Takecho':'1','Sec-Fetch-Site':'same-origin'}
    if headers:
        h.update(headers)
    start = time.perf_counter()
    try:
        conn.request(method or ('GET' if body is None else 'POST'), path, body=body, headers=h)
        res = conn.getresponse()
        data = res.read()
        return res.status, dict((k.lower(),v) for k,v in res.getheaders()), data, time.perf_counter()-start
    finally:
        conn.close()


def too_large(port):
    # 上限を 1 バイト超えるサイズだけを知らせて、本文を送る前に拒否されるか確認する。
    conn=http.client.HTTPConnection(HOST,port,timeout=5)
    try:
        conn.request('POST',API,headers={'Host':'127.0.0.1:8865','Origin':ORIGIN,
            'Content-Type':'audio/wav','X-Takecho':'1','Content-Length':str(MAX+1)})
        return conn.getresponse().status
    finally:
        conn.close()


def main(out):
    results={}
    a=signal()
    ten=signal(rate=16000,seconds=10,stereo=False)
    large=with_metadata(a,MAX)
    for name, body, status, kwargs in [
            ('valid',a,200,{}),('10_seconds',ten,200,{'port':8865}),
            ('5_MiB',large,200,{'port':8865}),
            ('too_long',signal(rate=8000,seconds=10,extra=1),422,{}),
            ('too_short',signal(rate=16000,seconds=.05),422,{}),
            ('invalid_wav',b'not audio',422,{}),
            ('silent',signal(style='silence'),422,{}),
            ('bad_type',a,415,{'headers':{'Content-Type':'text/plain'}}),
            ('origin',a,403,{'headers':{'Origin':'https://invalid.example'}}),
            ('missing_header',a,403,{'headers':{'X-Takecho':'0'}}),
            ('cross_site',a,403,{'headers':{'Sec-Fetch-Site':'cross-site'}}),
            ('unknown_host',None,400,{'path':'/','headers':{'Host':'unrelated.example'}}),
            ('no_query',None,400,{'path':'/?sample=1'}),
            ('wrong_method',None,405,{}),('no_weight_route',None,404,{'path':'/weights/head.safetensors'}),
            ('health_is_private',None,404,{'path':'/healthz','port':8865}),
            ('home',None,200,{'path':'/','port':8865})]:
        actual, headers, raw, sec = call(body,**kwargs)
        assert status==actual,(name,status,actual,raw[:100])
        assert 'set-cookie' not in headers
        if name!='health_is_private':
            assert 'no-store' in headers['cache-control']
            assert "frame-ancestors 'none'" in headers['content-security-policy']
            assert 'access-control-allow-origin' not in headers
        result = {'status':actual}
        if actual==200 and body:
            scores=json.loads(raw)['scores']
            assert len(scores)==200 and all(0<=v<=1 for v in scores)
            result.update(seconds=round(sec,4),top_idx=scores.index(max(scores)),top_score=round(max(scores),6))
            if name=='valid':
                first=scores
            elif name=='5_MiB':
                assert scores==first
        results[name]=result
    for port in (8765,8865):
        code = too_large(port)
        assert code==413,(port,code)
        results['oversize_'+str(port)]={'status':code}
    barrier=threading.Barrier(2)
    def request(_):
        barrier.wait(timeout=6)
        return call(ten)[0]
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        codes=sorted(pool.map(request,range(2)))
    assert codes==[200,429],codes
    results['simultaneous']=codes
    timing=[]
    for _ in range(8):
        status,_,raw,sec=call(ten)
        assert status==200
        timing.append(sec)
    results['10s_warm_seconds']={'n':len(timing),'median':round(statistics.median(timing),4),'max':round(max(timing),4)}
    code,_,raw,_=call(a)
    assert code==200 and json.loads(raw)['scores']==first
    results['post_error_recovery']=True
    results['input_hash']=hashlib.sha256(a).hexdigest()
    results['model_sha256']=json.loads(Path('weights/model.json').read_text())['head_sha256']
    print(json.dumps(results,indent=2))
    out.write_text(json.dumps(results,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path, required=True)
    main(p.parse_args().out)
