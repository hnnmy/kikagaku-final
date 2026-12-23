"""学習用の録音も、画面から受け取った WAV も、ここで同じ形にそろえる。"""
import math

import numpy as np
import torch
from scipy.signal import resample_poly
from torchaudio.functional import resample

RATE = 32_000
WIDTH = 2063
VERSION = 'mono32-f16-ced9-10s-v1'


def mono32(samples, rate):
    """入力の各行が時刻、各列がチャンネルに対応する。左右を平均してから 32 kHz にそろえる。"""
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError("Invalid audio")
    y = samples.mean(axis=1, dtype=np.float32)
    if rate != RATE:
        divisor = math.gcd(rate, RATE)
        y = resample_poly(y, RATE // divisor, rate // divisor)
    y = y.astype(np.float16)
    if not np.isfinite(y).all():
        raise ValueError("Invalid audio range")
    return y


def windows(n):
    """長い録音は最初と最後を含むように切る。例えば 12 秒なら 0〜10 秒と 2〜12 秒を使う。"""
    cap = RATE * 10
    size = min(n, cap)
    count = (n + cap - 1) // cap
    step = RATE // 4
    width = step * ((size + step - 1) // step)
    for start in np.linspace(0, n - size, count).round().astype(int):
        yield width, start, size


@torch.inference_mode()
def encode(encoder, clips, device, batch=64):
    """長さをそろえた区間をまとめて処理し、最後に録音ごとに特徴量を平均する。"""
    tasks = [(w, i, s, k) for i, clip in enumerate(clips) for w, s, k in windows(len(clip))]
    tasks.sort(key=lambda t: t[0])
    total = np.zeros((len(clips), WIDTH), np.float32)
    counts = np.zeros((len(clips), 1), np.int32)
    i = 0
    while i < len(tasks):
        width = tasks[i][0]
        end = i + 1
        while end < len(tasks) and end - i < batch and tasks[end][0] == width:
            end += 1
        group = tasks[i:end]
        data = np.empty((len(group), width), dtype=np.float16)
        for row, (_, idx, start, size) in zip(data, group):
            fragment = clips[idx][start:start+size]
            # 0.25 秒の倍数まで足りない分は、この区間の先頭から繰り返す。
            row[:] = fragment if size == width else np.resize(fragment, width)
        x = torch.from_numpy(data).to(device=device, dtype=torch.float32)
        # 学習時と同じ 32 kHz で長さをそろえてから、CED に渡す直前に 16 kHz に変換する。
        x = resample(x, RATE, 16_000)
        with torch.autocast('cuda', dtype=torch.float16, enabled=device.type == 'cuda'):
            hidden, logits = encoder(x)
            # 最終層 768 + 第9ブロック 768 + AudioSet の出力 527 = 2,063 列。
            z = torch.cat([hidden.float(), logits.float()], dim=1).cpu().numpy()
        for (_, idx, _, _), features in zip(group, z):
            total[idx] += features
            counts[idx] += 1
        i = end
    if not np.isfinite(total).all() or not (counts > 0).all():
        raise RuntimeError('Invalid feature matrix')
    return total / counts.astype(np.float32)
