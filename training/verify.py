"""保存した分類器と実測結果を照合する。"""
import argparse
import json
from pathlib import Path

from app.assets import ROOT, sha

RESULTS = ROOT / 'results'
REPORTS = ('model.json', 'history.json', 'run.json', 'validation.json',
           'evaluation.json', 'per_label.json')


def verify(directory):
    metadata = json.loads((RESULTS / 'model.json').read_text(encoding='utf8'))
    expected = {'head.safetensors': metadata['head_sha256']}
    expected.update({name: sha(RESULTS / name) for name in REPORTS})
    different = []
    for name, digest in expected.items():
        actual = sha(directory / name)
        print(name, actual, 'OK' if actual == digest else 'DIFF')
        if actual != digest:
            different.append(name)
    if different:
        raise SystemExit('記録と異なるファイル　' + ', '.join(different))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    verify(parser.parse_args().directory)
