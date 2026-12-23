"""お試し用の 3 音を合成する。タグは毎回、手元の WAV と同じ流れで求める。"""
from io import BytesIO
import wave
import numpy as np

SR = 24_000
TAU = 2 * np.pi


def wav(y):
    out = BytesIO()
    with wave.open(out,'wb') as f:
        f.setparams((1, 2, SR, 0, 'NONE', ''))
        f.writeframes((y * (17500 / np.max(np.abs(y)))).round().astype('<i2').tobytes())
    return out.getvalue()


def synth(name):
    t = np.arange(3 * SR, dtype=np.float64) / SR
    y = np.zeros_like(t)
    rng = np.random.default_rng(27)
    if name == 'bell':
        for start, hz in ((.1, 830.61), (.77, 659.26)):
            s = np.maximum(t-start, 0)
            for ratio, amp in ((1,1), (2.01,.38), (2.99,.22), (4.24,.16), (6.6,.08)):
                y += amp * np.sin(TAU*s*hz*ratio) * np.exp(-s*(1.7+.75*ratio))
    elif name == 'beat':
        for step in range(12):
            s = np.maximum(t-.08-step*.24,0)
            if step % 4 in (0, 3):
                y += 1.3*np.sin(TAU*(52*s+3.4*(1-np.exp(-52*s))))*np.exp(-s*14)
            if step % 4 == 2:
                y += (.65*rng.normal(size=len(t))+.42*np.sin(TAU*186*s))*np.exp(-s*22)*(s>0)
            y += .14*np.diff(rng.normal(size=len(t)+1))*np.exp(-s*50)*(s>0)
    elif name == 'bird':
        for start, base in ((.14,2900),(.44,3200),(.96,2500),(1.13,2800),(1.85,2680),(2.2,3000)):
            s = np.clip(t-start, 0, .14)
            y += np.sin(TAU*(base*s+5200*s*s-45000*s**3))*np.sin(np.pi*s/.14)**2
    else:
        raise KeyError(name)
    return wav(y)
