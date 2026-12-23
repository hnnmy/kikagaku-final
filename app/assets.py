"""音源の準備、学習、推論で、同じラベル順と重みを使う。"""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parent.parent
LABEL_PATH = ROOT / 'app' / 'labels.json'
LABELS = json.loads(LABEL_PATH.read_text(encoding='utf8'))
CED_FILE = ROOT / 'weights' / 'ced.safetensors'
CED_SHA256 = '314935693ed1dcef07576ca0c41277c51c642f3847bc5eb03918c5277eb79af9'


def sha(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()
