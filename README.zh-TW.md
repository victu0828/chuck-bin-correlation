# Chuck Surface vs Die Bin

[English](README.md) | **繁體中文**

> **示範專案。這個 repo 裡的資料全是模擬的。** chuck 表面、量測點和 bin 都是 `chuckbin/demo.py` 產生的，純粹拿來說明分析流程，不代表任何真實機台、wafer 或產品。

在 wafer-level 測試機台上，fail 的 die 有時會集中在 wafer 的某一區。chuck 本身就可能是原因。wafer 底下某一區的表面如果有 tilt 或變形，那一區的接觸、對焦或光學耦合就可能變差。這個專案把 chuck 表面量測和 die 的 bin map 對在一起，只問一個問題：

**fail 的 die 有沒有跟著 chuck 表面的某個特性走？有的話，是跟高度、leveling 後的變形、local slope 有關，還是只是離中心遠近的問題？**

電光測試的 prober 上，fail 還分好幾種，所以這一題要拆開問。**電性 fail 和光學 fail 跟的是不是不同的表面特性？** 電性 fail 跟著高度走，指向 Z（接觸）的問題。光學 fail 跟著 local slope 走，指向角度（耦合）的問題。說明在[電性 bin 與光學 bin](#電性-bin-與光學-bin)。

實務上還得先確認一件事：**chuck 的量測點夠密嗎？位置放對了嗎？這樣的量測答得了上面那一題嗎？**

![三種 sampling plan 的 local slope 圖](docs/images/fig_slope_maps.png)

## 電性 bin 與光學 bin

Wafer-level 的電光測試（例如 silicon photonics 或 co-packaged optics）每顆 die 要測兩種。一種是讀電，透過 probe card 下針量電性。另一種是測光，光經過 fiber array 耦合進 die 上的 grating coupler。die fail 的時候，bin 會記下是哪一種測試沒過。這兩類 bin 指向的 chuck 問題不一樣。

| Bin 種類 | 哪裡沒過 | 預期會跟著哪個表面特性 | 指向哪種 chuck 問題 | 從哪裡開始修 |
|---|---|---|---|---|
| 電性 bin（讀電有問題） | 讀電沒過，例如 open、接觸電阻偏高、讀值超出 limit | leveling 後的高度（signed distortion），主要看低的地方，跟 slope 的關係小很多 | **Z / 接觸。** 表面低於 leveling 平面的地方，probe 吃到的 overdrive 變少，接觸可能 open 或電阻變大。表面偏高的地方，overdrive 會變多。 | leveling、chuck 平面度、overdrive 設定 |
| 光學 bin（找不到光，"light not found"） | 光學 alignment 搜尋時找不到夠強的光，鎖不住 | 先看 leveling 後的 local slope，高度（fiber 到晶片的間距）的影響比較弱 | **角度 / 耦合。** 局部的 tilt 會改變光打到 grating coupler 的角度。 | chuck 的局部平坦度、光學架構的角度 budget |

**為什麼測光對角度敏感。** Grating coupler 只在設計角度附近耦合得好。入射角、grating 週期和波長要滿足 phase matching 條件，光才進得了 waveguide。chuck 局部有 tilt 時，die 跟著歪，這個傾角直接加在入射角上，耦合的 peak 就跟著偏移。測試波長固定的情況下，歪掉的 die 耦合進去的光比較少。alignment 搜尋通常只移動 fiber array 的位置，角度不動，所以 die 歪得夠多時，搜尋到的光太弱，結果就是「找不到光」。probe 的接觸則相反，受高度的影響遠大於角度。

**為什麼要分開分析。** 光學 fail 和電性 fail 如果共用一個「fail」標籤，兩邊的訊號會互相稀釋。有些電性 fail 落在平坦但偏低的地方，會沖淡光學 fail 跟 slope 的關聯。有些光學 fail 落在陡但偏高的地方，也會沖淡電性 fail 跟高度的關聯。分開以後，每一類各自跟 pass die 比，答案就變成「這是高度問題」或「這是角度問題」，兩種答案的修法不同。下面的 demo 裡，只看光學 fail 時 local slope 的 AUC 是 0.95，全部 fail 混在一起只剩 0.84。

**怎麼宣告 fail group。** 在 wafer spec 裡加 `fail_groups` 就可以。沒放進任何 group 的 fail bin，會歸到 `other` 分析。沒寫 `fail_groups` 時，行為跟 v0.1 一樣，所有 fail bin 當成同一組。

```json
"pass_bins": [1],
"fail_groups": {"optical": [3, 4], "electrical": [5, 6]}
```

Group 名稱可以自己取，分析不會從名稱推任何假設。報告會列出每個 group 最能跟 pass die 分開的是哪一項表面特性，也會標明這一項屬於 slope（角度）、高度（Z）還是位置（邊緣或中心）。細節在 [docs/DATA_FORMAT.zh-TW.md](docs/DATA_FORMAT.zh-TW.md#fail-groups)。

**注意事項。** 上表列的對應關係是預期的機制，要拿資料去驗證，還不能當結論。同一個 bin 也可能有別的原因，例如 probe card 磨耗或髒污、fiber array 損傷、元件本身的 defect、alignment 或光學檢查出問題。chuck 上有些地方又低又陡，像下垂的邊緣，高度和 slope 會一起變大，兩項都分得出 fail。這時候要看高度和 slope 結果不一致的地方，資訊在那裡。Group 裡的 die 太少時，interval 會很寬，排名只能當參考。

## Demo 內容

chuck 表面是虛構的，帶一點 tilt，整體呈淺淺的碗形，右下（SE）邊緣下垂，中心到上緣（N）的中間還有一處局部凸起。300 mm wafer 上有 684 顆 die。v0.2 起，demo 照電光測試回報的方式模擬三種 fail。

- **Bin 3，光學「找不到光」**（30 顆）：真實 local slope 越大的地方越容易出現。這些 die 落在北側凸起的斜坡上，還有 SE 下垂區陡峭的外緣。
- **Bin 5，電性讀值 fail**（29 顆）：真實表面低於 leveling 平面的地方比較容易出現。這些 die 落在 SE 下垂區最深的地方，少數落在其他邊緣略低的位置。
- **Bin 7，隨機 fail**（10 顆）：跟表面無關，歸到 `other` 分析。

模擬時先做讀電，所以讀電沒過的 die 就算測光也會 fail，拿到的還是 bin 5。slope 和高度多容易造成 fail，是 demo 自己訂的。真實的敏感度要看 coupler 設計、probe card 和 test recipe。Demo 的 wafer spec 宣告了 `"fail_groups": {"optical": [3], "electrical": [5]}`，分析本身不知道哪一項表面特性造成哪一組 fail。

![依 fail group 上色的 bin map](docs/images/fig_bin_map.png)

同一個表面再用三種 sampling plan 各「量」一次，每次都加一點雜訊。AUC 等於 0.5 表示完全分不開。遠低於 0.5 表示 fail die 的值比較*低*，所以 0.05 和 0.95 的鑑別度一樣強。

| Sampling plan | 點的配置 | 光學 fail：local slope 的 AUC | 電性 fail：signed distortion 的 AUC | 全部 fail 一起算：local slope / signed distortion 的 AUC | Demo 結果 |
|---|---|---|---|---|---|
| 82 點 | 中心加四圈，最外圈到 144 mm | 0.95 | 0.05 | 0.84 / 0.31 | 兩種 fail 都抓得出來，光學 fail 跟著 slope 走，電性 fail 落在低的地方。沒有 die 落在量測範圍外 |
| 64 點 | 8 × 8 方格，範圍 ±101.5 mm | 0.95 | 0.05 | 0.85 / 0.27 | 684 顆 die 裡有 244 顆落在量測範圍外，SE 邊緣大部分都在裡面，29 顆電性 fail 也有 25 顆在裡面。邊緣的值是 extrapolation 出來的，AUC 卻還是很好看，這種數字要當警訊看，不能當結論 |
| 30 點 | 中心加 70 mm、135 mm 兩圈 | 0.80 | 0.05 | 0.77 / 0.22 | 邊緣量得到，內圈卻剛好錯過凸起。那一帶 11 顆光學 fail 的 local slope 中位數是 0.046 mrad，pass die 是 0.040 mrad |

從這張表可以看出三件事。

1. **每種 fail 各跟各的特性。** 每一種 sampling plan 裡，最能分出光學 fail 的都是 local slope（角度），最能分出電性 fail 的都是高度類的特性（signed distortion 或 height，兩者只差一個 leveling 平面）。隨機的 bin 7 在每一種 plan 裡都找不到明確的鑑別特性。
2. **混在一起，兩邊都變模糊。** 全部 fail 一起算時，local slope 的 AUC 是 0.84，分開算是 0.95。signed distortion 的 AUC 是 0.31，分開算是 0.05。用 30 點那組時，全部 fail 一起算最強的鑑別特性甚至換成 signed distortion，所以混在一起的標籤分不出問題在高度還是角度。
3. **高度和 slope 可能一起出現。** 電性 fail 的 local slope AUC 也有 0.90（82 點），因為 SE 下垂區又低又陡。要靠凸起那一區才分得開。凸起的斜坡很陡，頂部卻是偏高的，那裡有光學 fail，沒有電性 fail。

點多不一定比較好，點放在哪裡一樣重要。64 點的方格點數比 30 點那組多，還是看不到邊緣，電性 fail 偏偏就在邊緣。

各 sampling plan 下，哪一項表面特性最能分出每一種 fail：

![各 fail group 的 AUC](docs/images/fig_group_separation.png)

leveling 後的 signed distortion，每種 fail 用不同形狀標示。藍色區域低於 leveling 平面，probe card 在那裡吃到的 overdrive 比較少：

![Distortion 圖](docs/images/fig_distortion_maps.png)

每種 fail 的 fail rate 對 local slope、對 signed distortion 的變化：

![各 fail group 的 fail rate 對 local slope、對 signed distortion](docs/images/fig_group_fail_rates.png)

## 分析流程

1. **表面**：先對量測點做 plane fit（這部分的 tilt 靠 leveling 就能修掉），再用 thin-plate spline 內插出通過所有量測點的曲面。接著讀出每顆 die 中心的高度，還有 leveling 後的變形（distortion，有正負號的值和大小都算）和 local slope。
2. **Coverage**：有些 die 落在量測點圍出的範圍外，這些都會標出來，另外也算出每顆 die 離最近的量測點多遠，免得把 extrapolation 的值當成量測值。
3. **鑑別度**：每一項表面特性都用 AUC 和 Mann-Whitney 檢定，看 fail die 和 pass die 分不分得開。全部 die 算一次，只取量測範圍內的 die 再算一次。
4. **各 fail group 分開看**（有宣告 `fail_groups` 時）：每個 group 各自跟 pass die 比，其他 group 的 fail 先拿掉。鑑別度、fail rate 曲線和 hot zone 都重做一次，再指出每個 group 最有鑑別力的特性。p < 0.01 才算明確。
5. **Fail rate 對 slope、對 distortion**：把 die 分成五組，每組顆數相同，再算各組的 fail rate 和 95 % Wilson interval。
6. **Hot zone**：依方位 sector 和 radial band 算 fail rate。哪一區的 fail rate 達到整片 wafer 平均的兩倍以上，就拿各 sampling plan 的結果逐一對照。
7. **Demo 專用**：把每一組重建出來的表面跟真實表面比對。

全部 fail 一起看，跟 v0.1 相同：

| Fail rate 對 local slope | 哪一項特性最能分出 fail die |
| --- | --- |
| ![Fail rate 對 slope](docs/images/fig_fail_vs_slope.png) | ![AUC](docs/images/fig_separation.png) |

看到 fail 跟某一項表面特性有關聯，只知道該往哪裡查，原因還沒確定。下一步一定要做獨立驗證，例如把 hot zone 那一區的 chuck 再量一次、把同一片 wafer 轉個角度再測一次，或換一張 probe card、換一組 fiber array。

## 怎麼跑

需要 Python 3.9 以上。

```
pip install -r requirements.txt
python -m chuckbin demo --open
```

Windows 上直接雙擊 `run_demo.bat` 就可以。Demo 會把模擬的輸入檔寫到 `demo_output/demo_data/`，報告（`report.html`、`report.md`）、圖和每顆 die 的資料表則寫到 `demo_output/`。每顆 die 的資料表裡有 `fail_group` 欄位。

## 用自己的資料

這個專案只讀**事先定義好的格式**，bin 資料和 chuck 量測點各有一種。另外要一份 wafer spec，寫明哪些 bin 算 pass，也可以再寫明哪些 fail bin 屬於電性、哪些屬於光學。測試機或量測機台匯出的真實資料，要先轉成這些格式。格式和座標系怎麼定，用在真實產品前還有哪些事要先講定，都寫在 [docs/DATA_FORMAT.zh-TW.md](docs/DATA_FORMAT.zh-TW.md)，template 放在 [`templates/`](templates)。

```
python -m chuckbin check   --points points.csv --bins bins.csv --wafer-spec wafer_spec.json
python -m chuckbin analyze --points cold.csv hot.csv --bins bins.csv --wafer-spec wafer_spec.json --out results --open
```

`--points` 一次給好幾個檔時，結果會並排比較，例如兩種 sampling plan，或同一個 chuck 在冷、熱兩種狀態下的量測。die map 檔（`--die-map`）可給可不給，沒給就依 wafer spec 自動產生。`check` 還會列出資料裡的 bin 各落在哪個 fail group。

## 專案結構

```
chuckbin/
  io.py        輸入格式與檢查
  wafer.py     依 wafer spec 產生 die map
  surface.py   plane fit、thin-plate spline 表面、local slope、coverage
  analysis.py  每顆 die 的資料表、fail group、AUC 與檢定、fail rate 曲線、hot zone
  plots.py     圖表
  report.py    Markdown 與 HTML 報告
  pipeline.py  對一組或多組 chuck 量測跑完整分析
  demo.py      模擬的表面、sampling plan 和 bin（光學、電性、隨機）
docs/          資料格式說明、圖
templates/     輸入檔 template
tests/         pytest 測試
```

測試用 `python -m pytest` 跑。

## 關於

這個專案由 Vic Tu 撰寫，用來示範一種分析方法。開發過程有 AI 輔助，採 MIT License 授權。版本紀錄在 [CHANGELOG.md](CHANGELOG.md)。
