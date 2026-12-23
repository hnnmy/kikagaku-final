"""毎回同じ音を作れるように、外部の音源を使わず Python で合成する。"""
import array
import io
import math
from pathlib import Path
import struct
import sys
import wave

MARK = b'FAKE_PRIVATE_SENTINEL_021'


def with_metadata(wav, target=0):
    n = target-len(wav)-8 if target else 64
    if n<len(MARK) or n%2:
        raise ValueError('Choose an even target size')
    extra = b'JUNK'+struct.pack('<I',n)+MARK.ljust(n,b'\0')
    return b'RIFF'+struct.pack('<I',len(wav)+len(extra)-8)+wav[8:36]+extra+wav[36:]


def signal(hz=315, rate=44100, seconds=1.8, stereo=True, style='trill', extra=0):
    nums = array.array('h')
    for i in range(int(seconds*rate)+extra):
        t = i/rate
        phase = math.tau * (hz*t + 0.42*math.sin(12*t))
        if style == 'trill':
            sample = math.sin(phase)*(.50+.48*math.cos(45*t))
        elif style == 'pluck':
            s = t % .34
            sample = math.exp(-s*13)*(.66*math.sin(math.tau*hz*s)+.22*math.sin(2*math.tau*hz*s))
        else:
            sample = 0
        nums.append(int(sample*19000))
        if stereo:
            nums.append(int(sample*12500))
    if sys.byteorder == 'big':
        nums.byteswap()
    b = io.BytesIO()
    with wave.open(b,'wb') as f:
        f.setparams((2 if stereo else 1,2,rate,0,'NONE',''))
        f.writeframes(nums.tobytes())
    return b.getvalue()


def create(folder):
    folder.mkdir(parents=True,exist_ok=True)
    a = signal()
    items = {'novel_trill.wav':with_metadata(a),
             'new_pluck.wav':signal(hz=146.83,rate=48000,stereo=False,style='pluck',seconds=2.2),
             'silent.wav':signal(rate=8000,seconds=1,style='silence'),
             'too_long.wav':signal(rate=8000,seconds=10,extra=1,stereo=False),
             'ten_seconds.wav':signal(rate=16000,seconds=10,stereo=False),
             'not_audio.wav':b'not a WAV',
             'boundary.wav':with_metadata(a,5*1024*1024)}
    for name, content in items.items():
        (folder/name).write_bytes(content)
    return items


if __name__=='__main__':
    create(Path(sys.argv[1]))
