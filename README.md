# LSID-Downscaler

[Large-Scale Image Downscaling (LSID)](https://arxiv.org/abs/2510.24334)を使用してCPUで高品質に画像を縮小するプログラムです。  
概念実証が目的でありコードをシンプルに保っています。  
[ImageMagickのドキュメント](https://usage.imagemagick.org/filter/nicolas/)を参考に、リニアRGBにしてからLSIDで縮小処理しています。
そのため論文とは完全に合致していません。

入出力に対応している画像形式は、PNG, JPEG, BMP, TIFF, GIF, WebP, PPM/PGM/PNM, TGA, ICO, MPO, JPEG 2000 (jp2/j2k/…), AVIF, QOI, PCX, SGI系, DIB, DDSです。

## 比較結果

主観的な評価: **リンギングがないにもかかわらずImageMagick v7.1.2-36のEWA系フィルターよりもシャープな結果が得られました。**  
多くの縮小フィルターはリンギングを起こすかぼやけることを考えると進歩だと思います。

比較対象には「Box」「EWA Robidoux」「EWA Lanczos」「Hermite (2次元)」を選びツールにImageMagickを使いました。  
それぞれの理由と使用したコマンドを以下に示します:

- Box: LSIDのベース。縮小において評価が高い。移動平均法とも呼ばれる
  - `magick input.png -colorspace RGB -scale 12.5% -colorspace sRGB output.png`
- EWA Robidoux: ImageMagickの円筒型フィルターを使用した高品質なリサイズコマンドである `-distort Resize` の既定。シャープさ・モアレ・リンギングのバランスが良いとされる
  - `magick input.png -colorspace RGB -distort Resize 12.5% -colorspace sRGB output.png`
- EWA Lanczos: 人気のLanczosフィルターを円筒形に拡張し改良したもの
  - `magick input.png -colorspace RGB -filter Lanczos -distort Resize 12.5% -colorspace sRGB output.png`
- Hermite: リンギングが生じない中で高画質
  - `magick input.png -colorspace RGB -filter Hermite -distort Resize 12.5% -colorspace sRGB output.png`

比較はいずれも8分の1縮小で `-K 10` としています。

### テスト画像

単純な図形が書かれた画像。

主観的な評価: LSIDが最も良い

Bicubicはぼやけており模様も潰れてしまって上にリンギングを起こしてしまっている。  
Boxは模様を維持し輪郭はくっきりしてリンギングもないが、模様が強調されすぎている。  
Hermiteはぼやけて模様が潰れてしまっているが、輪郭はくっきりしている。
LSIDは模様を維持し輪郭もくっきりしている上リンギングを起こしていない。

EWA Robidoux・EWA Lanczosはリンギングが生じて悪い結果になることが分かりきっているので割愛させていただきます。

Bicubic < Hermite ≒ Box < LSID

![単純な図形と模様が描かれた画像、オリジナル](testsets/test_input.png)
![BicubicとLSIDの8分の1縮小をサイドバイサイドで比較](results/compare_s8.png)

アニメーションでの比較、8分の1縮小後に見やすいよう最近傍補間で4倍に拡大しています

![BicubicとBoxとHermiteとLSIDの8分の1縮小をアニメーションで比較](docs/images/test_input-compare.webp)

### 実写、夜の秋葉原の看板

主観的な評価: LSIDは全体的に優れておりほぼ完璧  
次点でHermiteが少しボケるがジャギーも少し抑えられる。  
EWA Lanczosはリンギングが酷い。

外階段はLSIDとHermiteが良く、Boxに少しジャギーが見られる。  
EWA Robidouxではリンギングは生じ、EWA Lanczosでさらに増える。

街路樹はLSIDが1番優れており、Boxはやや輪郭が強すぎ、EWA Lanczosはさらに悪化しリンギングを生じている。  
EWA Robidouxは既存手法では最もマシだがLSIDに及ばず。

鉄骨はLSIDとBoxとHermiteが良く、EWA Robidouxではリンギングが生じ、EWA Lanczosは更に悪化する。

看板のアニメキャラクターはLSIDとBoxとHermiteとEWA Robidouxが良く、EWA Lanczosはリンギングを生じている。  
EWA Robidouxは正確には少しリンギングを生じているが許容範囲、しかしEWA Lanczosでは明らかなノイズと感じるほどに悪化。

一方で「amiami」の看板のフレーム上部はLSIDでややジャギーでありHermiteが最も良い。

EWA Lanczos < EWA Robidoux < Box ≒ Hermite < LSID

![秋葉原の夜景、比較アニメーション](docs/images/akihabara-compare.webp)

[元本へのリンク](https://ame.pixelunion.eu/share/sMWugzg1Neq6lMFbnnuMPV1PpTUsT08BjGHnCn65SnigGit9Wys987GU4U4lfuS-YCA)

### 実写、商品棚

主観的な評価: BoxとLSIDが最も良い、Hermiteはややぼやける

EWA Lanczos < EWA Robidoux < Hermite < Box ≒ LSID

![店内画像、比較アニメーション](docs/images/店内-compare-1.webp)
![店内画像、比較アニメーション](docs/images/店内-compare-2.webp)

[元本へのリンク](https://ame.pixelunion.eu/share/AyNn8sZpqbzoccdzkEGBNaMVa3Jy0kFHmhndZ-G5QsljKKh-ecTYNaWddfhkx71XtpI)

### アニメ、キャラクターの顔

Krea2 Turbo (Int8 Convrot量子化版)を使って生成したアニメ風の画像。  
こちらは4分の1の縮小となります。

主観的な評価: BoxとLSIDが最も良い  
この両者の差は知覚できなかった。

EWA Lanczos < EWA Robidoux < Hermite < Box ≒ LSID

![アニメ画像、比較アニメーション](docs/images/anime-compare.webp)

[元本へのリンク](https://ame.pixelunion.eu/share/7dj05xSb5AlDsa4eGSVJHqCvpN7fHHOfkNmYL7oQM7yz59Z1xQ_jG4bVWh_2RiBRfYs)

## セットアップ

[mise](https://mise.jdx.dev/) と [uv](https://docs.astral.sh/uv/) を使用します。

```bash
mise install
mise run sync
```

## 使い方

`input.png` を4分の1に縮小して `output.png` に書き出す:

- `-s`, `--scale`: 縮小倍率、1より大きい実数を指定する。
- `-a`, `--alpha`: (任意) Co-occurrence重みの強さ、小数を指定する。大きいほどCo-occurrence行列の値(出現頻度の正規化値)が重みに強く反映され、ガイド像と同じ強度の画素をより強く選ぶ。小さいほど重み付けは均一に近づき、0に近いと全画素の重みがほぼ同じになり事実上Boxリサイズになる。既定は5。
- `-K`, `--k`: (任意) Co-occurrence計算の近傍サイズ、自然数を指定する。大きいほど広い範囲の統計情報を使ってガイド像に適した重みをつけるが計算量は増える。論文は `K ≥ s` を推奨している。既定は3。

```bash
mise run run -- input.png output.png -s 4
mise run run -- input.png output.png -s 8.75
```

### ドキュメント用のコマンド

比較画像 (`compare_s4.png` `compare_s8.png`) とLSID参照出力 (`out_lsid_s4.png` `out_lsid_s8.png`) の生成:

```bash
mise run compare
```

比較アニメーションの生成 (1画像 = 1フレーム):

```bash
mise run make-animation -- frame1.png frame2.png frame3.png -o out.webp
```

- `--label`, `-l` (任意): 各フレームのラベル。画像1枚につき1回ずつ指定する。省略するとファイル名 (拡張子なし) が使われる。
- `--output`, `-o` (必須): アニメーション画像の出力先。

フレームはすべて同じサイズである必要があります。

```bash
mise run make-animation -- downscaled-ewarobidoux.png downscaled-lsid.png -l "EWA Robidoux" -l "LSID" -o downscale-compare.webp
```

## 既知の制限

- 出力寸法は `round(H/s)` × `round(W/s)` です。端の画素はウィンドウがクリップされるため失われませんが、隣接ウィンドウが約 `ceil(s) - s` 画素重複するので実効倍率は指定値とわずかに異なります
- 非整数 `--scale` の処理は論文に擬似コードがないため推定実装です (近傍サイズ = `ceil(s)`、ウィンドウ開始位置 = `round(p*s)`)
- WebP, AVIFは非可逆圧縮で保存される (品質指定は不可)
  - JPEG 2000は可逆
- ビット深度は8Bitのみの対応
  - 16Bit RGBはPillowによって8Bitに落とされます
- 透過情報は破棄される
- CMYK色空間はRGBと誤って解釈される
- アニメーション画像は最初の1フレームのみの静止画像になる (他のフレームは破棄される)
- ICCプロファイルに非対応
- 遅い。並列化によって5倍以上速くなる可能性あり
  - co-occurrenceが特に遅く最適化の余地も大きい
  - guided filterもそこまで時間はかかってないが並列化可能

## プロジェクト構造

| ファイル | 説明 |
| -------- | ---- |
| lsid_downscaler.py | 本体 |
| make_compare.py | `mise run compare` で使用。LSID参照出力 `out_lsid_s4.png` `out_lsid_s8.png` と比較画像 `compare_s4.png` `compare_s8.png` を `results` 以下に生成する |
| make_animation.py | `mise run make-animation` で使用。指定した複数の画像からアニメーション画像を生成する |
| docs/make_magick.py | `mise run make-magick` で使用。READMEの比較対象としたImageMagickの4手法 (Box, EWA Robidoux, EWA Lanczos, Hermite) による縮小画像を一括生成する |
| scripts/fetch_roboto.py | `mise run make-animation` で使用。アニメーション画像の生成に使うフォントを取得するスクリプト |
| testsets/test_input.png | テスト用の入力画像 |
| results/compare_s4.png | 4分の1縮小の比較画像（Bicubic vs LSID）。`mise run compare` による生成物 |
| results/compare_s8.png | 8分の1縮小の比較画像（Bicubic vs LSID）。`mise run compare` による生成物 |
| results/out_lsid_s4.png | `testsets/test_input.png` を4分の1に縮小した結果。`mise run compare` による生成物で、ゴールデンファイルとしても活用可能 |
| results/out_lsid_s8.png | `testsets/test_input.png` を8分の1に縮小した結果。`mise run compare` による生成物で、ゴールデンファイルとしても活用可能 |
| docs/images/店内-compare.webp | EWA RobidouxとEWA LanczosとLSIDの比較アニメーション (`mise run make-animation`) による生成物） |
| docs/images/店内-ewarobidoux.webp / 店内-ewalanczos.webp / 店内-lsid.webp | 比較アニメーションのフレームソース画像 |
| AGENTS.md | エージェント向けの指示 |
| README.md | 本ドキュメント |
| mise.toml | miseの設定ファイル |
| pyproject.toml | uvの設定ファイル |
| uv.lock | uvのロックファイル |
| .gitignore | git の除外設定 |
| LICENSE | ライセンス (Apache-2.0) |

## クレジット

以下のライブラリを使用しています。

- [NumPy](https://numpy.org/) — 数値計算
- [Pillow](https://python-pillow.github.io/) — 画像の入出力・色空間変換
- [SciPy](https://scipy.org/) — フィルタ処理

本実装は以下の論文に基づいています。

Suvrojit Mitra, G B Kevin Arjun, Sanjay Ghosh,  
["High-Quality and Large-Scale Image Downscaling for Modern Display Devices"](https://arxiv.org/abs/2510.24334),  
arXiv:2510.24334, 2025.
