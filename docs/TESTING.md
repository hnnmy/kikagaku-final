# 新しい録音で動作を確認する

[起動手順](../README.md) に沿ってテイク帳を起動します。別のターミナルで同じ仮想環境を有効にし、リポジトリ直下で次のコマンドを実行します。最後のコマンドで [テスト用の音を合成](../tests/fixtures.py) します。

```bash
python -B -m unittest -v tests.test_wav
python -B release/smoke.py
python -B -m tests.fixtures ../sample-files
```

「WAVを選ぶ」から `novel_trill.wav` と `new_pluck.wav` を順に選びます。手元で試すと、最初の音は「警報・アラーム」、次の音は「楽器」が 1 位になりました。この 2 本は動作確認にだけ使い、分類性能の評価には含めていません。

画面の「鳥のさえずり」と「ドラムビート」も追加します。`drum` と検索して「ドラムビート」が出れば、録音名に含まれない英語のタグで検索できたと分かります。`trill` と入力すると、今度はファイル名に一致する `novel_trill.wav` が見つかります。

別のタブで開くと、音声の一覧は空になっています。最初のタブに戻って、無音のファイルや 10 秒を超えるファイルを選んでみてください。エラーが出ても、先に読み込んだ音声は残ります。

## ブラウザーでの自動確認

Chrome が入った端末でテスト用の Python 環境を有効にし、`python -m pip install playwright==1.66.1` を実行します。次のテストでは、ファイルの選択から再生、検索、削除までを試します。別のセッションや再読み込み後の画面に録音が残らないこと、送信時にファイル名と付加情報が取り除かれることも確かめます。結果はリポジトリの外に書き出します。

```bash
python -B -m tests.browser --out ../browser-check
```

## サーバーの構成

手元では Nginx を使わずに試せます。[アプリ本体](../app/server.py) は `127.0.0.1:8765` だけで待ち受けます。音声を 1 件ずつ解析し、処理中に別の音声が届くと HTTP 429 を返します。

[systemd 設定](../release/takecho.service) はアプリを `/opt/takecho/current`、CPU 用の仮想環境を `/opt/takecho/venv` に置く構成です。`/etc/takecho-origin` の `TAKECHO_ORIGIN` にはブラウザーがアクセスする正確なオリジンを、末尾のスラッシュなしで設定します。公開時は HTTPS を使います。

プロキシを含めて手元で試す場合は [制限の設定](../release/nginx-limits.conf) を Nginx の http ブロック、[転送設定](../release/nginx-location.conf) を専用の server ブロックに読み込みます。ローカルテストの待ち受け先は `127.0.0.1:8865` です。アプリには `TAKECHO_ORIGIN=http://127.0.0.1:8865` を設定して起動します。以下はこの構成専用のテストです。

```bash
python -B -m tests.service --out ../service-check.json
python -B -m tests.browser --proxy --out ../proxy-browser-check
```

長さとサイズの上限は 10 秒と 5 MiB です。上限ちょうどの入力を受け付け、上限を超えた入力や別のオリジンからの送信を拒否することを確認します。2 件を同時に送ったときは、片方に 200、もう片方に 429 が返ることを確かめます。いずれも実際の利用者の録音は必要ありません。
