# Chuck Surface vs Die Bin

[English](README.md) | **繁體中文**

> **示範專案。這個 repo 裡的資料全是模擬的。** chuck 表面、量測點和 bin 都是 `chuckbin/demo.py` 產生的，純粹拿來說明分析流程，不代表任何真實機台、wafer 或產品。

在 wafer-level 測試機台上，fail 的 die 有時會集中在 wafer 的某一區。chuck 本身就可能是原因。wafer 底下某一區的表面如果有 tilt 或變形，那一區的接觸、對焦或光學耦合就可能變差。這個專案把 chuck 表面量測和 die 的 bin map 對在一起，只問一個問題：

**fail 的 die 有沒有跟著 chuck 表面的某個特性走？有的話，是跟高度、leveling 後的變形、local slope 有關，還是只是離中心遠近的問題？**

實務上還得先確認一件事：**chuck 的量測點夠密嗎？位置放對了嗎？這樣的量測答得了上面那一題嗎？**

![三種 sampling plan 的 local slope 圖](docs/images/fig_slope_maps.png)

## Demo 內容

chuck 表面是虛構的，帶一點 tilt，整體呈淺淺的碗形，右下（SE）邊緣下垂，中心到上緣（N）的中間還有一處局部凸起。300 mm wafer 上有 684 顆 die。真實 local slope 越大的地方，die 越容易 fail，另外再加少量隨機 fail，所以 fail 集中在 SE 邊緣和北側凸起周圍。

同一個表面再用三種 sampling plan 各「量」一次，每次都加一點雜訊：

| Sampling plan | 點的配置 | Demo 結果 |
|---|---|---|
| 82 點 | 中心加四圈，最外圈到 144 mm | 兩個 fail 區都抓得出來，沒有 die 落在量測範圍外 |
| 64 點 | 8 × 8 方格，範圍 ±101.5 mm | 684 顆 die 裡有 244 顆落在量測範圍外，SE 邊緣大部分都在裡面。邊緣的值是 extrapolation 出來的，整體 AUC 卻還是很好看，這種數字要當警訊看，不能當結論 |
| 30 點 | 中心加 70 mm、135 mm 兩圈 | 邊緣量得到，內圈卻剛好錯過凸起，所以那一帶 fail die 的 slope 看起來沒有比 pass die 大 |

點多不一定比較好，點放在哪裡一樣重要。64 點的方格點數比 30 點那組多，還是看不到邊緣。

![Bin map](docs/images/fig_bin_map.png)

## 分析流程

1. **表面**：先對量測點做 plane fit（這部分的 tilt 靠 leveling 就能修掉），再用 thin-plate spline 內插出通過所有量測點的曲面。接著讀出每顆 die 中心的高度，還有 leveling 後的變形和 local slope。
2. **Coverage**：有些 die 落在量測點圍出的範圍外，這些都會標出來，另外也算出每顆 die 離最近的量測點多遠，免得把 extrapolation 的值當成量測值。
3. **鑑別度**：每一項表面特性都用 AUC 和 Mann-Whitney 檢定，看 fail die 和 pass die 分不分得開。全部 die 算一次，只取量測範圍內的 die 再算一次。
4. **Fail rate 對 slope**：把 die 依 slope 分成五組，每組顆數相同，再算各組的 fail rate 和 95 % Wilson interval。
5. **Hot zone**：依方位 sector 和 radial band 算 fail rate。哪一區的 fail rate 達到整片 wafer 平均的兩倍以上，就拿各 sampling plan 的結果逐一對照。
6. **Demo 專用**：把每一組重建出來的表面跟真實表面比對。

| Fail rate 隨 local slope 上升 | 哪一項特性最能分出 fail die |
| --- | --- |
| ![Fail rate 對 slope](docs/images/fig_fail_vs_slope.png) | ![AUC](docs/images/fig_separation.png) |

看到 fail 跟 slope 有關聯，只知道該往哪裡查，原因還沒確定。下一步一定要做獨立驗證，例如把 hot zone 那一區的 chuck 再量一次，或把同一片 wafer 轉個角度再測一次。

## 怎麼跑

需要 Python 3.9 以上。

```
pip install -r requirements.txt
python -m chuckbin demo --open
```

Windows 上直接雙擊 `run_demo.bat` 就可以。Demo 會把模擬的輸入檔寫到 `demo_output/demo_data/`，報告（`report.html`、`report.md`）、圖和每顆 die 的資料表則寫到 `demo_output/`。

## 用自己的資料

這個專案只讀**事先定義好的格式**，bin 資料和 chuck 量測點各有一種。測試機或量測機台匯出的真實資料，要先轉成這些格式。格式和座標系怎麼定，用在真實產品前還有哪些事要先講定，都寫在 [docs/DATA_FORMAT.zh-TW.md](docs/DATA_FORMAT.zh-TW.md)，template 放在 [`templates/`](templates)。

```
python -m chuckbin check   --points points.csv --bins bins.csv --wafer-spec wafer_spec.json
python -m chuckbin analyze --points cold.csv hot.csv --bins bins.csv --wafer-spec wafer_spec.json --out results --open
```

`--points` 一次給好幾個檔時，結果會並排比較，例如兩種 sampling plan，或同一個 chuck 在冷、熱兩種狀態下的量測。die map 檔（`--die-map`）可給可不給，沒給就依 wafer spec 自動產生。

## 專案結構

```
chuckbin/
  io.py        輸入格式與檢查
  wafer.py     依 wafer spec 產生 die map
  surface.py   plane fit、thin-plate spline 表面、local slope、coverage
  analysis.py  每顆 die 的資料表、AUC 與檢定、依 slope 分組的 fail rate、hot zone
  plots.py     圖表
  report.py    Markdown 與 HTML 報告
  pipeline.py  對一組或多組 chuck 量測跑完整分析
  demo.py      模擬的表面、sampling plan 和 bin
docs/          資料格式說明、圖
templates/     輸入檔 template
tests/         pytest 測試
```

測試用 `python -m pytest` 跑。

## 關於

這個專案由 Vic Tu 撰寫，用來示範一種分析方法。開發過程有 AI 輔助，採 MIT License 授權。
