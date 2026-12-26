# GitHub Universe 2025 バッジ用 天気アプリ

[GitHub Universe 2025 バッジ](https://github.com/badger/home)(Pimoroni Tufty 2350 のカスタム版)用の天気アプリです。
公開IPアドレスから推定した現在地と、最大4都市について、今日の天気とこの先の数時間(または数日)を表示します。
[badger-2026-weather-app](https://github.com/torachi/badger-2026-weather-app) を、2025バッジの小さな画面とメモリに合わせて作り直したものです。

[English README](README.md)

## 機能

- **今日の天気がひと目で分かる。** 現在の天気(文字でも表示)、今日の最高・最低気温、順に切り替わる降水確率・風速・湿度、この先4時間(24時間分をスクロール)または4日(7日分)の帯。
- **現在地と最大4都市。** 現在地は公開IPアドレスから推定し([freeipapi.com](https://freeipapi.com/))、OFFにもできます。都市はバッジ上で約100都市の一覧から追加します。
- **自動切り替え。** アプリを開くと地点が自動で順に切り替わります。UP / DOWN を押すと止まり、1秒長押しで再開します。
- **自動スクロール。** C を1秒長押しすると、時間別/日別の帯が滑らかに流れ続けます。A か C を押すと止まります。自動切り替え中は、最後まで流れると次の地点に切り替わり、Now / Today から流れ直します。
- **°C / °F。**
- **昼はライト、夜はダーク、就寝時間は暗め。** 現在地の日の出・日の入りで自動的に切り替わります(ライト/ダークで固定も可)。モードごとに画面の明るさも変わります。
- **160×120でも読みやすい。** 文字は小さくても線がつぶれない Mona Sans Bold、大きな気温は Mona Sans から作った丸みのある数字で描きます。
- **オフラインでも表示。** 最後の予報と設定は `/state` に保存されます。Open-Meteo.com の右の点滅する点は更新中、点滅しない × は直近の更新の失敗を表します。
- **通信は1回だけ、小さく。** 全地点を [Open-Meteo](https://open-meteo.com/) への1回のリクエストで取得します(1地点あたり約2KB)。

## 必要なもの

- 標準ファームウェアの GitHub Universe 2025 バッジ(2025-10-20 ビルド、MicroPython 1.26.0 で確認)
- バッジの `secrets.py` に Wi-Fi の設定(`WIFI_SSID`、`WIFI_PASSWORD`)
- `api.open-meteo.com` と `free.freeipapi.com` に接続できるネットワーク

Universe 2026 バッジでは動きません。2026バッジには [badger-2026-weather-app](https://github.com/torachi/badger-2026-weather-app) を使ってください。

## インストール

1. USB-C ケーブルでバッジをパソコンにつなぎます。
2. 背面の **RESET** を素早く2回押します。USB Disk Mode の画面になり、**BADGER** という名前のドライブとして見えます。
3. このリポジトリの `weather` フォルダを、ドライブの `apps` フォルダにコピーします。

   ```bash
   git clone https://github.com/torachi/badger-2025-weather-app.git
   cp -R badger-2025-weather-app/weather /Volumes/BADGER/apps/
   diskutil eject /Volumes/BADGER      # macOS。そのあと RESET を1回押す
   ```

   Linux では通常 `/media/$USER/BADGER`、Windows では新しいドライブ文字になります。
4. バッジのメニューから **weather** を開きます。

## ボタン操作

下に A・B・C、右に UP・DOWN があります。バッジに入っているアプリと同じく、A が左、B が決定、C が右です。

| ボタン | 通常画面 | 設定画面 |
| --- | --- | --- |
| A | 1時間(日別なら1日)戻る。1秒長押しで更新 | 値の行では前の値。サブ画面では戻る |
| B | 短く押すと時間別/日別の切り替え。1秒長押しで設定を開く | 短く押すと決定。1秒長押しで戻る(最初の画面では保存して閉じる) |
| C | 1時間(1日)進む。1秒長押しで自動スクロール開始(1.5秒で1つ分の速さで滑らかに流れ、最後の次は Now / Today につながる)。A か C を短く押すと、離したときに止まる(A の1秒長押しは止めずに更新) | 値の行では次の値。それ以外では開く・決定 |
| UP / DOWN | 地点の切り替え。アプリを開くと自動切り替えが始まる(地点名の右に AUTO、次の切り替えまでをその下のバーで表示。就寝時間帯はバーなし)。押すと止まり、1秒長押しでその方向に再開 | 項目を選ぶ(長押しで連続) |
| HOME | バッジのメニューに戻る | |

設定画面では、A・B・C の役割をボタンの真上に、B を長押ししたときの動作を右上に表示します。

## 設定

| 項目 | 値 |
| --- | --- |
| Theme | Auto(日の出から日の入りまでライト)、Light、Dark |
| Bedtime from / until | 暗くする就寝時間帯。単押しで15分、長押しで1時間ずつ(初期値 23:00〜7:00) |
| Location | On / Off:IPアドレスによる現在地。Off にすると保存済みの推定も消します |
| Units | °C / °F。単位の文字はメインの気温にだけ表示 |
| Auto switch | 自動切り替えの間隔(秒):10(初期値)、20、30、60。自動スクロール中は使わず、最後まで流れたら切り替え |
| Auto bar | On(初期値)/ Off:自動切り替え中、次の切り替えまでのバーをヘッダーの下に表示するか(AUTO の表示は残ります) |
| Cities | 追加(地域から選ぶ)、上へ、下へ、削除。最大4都市 |

地点は必ず1つ以上残ります。Location が Off の間は最後の都市を削除できず、都市がないときは Location を Off にできません。都市や Location を変えた場合は、設定を閉じたときに予報を取り直します。

## 表示モード

| モード | いつ | 明るさ |
| --- | --- | --- |
| ライト | 日の出から日の入りまで(Theme が Auto)、または常に(Light) | 100% |
| ダーク | 夜(Auto)、または常に(Dark) | 75% |
| 就寝 | 就寝時間帯(Theme に関係なく) | 50% |

日の出・日の入りと就寝時間帯は、画面に表示中の都市ではなく現在地(Here)の時刻で判断します。Location が Off のときは最初の都市を代わりに使います。

就寝時間帯に最初に押したボタンは、画面を30秒だけ75%に明るくするだけで、ほかの操作はしません。

## 2026版との違い

| | 2026版 | このアプリ |
| --- | --- | --- |
| 画面 | 320×240 | 160×120 |
| 地点 | 現在地+7都市 | 現在地+4都市 |
| 帯 | 7コマ、48時間または7日 | 4コマ、24時間または7日 |
| 単位 | °C / °F | °C / °F |
| 12時間表示・スクリーンショット | あり | なし(24時間表示) |
| ライトテーマ・就寝モード | なし | あり |
| 設定画面 | 選択で開き、左で戻る | B 長押しで開く・戻る。サブ画面では C で決定、A で戻る |

## 仕組み

| ファイル | 役割 |
| --- | --- |
| `weather/__init__.py` | アプリの状態、入力、更新のタイミング、表示内容 |
| `weather/net.py` | 1回の更新をフレームごとに進める:Wi-Fi、NTP、現在地、予報 |
| `weather/memory.py` | HTTPS 通信用のメモリを、ほかの読み込みより先に確保 |
| `weather/forecast.py` | Open-Meteo へのリクエストと解析、時間別・日別の取り出し |
| `weather/settings.py`、`weather/buttons.py` | 設定メニュー。短押し・連続・長押しの判定 |
| `weather/places.py`、`weather/catalog.py`、`weather/cities.py` | 都市リスト、追加できる都市、最初の都市リスト |
| `weather/mode.py` | ライト・ダーク・就寝と、その明るさ |
| `weather/ui.py` | 描画(160×120) |
| `weather/geo.py`、`weather/clock.py`、`weather/wmo.py` | 2026版から流用:現在地、暦の計算、天気コード |

2025バッジの実機で分かったこと:

- アプリは160×120で描き、320×240の画面に2倍で表示されます。PSRAMがない(そのピンはBボタン)ため空きメモリは約200KBで、320×240の画面バッファは確保できません。
- この大きさでは、バッジ内蔵の MonaSans Medium の小さい文字はぼやけ、ピクセルフォントはくっきりしても線が細くなります。Mona Sans Bold とアンチエイリアス X4(1フレーム約35ms)がいちばん読みやすく見えました。内蔵の MonaSans は数字の丸い下側が平らになるため、大きな気温には専用の数字フォントを使っています。
- 画面の明るさを42%以下にすると消灯します。
- 時計は設定されるまで2000年1月1日なので、NTP で合わせます。失敗したときは予報に含まれる時刻を使います。

## セキュリティ

[SECURITY.md](SECURITY.md) を見てください。要点:バッジは TLS 証明書を検証しないため、アプリはすべての応答を信用せず、サイズの上限・値の検証を行い、不正なデータでも落ちないようにしています。

## プライバシー

| 送信先 | 送られるもの |
| --- | --- |
| [freeipapi.com](https://freeipapi.com/privacy)(Location が On の間だけ) | 公開IPアドレス |
| [Open-Meteo](https://open-meteo.com/en/terms) | 公開IPアドレスと、表示する全地点(現在地を含む)の座標 |

- 現在地は保存・送信の前に小数点以下2桁(約1km)に丸めます。もともと大まかな推定で、多くの場合は住所ではなく通信事業者の拠点の位置です。
- バッジ上では、`/state/weather.json` に現在地の都市名・丸めた座標・予報、`/state/weather_cfg.json` に設定、`/state/weather_cities.json` に都市リスト、`/state/weather_log.json` に失敗した更新の時刻と理由(直近8件、位置情報なし)を保存します。Location を Off にすると現在地の情報を消し、推定も止めます。
- 利用状況の送信やアカウントはありません。

## 開発

```bash
python3 -m unittest discover -s tests -v       # ロジックと設定画面のテスト(標準ライブラリのみ)
python3 -m pip install -r requirements-dev.txt  # Python 3.10以上。アイコンフォントの再生成にだけ必要
python3 tools/build_weather_icons.py
python3 tools/build_app_icon.py                 # メニュー用アイコン(ドット絵)。標準ライブラリのみ
python3 tools/build_fonts.py MonaSans-Medium.ttf weather/digits.af       # github/mona-sans から
python3 tools/build_fonts.py MonaSans-Bold.ttf weather/sans-bold.af --ascii
```

テストはボタン操作をシミュレートして設定メニューを動かすので、バッジなしで実行できます。ディスクモードにせずに実機で試すには、`mpremote` で `weather` のファイルをバッジの書き込み可能なルートのフォルダにコピーし、そこから実行します。

## クレジットとライセンス

- **コード**:[MIT](LICENSE)、© 2026 torachi
- **天気データ**:[Weather data by Open-Meteo.com](https://open-meteo.com/)、[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。アプリは値を丸めて表示します。バッジでは予報のすべての画面に Open-Meteo.com を表示します。Open-Meteo の無料APIは[非商用](https://open-meteo.com/en/terms)に限られます。
- **現在地**:[freeipapi.com](https://freeipapi.com/)(無料プラン)
- **アイコン**:[Font Awesome Free](https://fontawesome.com/) 7.3.1(Fonticons, Inc.、[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/))を `tools/build_weather_icons.py` で変換。[`weather/ICONS_LICENSE.txt`](weather/ICONS_LICENSE.txt) を参照。Font Awesome はこのプロジェクトを推奨・保証するものではありません。
- **テスト用データ**には Open-Meteo のデータ(CC BY 4.0)が含まれます。[`tests/fixtures/README.md`](tests/fixtures/README.md) を参照。
- **フォント**:`weather/digits.af` と `weather/sans-bold.af` は GitHub の [Mona Sans](https://github.com/github/mona-sans)([SIL Open Font License 1.1](https://openfontlicense.org/))を変換したものです。改変版のため Mona Sans という名前は使っていません。[`weather/FONT_LICENSE.txt`](weather/FONT_LICENSE.txt) を参照。バッジの実行環境はバッジのファームウェアに含まれ、このリポジトリには含みません。
- [badger/home](https://github.com/badger/home)(MIT)と Pimoroni の [Tufty 2350](https://shop.pimoroni.com/products/tufty-2350) のバッジ向けに作りました。どちらのコードも含んでいません。
