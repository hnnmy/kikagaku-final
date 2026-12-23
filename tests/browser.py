"""新しい Chrome のセッションで、手元の画面から WAV を選んで試す。"""
import argparse
import hashlib
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from .fixtures import create, MARK, signal


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(folder, channel, proxy=False):
    url = 'http://127.0.0.1:8865' if proxy else 'http://127.0.0.1:8765'
    files = folder/'fixtures'
    items = create(files)
    errors, trace = [], []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=channel,headless=True)
        def open_page(width,height):
            context = browser.new_context(viewport={'width':width,'height':height},
                                          locale='ja-JP',service_workers='block')
            context.route('**/*',lambda route: route.continue_() if route.request.url.startswith(url+'/')
                          else route.abort())
            page = context.new_page()
            page.on('pageerror',lambda err:errors.append(str(err)))
            page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' and
                    'status of 422' not in msg.text and 'status of 429' not in msg.text else None)
            page.goto(url+'/',wait_until='networkidle')
            expect(page.get_by_role('heading',name='音から、タグを見つける。')).to_be_visible()
            return context,page
        def shot(page,key):
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=folder/(key+'.png'),full_page=True,animations='disabled')
        def click_file(page,file):
            with page.expect_file_chooser() as dialog:
                page.locator('#choose').click()
            dialog.value.set_files(files/file)
        def check_response(page, action, name, expected=None):
            with page.expect_response(lambda r:r.url==url+'/api/classify') as info:
                action()
            reply=info.value
            req=reply.request
            payload=req.post_data_buffer
            assert reply.status==200, (reply.status,reply.text())
            assert req.method=='POST' and req.headers['content-type']=='audio/wav'
            # テスト用に入れたメモとファイル名が、送信する音声に残っていないか調べる。
            assert MARK not in payload and 'cookie' not in req.headers
            assert name.encode() not in payload and not any(name in v for v in req.headers.values())
            if expected is not None:
                assert payload==expected
            assert 'no-store' in reply.headers['cache-control'] and 'set-cookie' not in reply.headers
            values=reply.json()['scores']
            assert len(values)==200 and all(0<=s<=1 for s in values)
            expect(page.locator('#current')).to_have_text(name)
            expect(page.locator('#ranking li')).to_have_count(5)
            top=page.locator('#ranking .tag').all_text_contents()
            data=page.locator('#ranking .score').all_text_contents()
            assert abs(float(data[0])-max(values))<.00051
            trace.append(dict(file=name,post_bytes=len(payload),sha256=digest(payload),
                              response_status=reply.status,top=top,scores=data))
            return values
        c,p=open_page(1440,940)
        print('Browser',browser.version, flush=True)
        shot(p,'desktop-start')
        p.locator('#how').click()
        expect(p.locator('#guide')).to_be_visible()
        p.keyboard.press('Escape')
        p.locator('#about').click()
        expect(p.locator('#modeltext')).to_be_visible()
        p.locator('#dismiss').click()
        first=check_response(p,lambda:click_file(p,'novel_trill.wav'),'novel_trill.wav',signal())
        assert len(items['novel_trill.wav'])>len(signal())
        shot(p,'desktop-upload')
        p.locator('#toggle').click()
        expect(p.locator('#toggle')).to_have_attribute('aria-label','一時停止')
        p.locator('#toggle').click()
        expect(p.locator('#toggle')).to_have_attribute('aria-label','再生')
        second=check_response(p,lambda:click_file(p,'new_pluck.wav'),'new_pluck.wav',items['new_pluck.wav'])
        assert max(abs(a-b) for a,b in zip(first,second))>.05
        # もう一つのブラウザー環境に、先のタブの録音が見えていないかも確かめる。
        c2,p2=open_page(390,844)
        expect(p2.locator('#library')).to_be_hidden()
        assert 'novel_trill' not in p2.locator('body').inner_text()
        shot(p2,'mobile-start')
        for page,example,name in [(p,'bird','鳥のさえずり'),(p,'beat','ドラムビート'),(p2,'bell','チャイム')]:
            check_response(page,lambda:page.locator('[data-sound='+example+']').click(),name)
        expect(p2.locator('#count')).to_have_text('1')
        expect(p.locator('#count')).to_have_text('4')
        shot(p,'desktop-results')
        shot(p2,'mobile-results')
        p.locator('#query').fill('鳥')
        expect(p.locator('#current')).to_have_text('鳥のさえずり')
        shot(p,'desktop-search')
        p.locator('#query').fill('drum')
        expect(p.locator('#current')).to_have_text('ドラムビート')
        p.locator('#query').fill('xyznohit')
        expect(p.locator('#empty')).to_be_visible()
        expect(p.locator('#detail')).to_be_hidden()
        p.locator('#query').fill('trill')
        expect(p.locator('#current')).to_have_text('novel_trill.wav')
        p.locator('#remove').click()
        expect(p.locator('#count')).to_have_text('3')
        for file,message in [('too_long.wav','10秒以内'),('not_audio.wav','WAVを読み取れません'),
                             ('silent.wav','音が聞き取れません')]:
            click_file(p,file)
            expect(p.locator('#notice')).to_contain_text(message)
        shot(p,'desktop-error')
        expect(p.locator('#count')).to_have_text('3')
        p.locator('#clear').click()
        expect(p.locator('#library')).to_be_hidden()
        assert p.locator('#list button').count()==0
        expect(p2.locator('#count')).to_have_text('1')
        p2.reload(wait_until='networkidle')
        expect(p2.locator('#library')).to_be_hidden()
        for width in (320,375,414,740,768,1024,1280):
            p2.set_viewport_size(dict(width=width,height=820))
            assert p2.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
        for page in [p,p2]:
            assert page.evaluate('localStorage.length + sessionStorage.length')==0
            assert not page.context.cookies()
        assert not errors, errors
        evidence=dict(chrome=browser.version,checked='file chooser, audio playback, samples, tag and name search, remove, clear, reload, session isolation, metadata removal, invalid audio, layout',requests=trace,
                      metadata_removed=True,separate_contexts=True,storage_entries=0,errors=errors)
        (folder/'browser.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
        print(json.dumps(evidence,ensure_ascii=False), flush=True)
        c.close()
        c2.close()
        browser.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--channel',default='chrome')
    p.add_argument('--proxy', action='store_true', help='ローカルの Nginx を経由する')
    args=p.parse_args()
    run(args.out,args.channel,args.proxy)
