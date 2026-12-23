"""FSD50K の公式分割を保ったまま、使う音源を選ぶ。"""
import argparse
import csv
import hashlib
import io
import json
import shutil
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

from app.assets import LABELS, ROOT, CED_FILE, CED_SHA256, sha

CHECKS = Path(__file__).with_name('checksums.json')
HASHES = json.loads(CHECKS.read_text(encoding='utf8'))
ZENODO = 'https://zenodo.org/records/4060432/files/'
REV = '8c3eabe48487ba60c1e0f3c9845c6b09b69bc642'
MIRROR = 'https://huggingface.co/datasets/philgzl/fsd50k/resolve/' + REV + '/data/'
CED = 'https://huggingface.co/mispeech/ced-base/resolve/db3e14a8db4c21b56b165261c39649741a900e7f/model.safetensors'
ALLOWED = {'http://creativecommons.org/publicdomain/zero/1.0/': 'CC0',
           'http://creativecommons.org/licenses/by/3.0/': 'CC BY 3.0'}
# 出典とプライバシーを確認した際に除外した録音は、ID だけを記す。
EXCLUDE = set('66011 211966 211967 54390 54395 54399 54398 178355 168117 384004 384009 87466 126504 339518 86568 31490 42262 31491 31489'.split())
EXPECTED = {'train': 31559, 'val': 3405, 'eval': 8398}


def local(data, name):
    return data / ('metadata' if name.endswith('.zip') else 'raw/fsd50k-mirror/data') / name


def verify(path, digest):
    if sha(path) != digest:
        raise ValueError('Checksum mismatch for ' + path.name)
    return path


def get(path, url, digest):
    """同名でも中身が違うと困るので、手元のファイルも照合する。"""
    if path.exists():
        return verify(path, digest)
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(path.suffix + '.part')
    with urllib.request.urlopen(url, timeout=180) as response, tmp.open('wb') as f:
        shutil.copyfileobj(response, f, length=1024*1024)
    verify(tmp, digest).replace(path)
    print('Verified', path.name, flush=True)


def subset(data):
    """録音 ID ごとに、公式の分割・正解タグ・利用条件をまとめる。"""
    files = [verify(local(data, k), v) for k, v in HASHES.items() if k.endswith('.zip')]
    gt, meta = sorted(files)
    rows = {}
    with zipfile.ZipFile(gt) as z, zipfile.ZipFile(meta) as m:
        with io.TextIOWrapper(z.open('FSD50K.ground_truth/vocabulary.csv'), encoding='utf8') as f:
            vocab = list(csv.reader(f))
        # 同じ列番号が学習時と画面で同じ音を指すように、公式のタグの並びと照合する。
        if [r[1] for r in vocab] != [r['label'] for r in LABELS]:
            raise ValueError('Vocabulary mismatch')
        for part in ('dev', 'eval'):
            info = json.loads(m.read('FSD50K.metadata/' + part + '_clips_info_FSD50K.json'))
            with io.TextIOWrapper(z.open('FSD50K.ground_truth/' + part + '.csv'), encoding='utf8') as f:
                for r in csv.DictReader(f):
                    key = r['fname']
                    # 配布元が同じでも、利用条件は録音ごとに違う。条件が不明なものも使わない。
                    license_name = ALLOWED.get(info[key]['license'])
                    if not license_name or key in EXCLUDE:
                        continue
                    if key in rows:
                        raise ValueError('Repeated clip ID')
                    # dev では split 列で train と val を区別する。別ファイルの eval にはこの列がない。
                    rows[key] = [r.get('split', 'eval'), r['labels'], license_name]
    rows = dict(sorted(rows.items()))
    if Counter(r[0] for r in rows.values()) != EXPECTED:
        raise ValueError('Unexpected filtered split')
    return rows


def fingerprint(rows):
    """件数が同じでも、ID や正解タグが入れ替われば値が変わる。"""
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def summary(rows):
    out = {}
    for split in EXPECTED:
        subset_rows = {k: v for k, v in rows.items() if v[0] == split}
        out[split] = dict(clips=len(subset_rows),
                          licenses=dict(Counter(v[2] for v in subset_rows.values())),
                          labels=len({t for v in subset_rows.values() for t in v[1].split(',')}),
                          sha256=fingerprint(subset_rows))
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['encoder', 'fetch', 'check'])
    p.add_argument('--data', type=Path, default=ROOT/'data')
    args = p.parse_args()
    if args.mode in ('encoder', 'fetch'):
        get(CED_FILE, CED, CED_SHA256)
        if args.mode == 'encoder':
            print('CED checkpoint verified')
            raise SystemExit(0)
    for name, digest in HASHES.items():
        path = local(args.data, name)
        if args.mode == 'fetch':
            get(path, (ZENODO if name.endswith('.zip') else MIRROR) + name, digest)
        else:
            verify(path, digest)
    print(json.dumps(summary(subset(args.data)), indent=2))
