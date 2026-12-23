"""ブラウザーを使わずに WAV の読み込みと入力の境界を試す。"""
import struct
import unittest
import numpy as np
from app.wav import AudioError, decode, MAX_BYTES
from .fixtures import signal, with_metadata


def make(data, kind=1, bits=16, rate=8000, channels=1, ext=False):
    align=channels*(bits//8)
    fmt=struct.pack('<HHIIHH',65534 if ext else kind,channels,rate,rate*align,align,bits)
    if ext:
        fmt+=struct.pack('<HHII',22,bits,4,kind)+bytes.fromhex('00001000800000aa00389b71')
    chunks=b'fmt '+struct.pack('<I',len(fmt))+fmt+b'data'+struct.pack('<I',len(data))+data
    return b'RIFF'+struct.pack('<I',len(chunks)+4)+b'WAVE'+chunks


class WaveTests(unittest.TestCase):
    def test_formats(self):
        for fmt, bits, sample in [(1,8,b'\xc0'), (1,16,b'\x00\x40'), (1,24,b'\x00\x00\x40'),
                                  (1,32,b'\x00\x00\x00\x40'), (3,32,struct.pack('<f',.5))]:
            for ext in (False,True):
                with self.subTest(kind=fmt, bits=bits, extensible=ext):
                    data,rate=decode(make(sample*800,fmt,bits,ext=ext))
                    self.assertEqual((800,1),data.shape)
                    self.assertEqual(8000,rate)
                    np.testing.assert_allclose(data,.5,rtol=0,atol=0)
    def test_signed_24bit(self):
        y,_=decode(make(b'\x00\x00\xc0'*800,bits=24))
        np.testing.assert_allclose(y,-.5,rtol=0,atol=0)
    def test_duration(self):
        wav=signal(rate=8000,seconds=10,stereo=False)
        self.assertEqual(decode(wav)[0].shape,(80000,1))
        with self.assertRaisesRegex(AudioError,'duration'):
            decode(signal(rate=8000,seconds=10,extra=1))
        with self.assertRaisesRegex(AudioError,'short'):
            decode(make(bytes(1598)))
    def test_file_size_and_extra_chunks(self):
        wav=signal(rate=16000,seconds=1)
        padded=with_metadata(wav,MAX_BYTES)
        self.assertEqual(len(padded),MAX_BYTES)
        np.testing.assert_array_equal(decode(wav)[0],decode(padded)[0])
        with self.assertRaisesRegex(AudioError,'size'):
            decode(padded+b'\0')
    def test_rejected(self):
        good=signal(seconds=.1,rate=8000)
        for i, bad in enumerate([b'',good[:-1],good+b'junk',make(b'\0'*3200,kind=6),
                                 make(bytes(3200),rate=65537),make(bytes(3200),channels=4),
                                 make(bytes(1601)),make(bytes(3200),bits=64),
                                 make(struct.pack('<f',float('nan'))*800,3,32),
                                 make(struct.pack('<f',2.)*800,3,32),
                                 good[:40]+b'\xff'*4+good[44:]]):
            with self.subTest(case=i):
                with self.assertRaises(AudioError):
                    decode(bad)
