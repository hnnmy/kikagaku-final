"""AudioSet で事前学習した CED の重みを固定して使う。出典は docs/SOURCES.md にまとめた。"""

import hashlib

import torch
from safetensors.torch import load_file
from torch import Tensor, nn
from torch.nn import functional as F
from torchaudio.transforms import AmplitudeToDB, MelSpectrogram

from .assets import CED_FILE as _WEIGHTS, CED_SHA256 as _SHA256


class _Mel(nn.Module):
    def __init__(self):
        super().__init__()
        self.mel = MelSpectrogram(
            sample_rate=16000, n_fft=512, win_length=512, hop_length=160,
            n_mels=64, f_min=0, f_max=8000, center=True, power=2.0,
        )
        self.db = AmplitudeToDB(stype="power", top_db=120)

    def forward(self, audio: Tensor) -> Tensor:
        if audio.ndim != 2 or not audio.is_floating_point() or not 1 <= audio.size(1) <= 160000:
            raise ValueError("Expected float [batch, samples] with 1 to 160000 samples at 16 kHz")
        with torch.autocast(device_type=audio.device.type, enabled=False):
            audio = audio.float()
            # 最初のパッチに 16 フレーム必要なので、短すぎる場合だけ 15 ホップ分まで埋める。
            if audio.size(1) < 2400:
                audio = F.pad(audio, (0, 2400 - audio.size(1)))
            # チャンネルの軸を足して、音量の下限を録音ごとに決める。
            return self.db(self.mel(audio[:, None]))


class _Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.norm1 = nn.LayerNorm(768, eps=1e-6)
        self.qkv = nn.Linear(768, 2304)
        self.proj = nn.Linear(768, 768)
        self.norm2 = nn.LayerNorm(768, eps=1e-6)
        self.fc1 = nn.Linear(768, 3072)
        self.fc2 = nn.Linear(3072, 768)

    def forward(self, x: Tensor) -> Tensor:
        packed = self.qkv(self.norm1(x)).unflatten(-1, (3, 12, 64))
        q, k, v = packed.permute(2, 0, 3, 1, 4).unbind(0)
        attended = F.scaled_dot_product_attention(q, k, v)
        x = x + self.proj(attended.transpose(1, 2).flatten(2))
        return x + self.fc2(F.gelu(self.fc1(self.norm2(x))))


class _CEDBase(nn.Module):
    def __init__(self, intermediate_layer: int | None):
        super().__init__()
        self.intermediate_layer = intermediate_layer
        self.init_bn = nn.BatchNorm2d(64, momentum=0.01)
        self.patch = nn.Conv2d(1, 768, kernel_size=16, stride=16)
        self.time_pos_embed = nn.Parameter(torch.empty(1, 768, 1, 63))
        self.freq_pos_embed = nn.Parameter(torch.empty(1, 768, 4, 1))
        self.blocks = nn.ModuleList(_Block() for _ in range(12))
        self.norm = nn.LayerNorm(768, eps=1e-6)
        # 元の CED に合わせて、出力側だけ LayerNorm の eps が違う。
        self.outputlayer = nn.Sequential(nn.LayerNorm(768, eps=1e-5), nn.Linear(768, 527))

    def forward(self, mel: Tensor) -> tuple[Tensor, Tensor]:
        normalized = self.init_bn(mel.transpose(1, 2)).transpose(1, 2)
        patches = self.patch(normalized)
        patches = patches + self.time_pos_embed[..., :patches.size(-1)] + self.freq_pos_embed
        x = patches.flatten(2).transpose(1, 2)
        extra = None
        for i, block in enumerate(self.blocks, start=1):
            x = block(x)
            # 最終ブロックの特徴と一緒に使うので、途中の特徴も取っておく。
            if i == self.intermediate_layer:
                extra = F.layer_norm(x, (768,), eps=1e-6).mean(dim=1)
        pooled = self.norm(x).mean(dim=1)
        features = pooled if extra is None else torch.cat((pooled, extra), dim=1)
        return features, self.outputlayer(pooled)


def load(device: torch.device | str, *, intermediate_layer: int | None = 9) -> nn.Module:
    """16 kHz の波形から、特徴量と AudioSet の 527 個の出力を返す。

    通常は最終ブロックと第 9 ブロックから 768 個ずつ取り出す。None を指定すると、最終ブロックだけを使う。
    """
    if intermediate_layer is not None and intermediate_layer not in range(1, 12):
        raise ValueError("intermediate_layer must be a block number from 1 to 11")
    with _WEIGHTS.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != _SHA256:
            raise ValueError(f"Unexpected CED checkpoint SHA-256 at {_WEIGHTS}")
    with torch.device("meta"):
        model = _CEDBase(intermediate_layer)
    state = {}
    for name, tensor in load_file(str(_WEIGHTS)).items():
        name = name.removeprefix("encoder.").replace("patch_embed.proj.", "patch.")
        state[name.replace(".attn.", ".").replace(".mlp.", ".")] = tensor
    model.load_state_dict(state, strict=True, assign=True)
    # 重みを更新せず、BatchNorm も保存済みの統計量で動かす。
    return nn.Sequential(_Mel(), model).requires_grad_(False).eval().to(device)
