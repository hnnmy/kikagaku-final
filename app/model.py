"""CED が取り出した特徴量から、FSD50K の 200 タグを判定する。"""
import json

import torch
from torch import nn
from safetensors.torch import load_file

from .assets import ROOT, LABEL_PATH, LABELS, sha


class Head(nn.Module):
    def __init__(self):
        super().__init__()
        # 平均と標準偏差も重みと一緒に保存する。新しい録音で取り直さない。
        self.register_buffer('mu', torch.zeros(2063))
        self.register_buffer('sd', torch.ones(2063))
        self.register_buffer('indices', torch.tensor([r['audio_index'] for r in LABELS]))
        self.strength = nn.Parameter(torch.ones(200) * .6)
        self.net = nn.Sequential(
            nn.Dropout(.30), nn.Linear(2063, 1024, bias=False),
            nn.BatchNorm1d(1024), nn.GELU(), nn.Dropout(.40), nn.Linear(1024, 200))

    def features(self, x):
        norm = ((x - self.mu) / self.sd).clamp(-8, 8)
        # AudioSet の出力は末尾 527 列にある。対応する 192 タグについて、同じ音を表す列を取り出す。
        # 対応がない 8 タグ（-1）は、次の行で 0 を掛ける。
        matched = norm[:, 1536:][:, self.indices.clamp_min(0)]
        return torch.cat([norm, matched * (self.indices >= 0).float()], dim=1)

    def classify(self, z):
        """分類器の出力に、対応する AudioSet の値を足す。どの程度加えるかを決める係数も、タグごとに学習する。"""
        return self.net(z[:, :-200]) + z[:, -200:] * self.strength

    def forward(self, x):
        return self.classify(self.features(x))


def load_head(directory):
    """列の意味がずれないよう、重みだけでなく特徴量の版とラベル順も確認する。"""
    from .features import VERSION
    meta = json.loads((directory / 'model.json').read_text(encoding='utf8'))
    path = directory / 'head.safetensors'
    if (meta['head_sha256'] != sha(path) or meta['labels_sha256'] != sha(LABEL_PATH)
            or meta['features'] != VERSION or not 0 < meta['threshold'] < 1):
        raise ValueError('Model, feature or label mismatch')
    model = Head()
    model.load_state_dict(load_file(str(path)), strict=True)
    if model.indices.tolist() != [r['audio_index'] for r in LABELS]:
        raise ValueError('Label order mismatch')
    return model.eval().requires_grad_(False), meta
