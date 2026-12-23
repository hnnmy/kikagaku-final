"""CPU で録音を 1 件ずつ解析する。音声や予測の履歴は持たない。"""
import numpy as np
import torch
from . import ced
from .features import encode, mono32
from .model import ROOT, load_head
from .wav import decode, AudioError


class Predictor:
    def __init__(self):
        torch.set_num_threads(2)
        self.device = torch.device('cpu')
        self.head, self.meta = load_head(ROOT / 'weights')
        if self.meta['encoder_sha256'] != ced._SHA256:
            raise ValueError('Wrong encoder revision')
        self.encoder = ced.load(self.device)

    @torch.inference_mode()
    def classify(self, body):
        """WAV を開き、学習時と同じ前処理と CED を通して、200 タグのスコアを返す。"""
        x, rate = decode(body)
        pcm = mono32(x, rate)
        if np.max(np.abs(pcm)) < 1.e-5:
            raise AudioError('silent')
        features = encode(self.encoder, [pcm], self.device)
        # 保存しておいた平均・標準偏差での標準化は、分類器の中で行う。
        logits = self.head(torch.from_numpy(features))
        # 複数の音があってよいので、各タグに個別に sigmoid をかける。
        scores = logits.double().sigmoid()[0].numpy()
        if len(scores) != 200 or not np.isfinite(scores).all():
            raise RuntimeError('Unexpected model output')
        return dict(scores=scores.tolist(), threshold=self.meta['threshold'],
                    seconds=len(x)/rate, rate=rate, channels=x.shape[1])
