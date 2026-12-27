# sr22-course-simulator

Cirrus SR22 を対象に、航空大学校の訓練で扱う飛行経路・飛行入力・風・機体性能を結び付け、3 次元軌跡と必要な飛行入力を計算・可視化するためのシミュレータです。

このプロジェクトは、完全な 6-DoF Flight Dynamics Simulator を再現することを主目的にしません。訓練で直接扱う `Pitch`、`Bank`、`PWR`、`Flap`、学生訓練実施要領の本文に規定された課目の目的・諸元・修正要領、SR22 飛行規程第 5 章の性能データを組み合わせる **performance-based / quasi-steady simulator** を目指します。

## まず Notebook で動かす

Jupyter / Notebookを主たるinteractive workflowとし、条件変更・可視化・exportまでNotebookから行います。CLIはbatch / automation / validation向けの補助interfaceです。CLIだけ実装してNotebookから利用できない状態を通常の完成形とはしません。

九州8空港の通常Traffic Patternには [`kyushu_traffic_patterns.ipynb`](notebooks/kyushu_traffic_patterns.ipynb) を使います。parameter cellでRJFM / RJFS / RJFO / RJFK / RJFT / RJFG / RJFU / RJFCを選び、4場周の高度・降下開始・preferred metadata、5つの独立Circle / 270、平面図・高度profileを確認してKML / KMZを出力します。`EXPORT_ALL_AIRPORTS=True` で8空港の個別KMZと `KYUSHU_TRAFFIC_PATTERNS.kmz` をまとめて生成できます。

Docker が使える Linux では、repository root で次を実行します。

```bash
mkdir -p artifacts
JUPYTER_TOKEN="$(openssl rand -hex 32)" LOCAL_UID=$(id -u) LOCAL_GID=$(id -g) docker compose up --build notebook
```

macOS の Docker Desktop では `LOCAL_UID` / `LOCAL_GID` を省略します。

```bash
JUPYTER_TOKEN="replace-with-a-strong-random-secret" docker compose up --build notebook
```

Windows PowerShell では、暗号学的乱数からtokenを生成します。

```powershell
$tokenBytes = [byte[]]::new(32)
[System.Security.Cryptography.RandomNumberGenerator]::Fill($tokenBytes)
$env:JUPYTER_TOKEN = [Convert]::ToHexString($tokenBytes)
docker compose up --build notebook
```

Notebook の entrypoint は起動時に `JUPYTER_TOKEN` の非空を検査してJupyterLabを起動します。強いランダム値を指定してください。test・simulator の実行や image build には token は不要です。起動ログの `http://127.0.0.1:8888/lab?token=...` をブラウザで開き、`spiral_descent_walkthrough.ipynb` を選びます。Notebook の `### 2. 初期状態・風・明示的な仮定を入力する` で条件を編集し、上から順に実行してください。通常Composeの既定は `JUPYTER_HOST=127.0.0.1` です。Windows/WSL host accessが必要な場合は `compose.host.yaml` を併用できますが、これはJupyterを全interfaceへbindするため、TLS終端済みreverse proxyの背後でのみ運用してください。

宮崎空港の経路を確認する場合は `miyazaki_traffic_patterns.ipynb` を選びます。RWY／LEFT・RIGHTごとに、Circle／270を含まない通常場周本体と、Before Downwind、Middle Downwind、Before BaseのCircle、Before Downwind/Baseの270を独立Pathとして生成します。5個のBooleanは相互に独立し、ONにしたPathを同一KML内の別Placemarkへ追加します。通常場周は110 kt・22° Bankの90° Downwind/Base turnを使用し、Base開始と同時に降下します。提示KMLのShort DownwindとRWY27 Entryを座標・高度変更なしで追加し、そのCircle半径だけを110 kt・22° Bankの約808.22 mへ置き換えて表示・出力します。KMLはGoogle Earth向けのabsolute altitude、100%不透明・幅1.0の線、地面まで約10%不透明の塗りつぶしを持ち、NotebookからRWY 09とRWY 27の線色・塗り色を個別に設定できます。詳しい定義は [Airport Traffic Pattern and Independent Turn Reference Paths](docs/traffic-patterns.md) を参照してください。

結果は repository の `artifacts/` に保存されます。

```text
artifacts/
├─ guided-trajectory.csv       各時刻の状態量と根拠ラベル
├─ guided-trajectory.kml       風の影響を受けた実軌跡
├─ guided-reference-path.kml   風と独立した基準経路
├─ guided-ground-track.png     平面経路
├─ guided-altitude-time.png    高度の時系列
└─ guided-trajectory-3d.png    3 次元表示
```

Notebook の編集内容は `notebooks/spiral_descent_walkthrough.ipynb` に保存されます。生成物を入れる `artifacts/` は Git 管理対象外です。詳しい手順とトラブルシューティングは [Notebook Workflow](docs/notebook-workflow.md) を参照してください。

## どこを編集・確認するか

| 目的 | 場所 | 保存先 / 反映方法 |
| --- | --- | --- |
| 初期状態、風、明示的な仮定を変えて試す | `notebooks/spiral_descent_walkthrough.ipynb` の parameter cell | Notebook の表示と `artifacts/` |
| 課目本文由来の意味を確認・修正する | `src/sr22_course_simulator/maneuver/` | test 後に image を再 build |
| 機体応答・積分処理を変更する | `src/sr22_course_simulator/aircraft/`、`simulation/`、`guidance/` | test 後に image を再 build |
| POH の canonical data を追加する | `src/sr22_course_simulator/data/poh/canonical/` | node 再現・範囲外拒否 test を追加 |
| 数値の時系列を確認する | `artifacts/guided-trajectory.csv` | 単位は列名に明記 |
| 3D 経路を確認する | `artifacts/*.kml` | Reference Path と Trajectory は別ファイル |
| 九州8空港・32場周を確認・出力する | `notebooks/kyushu_traffic_patterns.ipynb` | `artifacts/kyushu-traffic-patterns/*.kml`, `*.kmz` |
| RJFM Short Downwind等を確認する | `notebooks/miyazaki_traffic_patterns.ipynb` | `artifacts/traffic-patterns/*.kml` |

## 目的

主に次を扱います。

- 環境と飛行入力から航空機の 3 次元軌跡を計算する。
- 各課目・各空港の基準経路を純粋な幾何学として生成し、KML 等へ出力する。
- 基準経路と環境から、その経路・諸元を維持するために必要な `Pitch` / `Bank` / `PWR` / `Flap` を計算・可視化する。
- 無風時と風あり時で各訓練課目の軌跡を比較する。
- NAV の変針、風力三角形、Cut Angle、Intercept、飛行時間を計算する。
- 将来的に MSM 予想風や実飛行データと接続する。

## 重要な設計原則

### 学訓 Reference Data はモデルの基準ではない

航空大学校「学生訓練実施要領 単発事業用課程」本文は、Power Setting と Pitch Attitude を「所望の諸元を得るためのおおよその目安」と位置付け、重量・外部環境によって変化するとしています。

第 4 章・第 5 章末尾の `Reference Data` についても、Pitch / Power は概ね標準大気での値で、重量・気温・高度等によって変化し、Reference に合わせようとして計器に集中しないよう注意されています。

したがって本プロジェクトでは、**課目そのものは学訓本文から定義**します。

```text
学訓本文
├─ 課目の目的
├─ 手順 / Phase
├─ 維持すべき諸元
├─ 修正に用いる入力
├─ 経路・地上目標との関係
├─ Limit / 最低高度
└─ 終了条件
```

章末 `Reference Data` は次の用途に限定します。

- solver の初期推定値
- UI 上の参考値
- 計算結果との比較
- sanity check
- 原資料の追跡

Reference Data の行だけから課目や機体モデルを構築してはいけません。

## ソースの役割

単純な「優先順位」ではなく、資料ごとに役割を分けます。

### 学生訓練実施要領 本文

**訓練課目の定義・操作思想・目標・修正要領・安全条件**の根拠です。

例えば Basic Flight 本文は、基本的に高度修正を Pitch、速度修正を Power で行うことを明示しています。こうした「何を何で Control するか」をモデルへ直接反映します。

### SR22 型式証明飛行規程 / POH

**航空機の性能・限界・性能表**の根拠です。

第 5 章 Performance Data を機械可読化し、資料が持つ軸の範囲内で多次元補間を行い、Aircraft / Performance Model の主要な定量データとして使用します。

### 解析的な物理・幾何

POH と学訓を接続するため、根拠が明確な関係を使用します。

例:

- coordinated turn の旋回率・旋回半径
- wind vector と air / ground velocity の合成
- 座標・経路幾何
- fuel burn と weight propagation

### 学訓 Reference Data

**参考値のみ**です。本文に規定された諸元・操作関係を上書きしません。

## 2 つの主要 Workflow

### Forward Simulation

操縦者側から飛行入力を直接与え、その結果を求めます。

```text
Initial Aircraft State
        +
Environment
        +
Flight Input
        |
        v
Aircraft / Performance Model
        |
        v
Trajectory
```

基本 Flight Input:

- Pitch
- Bank
- PWR
- Flap

Heading は通常の連続入力ではなく状態量です。`Initial Heading` は Initial State、`Target Heading` や `Target Altitude` は必要に応じて Goal / Termination Condition として扱います。

### Procedure / Path-driven Guidance

課目本文または Reference Path が要求する経路・諸元を、現在の環境下で維持するための入力を求めます。

```text
ManeuverSpec / ReferencePath
          +
Environment
          +
AircraftModel
          |
          v
Guidance Solver
          |
          v
Pitch / Bank / PWR / Flap
          |
          v
Forward Simulation
          |
          v
Simulated Trajectory
```

Reference Path は「本来維持したい地上経路」で、風によって移動させません。風によって変わるのは、その Path を維持するための機首方位・Bank・その他の入力と実軌跡です。

## Aircraft State と Environment

### Initial State

少なくとも次を持ちます。

- Position
- Altitude
- Heading
- Airspeed
- Initial loading / non-fuel weight
- Initial fuel

### Dynamic Aircraft State

飛行中に更新します。

- Position / Altitude
- Heading / Track
- Airspeed / GS / VS
- Pitch / Bank / PWR / Flap
- Fuel remaining / fuel burned
- Current weight

Weight は Environment ではありません。初期搭載状態と燃料から初期重量を求め、燃料消費に応じて飛行中の Weight を変化させます。

### Environment

- Wind
- Temperature
- Pressure / Pressure Altitude
- 将来: 位置・高度・時刻依存の気象場

## 現在の機体構成前提

- 対象は SR22。
- 固定脚として扱い、Gear を可変状態・入力にしない。
- 航空大学校での対象機構成として Nose Wheel Pant / Fairing は常時取り外し状態を前提とする。
- 通常課目では coordinated flight を仮定する。
- Rudder / sideslip は通常入力にしない。
- Forward Slip 等の意図的 sideslip は将来拡張とする。

## POH 多次元補間

POH 第 5 章の補間は Aircraft Model の中心技術です。

- 元表を canonical data として保存する。
- 元表の node は正確に再現する。
- 高度・温度 / ISA deviation・PWR・Weight・Configuration 等、**実際に資料が持つ軸のみ**を使用する。
- 原則として外挿しない。
- 補間値と元表値を区別する。
- 複数の表を結合する場合は、成立条件・定義・単位が整合することを確認する。

POH の補間から得られる性能値と、学訓本文の Target / Control Relationship、旋回・風等の解析式を組み合わせて軌跡を解きます。

任意の `Pitch × Bank × PWR × Flap` に対して資料が十分でない場合、滑らかな数値を捏造せず、その operating region を unsupported / assumption-required として扱います。

## ドキュメント

- [Architecture](docs/architecture.md)
- [Modeling Policy](docs/modeling.md)
- [Maneuver Specification](docs/maneuver-specification.md)
- [Data Sources and Interpolation](docs/data-sources.md)
- [Validation](docs/validation.md)
- [Notebook Workflow](docs/notebook-workflow.md)
- [Airport Make-Circle Traffic-Pattern Reference Paths](docs/traffic-patterns.md)
- [Roadmap](docs/roadmap.md)
- [Agent Rules](AGENTS.md)

## 現在の実装

初回の共通基盤と Spiral Descent 最小実用版を Python package として実装済みです。

- SI 単位、地理座標、`InitialState` / `AircraftState` / `Trajectory`
- `FlightInput = Pitch / Bank / PWR / Flap`（Gear / Rudder なし）
- `NoWind` / `ConstantWind`、気象風向 FROM convention、交換可能な Wind Provider
- mass-based loading、fuel burn、飛行中の weight propagation
- narrative の Target / Limit / Nominal / Initial Setting / Control Relationship / Path / Phase / Termination と Advisory Reference の型分離
- canonical POH table、strict JSON loader、N 次元 multilinear interpolation、source-domain 外拒否、provenance / applicability metadata
- direct-input Forward Simulation と、別 API の Spiral Descent Guidance Simulation
- wind-independent `ReferencePath` と time-indexed `Trajectory`
- 2D Ground Track、Altitude-Time、3D plot helper（Matplotlib は optional）
- Trajectory の CSV export、Trajectory / Reference Path の KML 3D LineString export
- AIP転記値を保持する`AirportSpec` / `RunwaySpec`、ARP非依存のRWY Center Point、RJFMの4本のMake-Circle Traffic Patternと高度付きGoogle Earth KML

### NAV 直線レグと風力三角形

`NavLeg(start, end)` は 2 点の `GeoPosition` から、既存の局地 ENU 近似で水平距離と真航路角（True Course）を求めます。風を変えてもこの地上経路は変わりません。TAS と風の水平成分をレグ全体で一定として、機体性能モデルや時間積分を使わずに計算できます。

```python
from sr22_course_simulator import GeoPosition
from sr22_course_simulator.environment import ConstantWind
from sr22_course_simulator.geometry import displace_position
from sr22_course_simulator.nav import NavLeg
from sr22_course_simulator.units import (
    knots_to_metres_per_second, metres_per_second_to_knots, radians_to_degrees,
)

start = GeoPosition(31.0, 131.0)
leg = NavLeg(start, displace_position(start, east_m=0, north_m=1852))
wind = ConstantWind.from_meteorological_knots(from_direction_deg_true=90, speed_kt=60)
result = leg.solve(true_airspeed_mps=knots_to_metres_per_second(100), wind=wind.vector)
triangle = result.triangle
print(leg.distance_m, radians_to_degrees(leg.course_true_rad))  # 約 1852 m、000°T
print(radians_to_degrees(triangle.wca_rad))                    # 約 +36.87°
print(radians_to_degrees(triangle.required_heading_true_rad))  # 約 036.87°T
print(metres_per_second_to_knots(triangle.ground_speed_mps))   # 80 kt
print(result.ete_s)                                            # 45 秒
```

- Course・Track・Heading は真北から時計回りのラジアン（0 以上 2π 未満）です。磁気偏差は適用しません。WCA は目標 Track から必要な Heading への最短の角度差で、右が正、左が負です。
- 風向はシミュレータと共通の気象風 FROM です。例の東風は西へ吹き、機首を右へ向けて補正します。`WindProvider.velocity_at(position, altitude_m, time_s)` で取得した `WindVector` も使えます。鉛直成分は計算に含めません。
- Track が既知なら `sr22_course_simulator.nav.solve_heading_for_ground_track(desired_track_true_rad=..., true_airspeed_mps=..., wind=...)` で風力三角形だけを解けます。レグの ETE は距離 ÷ GS です。
- 距離ゼロや無効な TAS は `ValidationError`、横風成分の大きさが TAS を超える場合や進行方向の GS が正にならない場合は `UnsupportedModelError` になります。斜めの航路への投影や風速の再合成では、TAS の浮動小数点間隔の 16 倍以内の差を丸め誤差として扱います。

### NAV Cut Angle

[共通 Notebook](notebooks/nav_intercept.ipynb) の入力セルを編集して上から実行すると、合流点・距離・飛行時間と平面図を確認できます。[JupyterLab の操作手順](docs/notebook-workflow.md#nav-cut-angle)も参照してください。以下は架空の例で、実運航の判断には使用できません。

```python
import math
from sr22_course_simulator import GeoPosition
from sr22_course_simulator.environment import ConstantWind
from sr22_course_simulator.nav import NavLeg, solve_intercept
from sr22_course_simulator.units import knots_to_metres_per_second

leg = NavLeg(GeoPosition(10, 20), GeoPosition(10.070, 20.070))
cut = solve_intercept(
    reference_leg=leg, cut_start=GeoPosition(10.025, 19.995),
    cut_angle_rad=math.radians(30), true_airspeed_mps=knots_to_metres_per_second(100),
    wind=ConstantWind.from_meteorological_knots(from_direction_deg_true=120, speed_kt=20).vector,
)
print(math.degrees(leg.course_true_rad), math.degrees(cut.triangle.desired_track_true_rad))
print(cut.intercept, cut.distance_m, cut.ete_s)  # 約 107.1 秒
```

Cut Angle は基準レグの真航路角から合流までの対地航跡へ測ります。時計回りが正（左側から合流）、反時計回りが負（右側から合流）で、絶対値は 0° 超 180° 未満です。風による WCA・TH・GS は上の直線レグと同じ `triangle` から取得できます。

既定では両端を含むレグ上への合流だけを許可し、`extend_course=True` で終点の先も許可します。平行、すでに航路上、進行方向の後方、許可範囲外の交点は `ValidationError` になります。旋回時間は含みません。

### Source coverage

原資料を確認し、次を実装へ反映しています。

- 学生訓練実施要領 改正19、Chapter 5 Spiral Descent 本文 5-(34)〜5-(35)：110 kt、Entry 約 10% PWR、Pitch による速度 Control、Bank 45° / 最大 55°、Pylon / Drift correction、720°、Recovery
- 同 5-(1)：最低訓練高 AGL 2,000 ft
- 同 5-(49)：Reference Data row を `AdvisoryReference` としてのみ保持
- SR22 G6 型式証明飛行規程 P/N 13772-006J、Chapter 5 p.5-32：2,000 ft / 2500 RPM cruise slice の canonical source nodes

PDF 自体は repository に含めません。

重要な model gap として、確認した POH Chapter 5 には 110 kt / 約 10% PWR / Bank 45〜55° の Spiral Descent を定義する descent performance table がありません。したがって package はこの領域を source-backed SR22 performance として扱いません。実行例は caller-supplied の `AssumedSteadyPointProvider` と固定迎角 closure を使用し、すべて `assumed` として明示します。

## ローカルで Notebook を使う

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

表示された URL を開きます。Notebook の既定出力先は repository の `artifacts/` です。

## Test

```bash
python3 -m pip install -e .
python3 -m unittest discover -s tests -v
```

Docker の test target で実行する場合:

```bash
docker compose run --rm test
```

## 1 回だけ CLI で実行する

Guidance demo を実行し、KML を `artifacts/guided-spiral.kml` に保存します。

Linux / macOS:

```bash
mkdir -p artifacts
LOCAL_UID=$(id -u) LOCAL_GID=$(id -g) docker compose run --rm simulator
```

Windows PowerShell:

```powershell
New-Item -ItemType Directory -Force artifacts | Out-Null
docker compose run --rm simulator
```

ローカル install 後は同じ demo を直接実行できます。出力は assumption-dependent であり、POH-validated descent prediction ではありません。

```bash
sr22-spiral-demo --mode guided --kml artifacts/guided-spiral.kml
```

Direct-input experiment:

```bash
sr22-spiral-demo --mode forward --calm --kml artifacts/forward-spiral.kml
```

Python API では `simulate_forward(...)` は ManeuverSpec を受け取らず、`simulate_guided_spiral_descent(...)` は narrative-derived `ManeuverSpec` と別オブジェクトの `PylonSpiralPath` を受け取ります。この分離により、固定入力実験を公式課目の再現として誤表示しません。

`PYTHON_VERSION`、`LOCAL_UID`、`LOCAL_GID`、`JUPYTER_HOST`、`JUPYTER_PORT` は Compose の環境変数として上書き可能です。Notebook 起動時の `JUPYTER_TOKEN` は強い非空の値が必須です。通常Composeの`JUPYTER_HOST`既定値は `127.0.0.1` です。Windows/WSL host access向けの`compose.host.yaml`はJupyterを全interfaceへ公開するため、TLS終端済みreverse proxyの背後に限定してください。`PYTHON_VERSION` が解決する interpreter は Python 3.11 以上でなければならず、それ未満では image build が明示的に失敗します。Container は非root userで動作し、PDF原資料をimageに含めません。Matplotlib / Jupyter はnotebook imageにだけ含め、CLI runtime imageには含めません。
