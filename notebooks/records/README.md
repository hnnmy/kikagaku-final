# ノートの実行方法と数値の出所

4 冊とも表やグラフを保存してあるので、開くだけで結果を読めます。[README の順番](../../README.md) に沿って進めると、前の実験で何が分かり、次に何を試したのかが追えます。

## 手元で実行する

リポジトリ直下で Python 3.13 の仮想環境を有効にしてください。以下は Windows または Linux の x64 環境で CPU を使う例です。学習用の環境に PyTorch 2.9.1 が入っていれば、最初の行は省略できます。

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.9.1+cpu
python -m pip install -r notebooks/requirements.txt
python -m notebook
```

Jupyter で `notebooks/` のファイルを開き、「すべてのセルを実行」を選びます。どのノートも単独で実行できます。表やグラフを作るだけなら、音源や重みは必要ありません。

## 最初の 3 冊で使った記録

比較に使った値は、当時保存した CSV と JSON から抜き出しました。下の表のパスは、以前の実験フォルダーを基準にしています。元のファイルが手元にあれば、[SHA-256 の一覧](sources.json) と照合できます。以前の学習環境、元データ、予測スコアの配列は同梱していません。

| ノートが読み込むファイル | どこから数値を取ったか |
| --- | --- |
| [logistic.json](logistic.json) | `audio_features.py` と `train.py` で実験したときの記録です。処理が最後まで終わった回の `reports/validation_experiments.csv` 全 4 行、`validation_thresholds.csv` 全 19 行と、同じフォルダーの `selection.json`、`results.json` を使いました。 |
| [networks.json](networks.json) | `retrain/heads.py original --device cpu` で学習しました。`retrain/results/` にある `h_shallow`、`h_deep`、`h_mix` の各 JSON から設定、検証結果、全エポックの記録を取り出しました。 |
| [transfer.json](transfer.json) | `retrain/heads.py`、`adapt.py`、`length.py` などの実験について、各 JSON と `validation_models.csv` を照合しました。組み合わせは `validation_blends.csv` の `trial=final` と `compare_final.json`、採用した構成は `selection.json`、評価結果は `evaluation.json` で確認しました。 |

以前の実験では、CC0、CC BY 3.0、CC BY-NC 3.0 の録音を計 49,401 本使いました。公式の分け方に従い、train に 35,595 本、val に 3,983 本、eval に 9,823 本を使っています。

結果を比べるときには、録音 ID で行をそろえ、タグの順番と正解が一致することを確かめました。個々の分類器の検証値は各モデルの `.npz` に残っているスコアからも計算しました。ピッチで採用した 9 個の分類器の組み合わせについては、`frozen_validation.npz` と `evaluation.npz` を使って検証値と評価値を確かめました。採用の目安は `retrain/protocol.md` に記録されています。

### 「鳥」の分類器を試す場合

1 冊目の最後に表示する「鳥」の AP は、保存済みの検証スコア `artifacts/validation_predictions.npz` の `selected_probability`（float32）から計算しました。ロジスティック回帰全体の結果は元のレポートから取っているため、保存したスコアで集計し直すと末尾の桁が異なることがあります。

元の `manifest.csv` と `artifacts/features.npz` が手元にある場合は、実験フォルダーを環境変数 `TAKECHO_ARCHIVE` に指定すると、「鳥」の分類器だけを学習できます。例えば、保存先が `../archive` なら、PowerShell で `$env:TAKECHO_ARCHIVE = (Resolve-Path ../archive).Path` を実行してから Jupyter を起動します。指定しなければ、集計値だけを表示します。

元の実験で使った scikit-learn 1.10.0 の alpha = 10 は、このノートで使う 1.7.2 の C = 0.1 に相当します。

## 最終課題の記録

4 冊目は [最終課題で保存した結果](../../results/) を読み込みます。分類器を学習し直すには、[学習と検証の手順](../../docs/TRAINING.md) を参照してください。評価用の 8,398 本は、すべて以前の実験でも参照した録音です。

[ced-points.json](ced-points.json) には、しきい値による違いを比べるために、同じ重みと検証用の特徴量で集計し直した 5 通りの件数が入っています。[評価例のコード](../../docs/ERROR.md) と同じ `read_cache` で `dev` を読み、train のマスクを反転して検証用の行だけを取り出しました。`probabilities(logits(...))` の値がしきい値以上ならそのタグが付くと判定し、的中、誤検出、見落としを数えました。実際のしきい値は [全候補を調べる関数](../../training/scores.py) で選んでいます。

[混合音の順位とスコア](../../examples/measurements.json) は、手元のアプリで動作を確認したときの実測値です。FSD50K の評価結果には含めていません。
