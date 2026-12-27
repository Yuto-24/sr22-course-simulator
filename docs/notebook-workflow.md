# Notebook Workflow

## 目的

`notebooks/spiral_descent_walkthrough.ipynb` は、Spiral Descent の構成要素を一度に隠して実行せず、次の順序で確認するためのチュートリアルです。

1. 学生訓練実施要領の本文から転記した `ManeuverSpec` を確認する。
2. `InitialState`、`Environment`、明示的な model assumption を入力する。
3. 風に依存しない `ReferencePath` を生成する。
4. Guidance と Aircraft Model を組み立てる。
5. 風の影響を受ける `Trajectory` を計算する。
6. 終了理由、根拠ラベル、グラフを確認する。
7. CSV / KML / PNG を保存する。

`notebooks/miyazaki_traffic_patterns.ipynb` は別の workflow です。RJFMのAirport / Runway master data、threshold中点のRWY Center Point、True Bearing、110 KTASとBankから求めるMake Circle、3° Finalを順に確認し、`artifacts/traffic-patterns/`へGoogle Earth用の高度付きKMLを保存します。ARPは表示・sanity check専用です。

現在の Spiral Descent 出力は、POH で検証された降下性能ではありません。確認済み POH Chapter 5 には 110 kt / 約 10% PWR / Bank 45〜55° の領域を定義する降下性能表がないため、Notebook でも `AssumedSteadyPointProvider` と固定迎角 closure を使用し、結果に `assumed` を残します。

## Docker で起動する

### Linux

Repository root で実行します。

```bash
mkdir -p artifacts
JUPYTER_TOKEN="$(openssl rand -hex 32)" LOCAL_UID=$(id -u) LOCAL_GID=$(id -g) docker compose up --build notebook
```

`LOCAL_UID` / `LOCAL_GID` を container user に反映するため、Notebook と生成物をホスト側ユーザーで編集できます。

### macOS

Docker Desktop では UID / GID を指定せずに起動できます。

```bash
JUPYTER_TOKEN="replace-with-a-strong-random-secret" docker compose up --build notebook
```

### Windows PowerShell

```powershell
$tokenBytes = [byte[]]::new(32)
[System.Security.Cryptography.RandomNumberGenerator]::Fill($tokenBytes)
$env:JUPYTER_TOKEN = [Convert]::ToHexString($tokenBytes)
docker compose up --build notebook
```

起動ログに次の形式の URL が表示されます。

```text
http://127.0.0.1:8888/lab?token=...
```

URL を開き、`spiral_descent_walkthrough.ipynb` を選択します。終了時は起動した Terminal で `Ctrl+C` を押します。

九州8空港の場周経路は、同じ JupyterLab で `kyushu_traffic_patterns.ipynb` を選択し、`Airport selection / independent switches` セルを編集して上から実行します。出力先は `artifacts/kyushu-traffic-patterns/` です。RJFM固有のShort Downwindには `miyazaki_traffic_patterns.ipynb` を使用します。

Notebook の entrypoint は起動時に `JUPYTER_TOKEN` の非空を検査します。強いランダム値を指定してください。未設定または空文字の場合、JupyterLab を起動せずエラーにします。test・simulator の実行や image build には token は不要です。起動ログのURLにはtokenが含まれます。
通常Composeの既定は `JUPYTER_HOST=127.0.0.1` で、localhostだけへportをbindします。Windows/WSL host accessが必要な場合は`compose.host.yaml`を併用できますが、host-networkではJupyterが全interfaceへbindします。LANまたはhost-networkで公開する場合は、tokenだけに依存せずTLS終端済みreverse proxyの背後で運用してください。

## NAV Cut Angle

JupyterLab で [nav_intercept.ipynb](../notebooks/nav_intercept.ipynb) を開き、最初のコードセルだけを編集して `Run > Run All Cells` を実行します。始点・終点・現在地は（緯度, 経度）の順に度で入力し、TAS と風速は kt、気象風向 FROM は真方位で指定します。

基準レグの始点から終点を見て、現在地が左側なら `cut_angle_deg` を正、右側なら負に設定します。初期値の +30° は TC から時計回りに 30° の対地航跡を表します。終点の先まで許可するときは `extend_course = True` にします。延長区間は破線です。

風速だけを 0 kt に変えて再実行すると、合流点と距離は変わらず、TH と Track が一致します。図と計算結果はセル内に表示し、ファイルは出力しません。架空の例による検算用で、実運航の判断には使用できません。

## Spiral Descent の条件を変えて実行する

Notebook の `### 2. 初期状態・風・明示的な仮定を入力する` が主な編集箇所です。

- `InitialState`: 緯度、経度、高度、True Heading、TAS、機体質量、payload、燃料
- `Environment`: 気象風向 FROM、風速、地表標高 MSL
- explicit assumptions: airspeed kind の解釈、Reference Path の降下量、trim、controller gain
- numerical settings: Path 点数、時間刻み、最大 step 数

値を変えた後は、その parameter cell から下を順番に実行するか、JupyterLab の `Run > Run All Cells` を使います。上のセルに依存するため、途中のセルだけを順不同で実行しないでください。

学訓本文から得た次の意味は parameter cell に複製しません。

- Target
- Limit
- Nominal
- Initial Setting
- Control Relationship
- termination condition

これらは `ManeuverSpec` から取得します。章末 Reference Data は Notebook 冒頭で比較用に表示しますが、Guidance や Aircraft Model の入力には使用しません。

## 保存されるもの

Docker container 内の `/workspace/notebooks` はホストの `notebooks/`、`/output` はホストの `artifacts/` に bind mount しています。

| ホスト側の場所 | 内容 | Git 管理 |
| --- | --- | --- |
| `notebooks/spiral_descent_walkthrough.ipynb` | 入力セル、説明、保存したセル出力 | 対象 |
| `notebooks/miyazaki_traffic_patterns.ipynb` | RJFM master data、4 pattern、KML 出力 | 対象 |
| `notebooks/kyushu_traffic_patterns.ipynb` | 九州8空港の選択、4場周と独立Circle / 270、可視化、KML / KMZ 出力 | 対象 |
| `notebooks/nav_intercept.ipynb` | 共通の NAV 入力、合流計算、平面図 | 対象 |
| `artifacts/guided-trajectory.csv` | 1 state 1 row の時系列、単位付き列、evidence | 対象外 |
| `artifacts/guided-trajectory.kml` | 風の影響を受けた Trajectory | 対象外 |
| `artifacts/guided-reference-path.kml` | 風と独立した Reference Path | 対象外 |
| `artifacts/guided-ground-track.png` | Trajectory と Reference Path の平面比較 | 対象外 |
| `artifacts/guided-altitude-time.png` | 高度 MSL の時系列 | 対象外 |
| `artifacts/guided-trajectory-3d.png` | 3 次元比較 | 対象外 |
| `artifacts/traffic-patterns/*.kml` | RJFM の個別4 path と結合 KML | 対象外 |
| `artifacts/kyushu-traffic-patterns/*.kml` | 各空港の4場周の個別raw KMLと結合raw KML | 対象外 |
| `artifacts/kyushu-traffic-patterns/<ICAO>_TRAFFIC_PATTERNS.kmz` | 空港別の4場周と選択した独立componentを収録したKMZ | 対象外 |
| `artifacts/kyushu-traffic-patterns/KYUSHU_TRAFFIC_PATTERNS.kmz` | RJFMを含む九州8空港をまとめたKMZ（全空港出力時） | 対象外 |

Notebook のセル出力を `.ipynb` に残す場合は、JupyterLab の `File > Save Notebook` を実行します。CSV / KML / KMZ / PNG は各セルの実行時に上書きされます。

CSV の aviation-facing 列と SI 列は列名で区別します。例: `altitude_m` / `altitude_ft`、`true_airspeed_mps` / `true_airspeed_kt`、`vertical_speed_mps` / `vertical_speed_fpm`。内部計算は SI 単位です。

## Source code を変更した場合

Notebook ファイルは bind mount しているため、セルの編集は直ちに反映されます。`src/` は image build 時に copy するため、Python source や canonical data を変更した場合は image を作り直します。

```bash
docker compose build notebook
docker compose up notebook
```

## ローカル Python で起動する

Python 3.11 以上を用意し、repository root で実行します。

Linux / macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[notebook]'
.venv/bin/python -m jupyter lab --ServerApp.root_dir=notebooks
```

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[notebook]"
.\.venv\Scripts\python.exe -m jupyter lab --ServerApp.root_dir=notebooks
```

Notebook の既定出力先は repository の `artifacts/` です。`SR22_ARTIFACT_DIR` を設定した場合はその path を使用します。

## Notebook を自動検証する

Notebook を top-to-bottom で実行し、source Notebook を変更せず実行済み copy を `/tmp` に作る例です。

```bash
docker compose run --rm notebook \
  python -m jupyter nbconvert \
  --execute \
  --to notebook \
  --output /tmp/spiral-descent-executed.ipynb \
  --ExecutePreprocessor.timeout=180 \
  spiral_descent_walkthrough.ipynb
```

全回帰テストは別の軽量 image で実行します。

```bash
docker compose run --rm test
```

## よくある問題

### 8888 port が使用中

別の localhost port を指定します。

Linux / macOS:

```bash
JUPYTER_TOKEN="$(openssl rand -hex 32)" JUPYTER_PORT=8890 docker compose up notebook
```

Windows PowerShell:

```powershell
$env:JUPYTER_PORT = "8890"
$tokenBytes = [byte[]]::new(32)
[System.Security.Cryptography.RandomNumberGenerator]::Fill($tokenBytes)
$env:JUPYTER_TOKEN = [Convert]::ToHexString($tokenBytes)
docker compose up notebook
Remove-Item Env:JUPYTER_PORT
Remove-Item Env:JUPYTER_TOKEN
```

この場合、URL は `http://127.0.0.1:8890/lab?token=...` です。

### Token 付き URL が分からない

起動中の service log を表示します。

```bash
docker compose logs notebook
```

### `artifacts/` に書き込めない

Linux では最初の image build から UID / GID を指定します。

```bash
LOCAL_UID=$(id -u) LOCAL_GID=$(id -g) docker compose build notebook
LOCAL_UID=$(id -u) LOCAL_GID=$(id -g) docker compose up notebook
```

異なる UID / GID で作った既存 image が使われる場合は、同じ環境変数を付けて `docker compose build --no-cache notebook` を一度実行します。
