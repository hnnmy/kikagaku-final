"""対象の録音から CED の特徴量を作る。音声そのものはキャッシュに残さない。"""
import os
for key in ['OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS']:
    os.environ[key] = '1'

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import io
import time

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
import torch

from app.ced import load
from app.features import VERSION, encode, mono32
from .data import HASHES, local, verify, subset, fingerprint


def decode(item):
    fid, audio = item
    x, sr = sf.read(io.BytesIO(audio), dtype='float32', always_2d=True)
    return fid, hashlib.sha256(audio).hexdigest(), mono32(x, sr)


def read_shard(path, chosen):
    """公式の ID と照合し、使う録音だけをデコードに回す。"""
    with pq.ParquetFile(path) as table:
        for batch in table.iter_batches(batch_size=64, columns=['name', 'audio'], use_threads=False):
            for item in batch.to_pylist():
                name = item['name']
                fid = name.split('/')[-1].split('_')[0]
                if fid in chosen and name == path.name.split('-')[0] + '_audio/' + fid + '_0.ogg':
                    yield fid, item['audio']


def atomic_npz(dest, **data):
    tmp = dest.with_suffix('.partial.npz')
    np.savez(tmp, **data)
    tmp.replace(dest)


def run(args):
    rows = subset(args.data)
    device = torch.device(args.device)
    torch.set_num_threads(3)
    if device.type == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.55)
    # CED を固定しておけば、分類器を学習し直すたびに全音源を読み直さずに済む。
    encoder = load(device)
    if any(p.requires_grad for p in encoder.parameters()) or encoder.training:
        raise RuntimeError('Encoder must be frozen')
    args.cache.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    for part in ('dev', 'eval'):
        if args.part not in (part, 'both'):
            continue
        chosen = {k:v for k,v in rows.items() if (v[0] == 'eval') == (part == 'eval')}
        out = args.cache / (part + '.npz')
        if out.exists():
            raise FileExistsError('Use a fresh feature directory')
        features, digests = {}, set()
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for name, digest in HASHES.items():
                if not name.startswith(part + '-'):
                    continue
                path = verify(local(args.data, name), digest)
                ids, clips = [], []
                for fid, h, pcm in pool.map(decode, read_shard(path, chosen)):
                    if h in digests or fid in features:
                        raise ValueError('Duplicate recording')
                    digests.add(h)
                    ids.append(fid)
                    clips.append(pcm)
                matrix = encode(encoder, clips, device, batch=args.batch)
                features.update(zip(ids, matrix))
                print(f'{part}: {len(features)}/{len(chosen)}, {time.monotonic()-start:.1f}s', flush=True)
        if features.keys() != chosen.keys():
            raise ValueError('Mirror coverage mismatch')
        # 読み込んだ順に頼らず、正解タグと同じ ID 順に行を並べる。
        atomic_npz(out, ids=np.array(list(chosen)), X=np.stack([features[k] for k in chosen]),
                   version=VERSION, split=fingerprint(chosen), digests=np.array(sorted(digests)))
        print('Saved', part, 'features', flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data', type=Path, default=Path('data'))
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--part', choices=['dev', 'eval', 'both'], default='both')
    p.add_argument('--device', choices=['cpu', 'cuda'], default='cuda' if torch.cuda.is_available() else 'cpu')
    p.add_argument('--workers', type=int, default=6)
    p.add_argument('--batch', type=int, default=64)
    run(p.parse_args())
