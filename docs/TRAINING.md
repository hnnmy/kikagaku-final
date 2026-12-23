# 分類器を作ってアプリで使う

初めに [音源と CED の利用条件](SOURCES.md) を確認してください。データ、特徴量、重みの保存に約 6 GiB と、Python 環境を作るための空き容量が必要です。

以下のコマンドはリポジトリ直下で実行します。学習と評価が終わるまでは同じ仮想環境を使います。設定を選んだ理由と評価の読み方は、[最終課題のノート](../notebooks/takecho_ced.ipynb) にまとめました。

## 学習用の環境

学習には Windows x64、Python 3.13.5、GeForce RTX 3080 を使いました。同じ環境を用意する場合は、PowerShell で次のように実行します。

```powershell
python -m venv .venv-train
.\.venv-train\Scripts\Activate.ps1
python -m pip install --index-url https://download.pytorch.org/whl/cu128 torch==2.9.1+cu128 torchaudio==2.9.1+cu128
python -m pip install -r training/requirements.txt
python -m pip check
```

CPU を使う場合は、上のコマンドにある 3 か所の `cu128` を `cpu` に置き換え、これ以降の `--device cuda` を `--device cpu` に変更します。処理時間や計算結果は実行環境によって変わることがあります。

## 音源と分割を確かめる

[training/data.py](../training/data.py) の `fetch` で、公式の正解タグとメタデータ、学習時と同じ版の Opus 音源、事前学習済みの CED を取得します。配布ファイルには今回の学習に使わない録音も含まれるので、利用条件を確認してから実行してください。

```bash
python -B -m training.data fetch --data data
```

すでに同じデータが手元にある場合は、次のように配置すればダウンロードを省けます。保存先を変えるときは、各コマンドの `--data` に続く `data` を保存先のパスに替えてください。

- `data/metadata/` に `FSD50K.ground_truth.zip` と `FSD50K.metadata.zip` を解凍せずに置きます。
- `data/raw/fsd50k-mirror/data/` に [一覧](../training/checksums.json) と同じ名前の Parquet ファイルを 48 件置きます。ここで使う音声の形式は、公式の非圧縮 WAV とは異なります。

```bash
python -B -m training.data check --data data
python -B -m training.data encoder
```

`check` は入力 50 件の SHA-256 と分割を確認します。`encoder` は [固定版の CED](https://huggingface.co/mispeech/ced-base/tree/db3e14a8db4c21b56b165261c39649741a900e7f) だけを `weights/ced.safetensors` に取得し、[指定の SHA-256](../app/assets.py) を照合します。すでにファイルがある場合は、照合値が合わなければエラーになります。

各録音のライセンスを確認して、CC0 1.0 と CC BY 3.0 の録音だけを残し、個別に除外した ID を取り除きます。公式の分け方をそのまま使うと、dev のうち train が 31,559 件、val が 3,405 件、別ファイルの eval が 8,398 件になります。

## 録音を特徴量に変換する

```bash
python -B -m training.extract --data data --cache cache/ced --device cuda
```

[特徴量を抽出する処理](../training/extract.py)では、[アプリと同じ前処理](../app/features.py)を済ませた録音を CED に渡します。CED の重みは固定し、録音 1 本から 2,063 個の値を取り出します。

`cache/ced/dev.npz` に train と val、`cache/ced/eval.npz` に eval が入ります。既存の出力は上書きしません。片方だけ足す場合は `--part dev` または `--part eval` を付けてください。

## キャッシュから分類器を学習する

同じ手順で作った `dev.npz` と `eval.npz` が両方あれば、特徴量の抽出は省けます。キャッシュは配布していないので、初回は上の手順で作ってください。

ここから始める場合は、学習用の環境と公式 ZIP 2 件、特徴量のファイル 2 件を用意します。次の学習コマンドでは Parquet と CED 本体を読み込みません。

```bash
python -B -m training.train --data data --cache cache/ced --device cuda --out runs/ced
python -B -m training.verify runs/ced
```

[学習処理](../training/train.py)では、特徴量の版と次元、録音 ID の順序、データの分け方と正解タグのハッシュを確認します。学習のたびに新しい出力先を指定してください。すでにある結果を照合するときは `verify` の行だけを実行できます。

結果を比べるときは、まず [実行条件](../results/run.json)、[学習曲線](learning-curve.svg)、[採用した重みの情報](../results/model.json) を確認します。[検証結果](../results/validation.json) と [評価結果](../results/evaluation.json) のほかに、実際に [見落とした音の例](ERROR.md) も確認できます。

`runs/ced/head.safetensors` には分類器の重みと標準化に使う値を、`model.json` には特徴量の版、ラベル順と重みの SHA-256、しきい値などを保存します。

[verify](../training/verify.py) は、分類器の重みと JSON 6 件が記録時のものとバイト単位で一致するかを調べます。環境が変わると、計算結果や記録される環境情報も変わることがあります。`DIFF` と表示されたら、ファイル名を確認し、分割と入力のハッシュ、採用したエポック、しきい値、評価結果を順に比べてください。再学習したモデルの成績は、そのときの出力先で確認します。

**評価の範囲**　train で学習し、val で重みとしきい値を選びました。eval の録音はピッチの比較実験でも使っているので、初見のデータで評価したとは言えません。事前学習用の AudioSet と音源が重複しているかどうかも確認できていません。

## ローカルで起動する

以下は Ubuntu 24.04 x86_64 と Python 3.12 を使って CPU で動かす例です。先に `python3.12-venv` と `libsndfile1` を用意します。学習とは別の環境で動かす場合は、学習時にできた `head.safetensors` と `model.json` をセットで `runs/ced` に置いてください。学習に使った録音や特徴量は不要です。

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes \
  --extra-index-url https://download.pytorch.org/whl/cpu \
  -r release/requirements-linux-x64-py312.lock
python -B -m training.data encoder
python -B -m training.install --run runs/ced
python -B -m app.server
```

[ローカル版](http://127.0.0.1:8765/) で [サンプルを試せます](../examples/README.md)。推論は同時に 1 件までです。混雑時は少し待ってから再試行してください。

記録時と同じ分類器は、アプリの配備用に非公開で保管しており、現在は一般配布していません。利用許可を得た同じ重みがすでに手元にある場合だけ、上の `--run` を含むコマンドを次の行に替えてください。`/path/to/` は実際の保存先に置き換えます。

```bash
python -B -m training.install --head /path/to/head.safetensors
```

[install](../training/install.py) は `--head` なら [記録済み情報](../results/model.json) と SHA-256 が合う重みだけを使います。`--run` なら、その実行時の重みと設定の組を使います。どちらも CED の版、特徴量、ラベル順を確認します。別のモデルがすでに `weights/` にある場合は上書きしません。比較するときは別の作業フォルダーで試してください。
