"""手元で学習した分類器、または検証済みの分類器をアプリで使えるようにする。"""
import argparse
import json
from pathlib import Path
import shutil

from app.assets import CED_FILE, CED_SHA256, ROOT, sha
from app.model import load_head


def install(head, run):
    reference = ROOT / 'results' / 'model.json'
    if run is not None:
        # 別の環境で再学習すると、選ばれたエポックやしきい値が変わる場合がある。
        head = run / 'head.safetensors'
        metadata = run / 'model.json'
        _, info = load_head(run)
        if info['encoder_sha256'] != CED_SHA256:
            raise ValueError('学習時のエンコーダーが違います。')
    else:
        # 既存の重みを受け取る場合は、記録された実行結果との一致を必須にする。
        metadata = reference
        info = json.loads(reference.read_text(encoding='utf8'))
        if sha(head) != info['head_sha256']:
            raise ValueError('記録された分類器と一致しません。')

    if not CED_FILE.exists() or sha(CED_FILE) != CED_SHA256:
        raise ValueError('先に python -m training.data encoder を実行してください。')
    destination = ROOT / 'weights'
    pairs = [(head, destination / 'head.safetensors'), (metadata, destination / 'model.json')]
    for source, target in pairs:
        if target.exists() and sha(target) != sha(source):
            raise FileExistsError('別のモデルがあるため、上書きしません。')
    for source, target in pairs:
        if not target.exists():
            shutil.copyfile(source, target)
    load_head(destination)
    print('分類器の準備ができました。', info['head_sha256'])
    if sha(metadata) != sha(reference):
        print('再学習したモデルの評価値は、今回の実行先の evaluation.json を参照してください。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--run', type=Path, help='手元で学習した結果のディレクトリ')
    group.add_argument('--head', type=Path, help='検証用に受け取った head.safetensors')
    args = parser.parse_args()
    install(args.head, args.run)
