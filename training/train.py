"""train で分類器を学習し、val で重みとしきい値を選んでから、eval で性能を確かめる。"""
import argparse
import importlib.metadata
import json
import math
from pathlib import Path
import platform
import random

import numpy as np
import torch
from torch.nn import functional as F
from safetensors.torch import save_file

from app.ced import _SHA256
from app.features import VERSION, WIDTH
from app.model import Head, LABELS, LABEL_PATH, sha, load_head
from .data import subset, summary, fingerprint, CHECKS
from .scores import fast_ap, metrics

SEED, BATCH, MAX_EPOCHS, PATIENCE = 137, 512, 75, 12


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+'\n',
                    encoding='utf8', newline='\n')


def read_cache(cache, rows, part):
    """特徴量の ID 順と分割を確認し、同じ順に正解を並べる。"""
    r = {k:v for k,v in rows.items() if (v[0] == 'eval') == (part == 'eval')}
    with np.load(cache / (part + '.npz'), allow_pickle=False) as f:
        ids = list(f['ids'])
        x = f['X']
        digests = set(f['digests'])
        if (ids != list(r) or str(f['split']) != fingerprint(r)
                or str(f['version']) != VERSION or x.shape != (len(r), WIDTH)
                or len(digests) != len(r) or not np.isfinite(x).all()):
            raise ValueError('Bad features or split identity')
    idx = {lab['label']: i for i,lab in enumerate(LABELS)}
    # 鳥と水音が一緒なら、正解の行には 1 が二つ立つ。
    y = np.zeros((len(ids), len(idx)), dtype=np.uint8)
    for i,key in enumerate(ids):
        for label in r[key][1].split(','):
            y[i, idx[label]] = 1
    if not y.any(1).all() or not y.any(0).all():
        raise ValueError('Missing labels')
    mask = np.array([r[k][0] == 'train' for k in ids])
    return x, y, mask, digests


@torch.inference_mode()
def logits(net, values):
    result = torch.cat([net(x) for x in values.split(1024)]).cpu().numpy()
    if not np.isfinite(result).all():
        raise RuntimeError('Non-finite logits')
    return result


def probabilities(raw):
    return 1. / (1. + np.exp(-raw.astype(np.float64)))


def fit(x, y, mask, device):
    torch.manual_seed(SEED)
    random.seed(SEED)
    rng = np.random.default_rng(SEED)
    # dev のうち mask が True の行を学習に、残りを検証に使う。
    X = torch.from_numpy(x[mask]).to(device)
    V = torch.from_numpy(x[~mask]).to(device)
    Y = torch.from_numpy(y[mask].astype('float32')).to(device)
    truth = y[~mask]
    net = Head().to(device)
    with torch.no_grad():
        # 検証用の分布を先に見ないよう、平均と標準偏差は学習用の X だけで計算する。
        sd, mu = torch.std_mean(X, dim=0)
        net.sd.copy_(sd.clamp_min(1e-5))
        net.mu.copy_(mu)
        # まれな音もあるので、各タグの出現率を出力の初期値に使う。
        net.net[-1].bias.copy_(torch.logit(Y.mean(0).clamp(.0005,.95)))
        X = torch.cat([net.features(b) for b in X.split(2048)])
    optimizer = torch.optim.AdamW(net.parameters(), lr=.0015, weight_decay=.05, fused=device.type=='cuda')
    history = []
    best, best_epoch = -1, 0
    for epoch in range(1, MAX_EPOCHS+1):
        net.train()
        lr = .0015*(.1+.9*math.cos((epoch-1)*math.pi/(2*MAX_EPOCHS))**2)
        optimizer.param_groups[0]['lr'] = lr
        running = torch.zeros((), device=device)
        for ii in torch.randperm(len(X),device=device).split(BATCH):
            xb, yb = X[ii], Y[ii]
            # Mixup で特徴量を 7 対 3 で混ぜたら、正解ラベルも同じ 7 対 3 で混ぜる。
            if rng.random() < .7:
                rate = rng.beta(.35, .35)
                xb = xb.lerp(xb.roll(1,0), rate)
                yb = yb.lerp(yb.roll(1,0), rate)
            optimizer.zero_grad(set_to_none=True)
            # 1 件に複数の正解がある。200 択にせず、タグごとに「あるか」を学習する。
            loss = F.binary_cross_entropy_with_logits(net.classify(xb), yb)
            loss.backward()
            optimizer.step()
            running += loss.detach()*len(ii)
        net.eval()
        pred = logits(net, V)
        ap = float(fast_ap(truth, pred).mean())
        history.append(dict(epoch=epoch, train_loss=running.item()/len(X), val_map=ap))
        print(f'epoch {epoch:2d}  val mAP {ap:.6f}', flush=True)
        # ここでは順位を見る。検証 mAP が同じなら先のエポックを残す。
        if ap > best:
            best, best_epoch = ap, epoch
            state = {k: v.detach().cpu().contiguous().clone() for k,v in net.state_dict().items()}
            frozen_pred = pred
        if epoch-best_epoch >= PATIENCE:
            break
    return state, frozen_pred, best_epoch, history


def run(args):
    torch.set_num_threads(4)
    device = torch.device(args.device)
    if device.type == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.50)
        torch.backends.cuda.matmul.allow_tf32 = True
    rows = subset(args.data)
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    x, y, mask, dev_hashes = read_cache(args.cache, rows, 'dev')
    state, frozen, epoch, history = fit(x, y, mask, device)
    path = out / 'head.safetensors'
    save_file(state, str(path))
    # 採用した回の検証スコアで、全タグに共通のしきい値を一つ選ぶ。
    validation, _ = metrics(y[~mask], probabilities(frozen))
    threshold = validation['threshold']
    model = dict(features=VERSION, head_sha256=sha(path), encoder_sha256=_SHA256,
                 labels_sha256=sha(LABEL_PATH), threshold=threshold, seed=SEED,
                 selection='maximum validation mAP, first epoch on ties',
                 threshold_selection='maximum validation micro-F1, highest threshold on ties',
                 best_epoch=epoch)
    write(out/'model.json', model)
    write(out/'history.json', history)
    write(out/'validation.json', validation)
    ref, saved = load_head(out)
    ref.to(device)
    replay = logits(ref, torch.from_numpy(x[~mask]).to(device))
    np.testing.assert_allclose(frozen, replay, rtol=1e-5, atol=5e-5)
    print('Frozen model replay OK', model['head_sha256'], flush=True)
    # 保存した重みで検証結果を再現できたことを確かめてから、eval の特徴量を読み込む。
    xe, ye, _, eval_hashes = read_cache(args.cache, rows, 'eval')
    if dev_hashes & eval_hashes:
        raise ValueError('Duplicate audio across dev/eval')
    eval_scores = probabilities(logits(ref, torch.from_numpy(xe).to(device)))
    metrics_eval, ap = metrics(ye, eval_scores, t=saved['threshold'])
    pred = eval_scores >= threshold
    metrics_eval.update(true_positives=int((pred & (ye==1)).sum()), positives=int(ye.sum()),
                        false_positives=int((pred & (ye==0)).sum()), missed=int((~pred & (ye==1)).sum()))
    write(out/'evaluation.json', metrics_eval)
    write(out/'per_label.json', [dict(label=r['label'], support=int(ye[:,i].sum()), ap=float(ap[i]))
                                 for i,r in enumerate(LABELS)])
    packages = ['torch','torchaudio','safetensors','pyarrow','scikit-learn','numpy','scipy','soundfile']
    write(out/'run.json', dict(python=platform.python_version(), platform=platform.system(),
           versions={k:importlib.metadata.version(k) for k in packages}, device=device.type,
           gpu=torch.cuda.get_device_name(0) if device.type=='cuda' else None,
           splits=summary(rows), source_checksums_sha256=sha(CHECKS),
           dev_eval_byte_duplicates=0, encoder_frozen=True, class_count=200, train_seed=SEED,
           max_epochs=MAX_EPOCHS, patience=PATIENCE, batch=BATCH, hidden=1024,
           optimization='AdamW + BCEWithLogits, cosine decay, mixup',
           training_only_statistics=True, classifier_parameters=sum(p.numel() for p in ref.parameters()),
           previous_experiments_used_eval=True, eval_used_for_this_selection=False))
    for name, result in [('val',validation),('eval',metrics_eval)]:
        print(name, 'mAP', result['macro_ap'], 'micro F1', result['micro_f1'],
              'precision@10', result['mean_precision_at_10'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data', type=Path, default=Path('data'))
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--device', choices=['cpu','cuda'], default='cuda' if torch.cuda.is_available() else 'cpu')
    run(p.parse_args())
