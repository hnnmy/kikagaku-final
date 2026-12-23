# テイク帳で試せる短い WAV

下の表からファイル名を選び、GitHub のダウンロードボタン（Download raw file）で保存してください。[テイク帳](https://takecho-final.japaneast.cloudapp.azure.com/) の「WAVを選ぶ」から 1 本ずつ追加できます。同じタブで比較できるのは 8 本までです。残りの音も試すときは、不要な録音を消すか、ページを再読み込みしてください。

まず `bird-and-drum.wav` だけを追加して、「鳥」「太鼓」「打楽器」の順に検索してみてください。画面に出るのは上位 5 件ですが、手元で試すと **6 位の「鳥」も検索で見つかりました**。スコアが 0.2511 で、検索の基準を満たしていたためです。

一方、7 位の「太鼓・ドラム」は 0.2367 で、基準に届きませんでした。「太鼓」では見つかりませんが、「打楽器」なら見つかります。英語の `drum` で探すとファイル名にも一致するので、タグの違いを確かめるときは日本語で試すのがおすすめです。

## 聞こえた音とモデルの候補を比べる

何を探すかを先に決めてから、手元の Chrome で Linux 版のアプリを開き、10 本すべてを試しました。表の右端には、探したい音に対応するタグが全 200 タグの中で何位だったかを示しています。スコアがしきい値（0.246711…）以上なら ○、下回れば × を付けました。「探したい音」は聴き比べの目安です。分類の正解率を測るためのラベルには使っていません。

| ファイル | 秒 | 探したい音 | 実測 1 位 | 対応するタグの実測順位 |
| --- | ---: | --- | --- | --- |
| [bird.wav](bird.wav) | 3 | 鳥をまねた合成音 | 動物 | 鳥 2位○ |
| [drum.wav](drum.wav) | 3 | 合成ドラム | 楽器 | 太鼓・ドラム 5位○ |
| [bell.wav](bell.wav) | 3 | 合成チャイム | 警報・アラーム | 鐘・ベル 17位× |
| [birdsong.wav](birdsong.wav) | 5 | 鳥のさえずりと周囲の音 | 野生動物 | 鳥 3位○ |
| [dog.wav](dog.wav) | 3.733 | 犬のほえ声 | 動物 | 犬 3位○、犬のほえ声 4位○ |
| [typing.wav](typing.wav) | 4 | キーボードを打つ音 | 家庭の生活音 | キーを打つ音 2位○、パソコンのキーボード 3位○ |
| [glass.wav](glass.wav) | 0.635 | ガラス製の照明を指でたたく音 | 食器・鍋・フライパン | ガラスの音 11位×、軽くたたく音 18位× |
| [train-horn.wav](train-horn.wav) | 5 | 機関車の警笛 | 列車 | 列車 1位○ |
| [bird-and-drum.wav](bird-and-drum.wav) | 3 | 合成の鳥とドラム | 楽器 | 鳥 6位○、太鼓・ドラム 7位× |
| [bell-and-keys.wav](bell-and-keys.wav) | 3 | 合成チャイムと実際の打鍵音 | 家庭の生活音 | 鐘・ベル 9位×、キーを打つ音 6位× |

[計測結果](measurements.json) には、上位 5 件と対象タグの順位・スコア、ファイルの照合用ハッシュを記録しています。スコアは順位を比べる目安で、モデルや実行環境によって変わります。

## 音の出所

`bird`、`drum`、`bell` は、アプリの `app/examples.py` で合成しました。`synth` に渡す引数は、順に `bird`、`beat`、`bell` です。

実際に録音された 5 本は、Wikimedia Commons の各ファイルのページで、作者自身の作品であることと [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) の表示を確認しました。下の原題をクリックすると、確認したときのページを開けます。

| ファイル名の先頭 | 原題と出典 | 作者 | 使用区間 |
| --- | --- | --- | --- |
| birdsong | [Carduelis chloris song.ogg](https://commons.wikimedia.org/w/index.php?title=File:Carduelis_chloris_song.ogg&oldid=848419265) | Hugo.arg | 冒頭 5 秒 |
| dog | [Ladrido perro.ogg](https://commons.wikimedia.org/w/index.php?title=File:Ladrido_perro.ogg&oldid=1201637134) | Edo.pt2 | 全体 |
| typing | [Typing - Model F 122 1984.ogg](https://commons.wikimedia.org/w/index.php?title=File:Typing_-_Model_F_122_1984.ogg&oldid=487017850) | Raymangold22 | 冒頭 4 秒 |
| glass | [GLASS BELL TAPPING SOUND.wav](https://commons.wikimedia.org/w/index.php?title=File:GLASS_BELL_TAPPING_SOUND.wav&oldid=1264850188) | Muldoonsamuel55 | 全体 |
| train-horn | [Prime PM-990.ogg](https://commons.wikimedia.org/w/index.php?title=File:Prime_PM-990.ogg&oldid=1255339799) | HarveyHenkelmann | 冒頭 5 秒 |

ステレオの録音は左右の平均を取ってモノラルにしました。録音素材はすべて 24 kHz に変換してから直流成分を除き、冒頭と末尾にそれぞれ 5 ミリ秒のフェードをかけました。

混合音には、`bird` と `drum`、または `bell` と `typing` の冒頭 3 秒を使いました。2 つの音に同じ係数を掛けて足し合わせています。すべてのファイルをモノラル、24 kHz、16 bit PCM にそろえ、振幅の最大値を 17,500 に合わせました。

元の音源は [ファイルごとの出典と照合情報](sources.json) で確認できます。FSD50K の配布ファイルから切り出した録音は含めていません。学習や事前学習に使われた音源と重複しているかどうかは確認できていません。
