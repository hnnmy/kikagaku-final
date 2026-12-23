# 候補に出た「警報」が検索で見つからない理由

[FSD50K](SOURCES.md) の eval から、[録音 ID 118080](https://freesound.org/s/118080/)（CC0 1.0）を取り上げます。公式の正解タグは Telephone と Alarm です。保存した分類器と評価時の特徴量を使って、スコアを計算し直しました。共通のしきい値は 0.24671133583068383 です。

| 順位 | タグ | スコア | 公式の正解 | しきい値以上 |
| ---: | --- | ---: | :---: | :---: |
| 1 | 人の声 / Human_voice | 0.823225 |  | ○ |
| 2 | 電話 / Telephone | 0.327676 | ○ | ○ |
| 3 | 歌声 / Singing | 0.273920 |  | ○ |
| 4 | 警報・アラーム / Alarm | 0.174746 | ○ |  |
| 5 | 話し声 / Speech | 0.033230 |  |  |

「電話」はしきい値を超えました。「警報・アラーム」は 4 位なので画面の候補には出ますが、スコアはしきい値に届きません。ファイル名にも「警報」が入っていなければ、「警報」と検索してもこの録音は見つかりません。

1 位の「人の声」と 3 位の「歌声」は、公式の正解タグにないので、評価では誤検出として数えます。実際にその音が含まれるかどうかを耳で確かめて判定したわけではありません。

## 同じ例を確かめる

[学習手順](TRAINING.md) に沿って分類器を作ったら、リポジトリ直下で Python を起動して、次のコードを実行します。評価時と同じバッチで分類するため、eval 全件の特徴量を読み込みます。出力の最後の 2 列を見ると、公式の正解タグかどうか、スコアがしきい値に達したかどうかが順に分かります。

```python
from pathlib import Path
import numpy as np
import torch
from app.model import LABELS, load_head
from training.data import subset
from training.train import read_cache, logits, probabilities

rows = subset(Path("data"))
ids = [k for k, row in rows.items() if row[0] == "eval"]
i = ids.index("118080")
x, y, _, _ = read_cache(Path("cache/ced"), rows, "eval")
model, info = load_head(Path("runs/ced"))
device = "cuda" if torch.cuda.is_available() else "cpu"
torch.backends.cuda.matmul.allow_tf32 = True
scores = probabilities(logits(model.to(device), torch.from_numpy(x).to(device)))[i]
print(rows[ids[i]], info["threshold"])
for j in np.argsort(-scores)[:5]:
    print(LABELS[j]["ja"], f"{scores[j]:.6f}", int(y[i, j]), scores[j] >= info["threshold"])
```

表の値は、学習に使った CUDA 環境で計算し直しました。CPU や別の分類器を使ったり、音を WAV に変換したりすると、値が変わる場合があります。

この例は評価結果を見てから選びました。同じ録音をピッチでも参照しているので、初見のデータでの検証とは言えません。録音そのものは同梱していません。
