"""届いた WAV をメモリ上で読む。サイズや長さはサーバーでも確認する。"""
import struct
import numpy as np

MAX_BYTES = 5 * 1024 * 1024
RATES = (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000, 88200, 96000, 176400, 192000)


class AudioError(ValueError):
    """ここで返した理由を画面側で日本語の案内に直す。"""


def decode(raw):
    if len(raw) > MAX_BYTES:
        raise AudioError('size')
    if (len(raw) < 44 or raw[:4] != b'RIFF' or raw[8:12] != b'WAVE'
            or struct.unpack_from('<I', raw, 4)[0] != len(raw)-8):
        raise AudioError('wav')
    pos, chunks = 12, 0
    fmt = data = None
    while pos < len(raw):
        chunks += 1
        if pos+8 > len(raw) or chunks > 128:
            raise AudioError('wav')
        name, size = struct.unpack_from('<4sI', raw, pos)
        pos += 8
        end = pos+size
        if end > len(raw):
            raise AudioError('wav')
        if name == b'fmt ':
            if fmt is not None or not 16 <= size <= 64:
                raise AudioError('wav')
            fmt = raw[pos:end]
        elif name == b'data':
            if data is not None or fmt is None or not size:
                raise AudioError('wav')
            data = memoryview(raw)[pos:end]
        pos = end + (size & 1 if end < len(raw) else 0)
    if fmt is None or data is None:
        raise AudioError('wav')
    kind, channels, rate, byte_rate, stride, bits = struct.unpack_from('<HHIIHH', fmt)
    if kind == 65534:
        if (len(fmt) != 40 or struct.unpack_from('<H', fmt, 16)[0] < 22
                or fmt[26:] != bytes.fromhex('000000001000800000aa00389b71')):
            raise AudioError('format')
        kind = struct.unpack_from('<H', fmt, 24)[0]
    if (channels not in (1, 2) or rate not in RATES or bits not in (8,16,24,32)
            or kind not in (1,3) or (kind == 3 and bits != 32)):
        raise AudioError('format')
    if stride != channels * (bits//8) or byte_rate != rate*stride or len(data) % stride:
        raise AudioError('wav')
    n = len(data)//stride
    if n > rate*10:
        raise AudioError('duration')
    if n*10 < rate:
        raise AudioError('short')
    if kind == 3:
        x = np.frombuffer(data, '<f4')
        if not np.isfinite(x).all() or np.abs(x).max() > 1.0:
            raise AudioError('range')
    elif bits == 8:
        x = (np.frombuffer(data, np.uint8).astype(np.float32)-128.)/128.
    elif bits == 24:
        triplets = np.frombuffer(data, np.uint8).reshape(-1, 3).astype(np.int32)
        v = triplets[:,0] | (triplets[:,1] << 8) | (triplets[:,2] << 16)
        # 24 ビット整数は符号を戻してから、ほかの形式と同じ音量の範囲にそろえる。
        x = ((v ^ 8388608) - 8388608).astype(np.float32)/8388608.
    else:
        x = np.frombuffer(data, '<i2' if bits==16 else '<i4').astype(np.float32)
        x /= float(1 << (bits-1))
    return x.reshape(n, channels), rate
