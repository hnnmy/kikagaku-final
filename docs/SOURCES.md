# データと利用条件

## 学習と評価に使った録音

正解タグとメタデータには、[Fonseca ほかの FSD50K](https://zenodo.org/records/4060432)（[DOI](https://doi.org/10.5281/zenodo.4060432)）で公開されている `ground_truth` と `metadata` を使いました。データセット全体の構成には CC BY が適用されますが、録音の利用条件は 1 本ずつ異なります。

音声には [philgzl/fsd50k の固定版](https://huggingface.co/datasets/philgzl/fsd50k/tree/8c3eabe48487ba60c1e0f3c9845c6b09b69bc642/data) に含まれる Opus 形式の録音を使いました。公式の非圧縮 WAV で測定した場合とは条件が異なります。公式の ZIP 2 件と Parquet ファイル 48 件は [SHA-256](../training/checksums.json) で照合します。

最終課題では、公式メタデータで [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) または [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) と確認できた録音を選びました。その中から、出典とプライバシーの確認で除外した ID を取り除いています。CC BY-NC と Sampling+ の録音は、最終課題の学習・検証・評価のいずれにも使っていません。

元の配布ファイルには、今回使わなかった録音も含まれます。ダウンロードする前に、配布元と各素材の利用条件を確認してください。取得したファイルの再配布は想定していません。

## 音源ごとの出典を調べる

FSD50K の録音 ID が分かれば、公式の metadata ZIP に入っている dev または eval の `clips_info` と、Freesound の個別ページ（`https://freesound.org/s/録音ID/`）で出典を調べられます。録音を別の用途で使うときは、タイトル、作者、個別ページ、ライセンス、加工内容を確認し、必要なクレジットを表示してください。個人情報や第三者の権利にも配慮が必要です。

このリポジトリには FSD50K の録音を含めていません。[動作確認用の WAV](../examples/README.md) には、別に用意した合成音と出典を確認した CC0 の録音を使っています。

## 音のタグと事前学習済みモデル

FSD50K の公式タグに日本語名を付けました。[AudioSet のラベル一覧](https://github.com/fschmid56/EfficientAT/blob/a425fdce92572e602a1d5634799bd9f1f2efa806/metadata/class_labels_indices.csv) と共通の識別子（MID）で照合すると、192 種類のタグが対応しました。対応する音がない 8 種類では `audio_index` を −1 にしています。

[CED-Base](https://huggingface.co/mispeech/ced-base/tree/db3e14a8db4c21b56b165261c39649741a900e7f) は、AudioSet の 527 種類の音で事前学習したモデルです。[論文](https://arxiv.org/abs/2308.11957) と [公開実装](https://github.com/RicherMans/CED) を参考に、PyTorch で最終層と第 9 ブロックの特徴を取り出します。CED の重みは固定して使っています。再配布の際には [Apache License 2.0](LICENSE-CED.txt) と適用される通知を保持してください。AudioSet と評価用の録音が重複しているかどうかは確認できていません。
