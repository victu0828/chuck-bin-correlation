# Chuck Surface vs Die Bin

[English](README.md) | **繁體中文**

> **示範專案。這個 repo 裡的資料全部是模擬資料。** chuck 表面、量測點和 bin 都由 `chuckbin/demo.py` 產生，只用來說明分析在做什麼，跟任何真實機台、wafer 或產品都無關。

在 wafer-level 測試機台上，fail 的 die 有時會集中在 wafer 的某一區。chuck 本身是可能的原因之一：wafer 底下某一區的表面如果有 tilt 或變形，那一區的接觸、對焦或光學耦合就可能變差。這個專案把 chuck 表面量測和 die 的 bin map 對在一起，只問一個問題：

**fail 的 die 有沒有跟著 chuck 表面的某個特性走？有的話是哪一個：高度、leveling 後的變形、local slope，還是單純跟離中心的距離有關？**

實務上還有一題要先問：**chuck 量得夠不夠密、點的位置對不對，夠不夠回答上面那一題？**

![三種 sampling plan 的 local slope 圖](docs/images/fig_slope_maps.png)

## Demo 內容

chuck 表面是虛構的：有一點 tilt，有一個淺淺的碗形，右下（SE）邊緣下垂，中心到上緣（N）的中點還有一處局部凸起。300 mm wafer 上有 684 顆 die。真實 local slope 越大的地方，die 越容易 fail，另外再加少量隨機 fail，所以 fail 集中在 SE 邊緣和北側凸起周圍。

同一個表面再用三種 sampling plan「量」一次，各加一點雜訊：

| Sampling plan | 點的配置 | Demo 結果 |
|---|---|---|
| 82 點 | 中心加四圈，最外圈到 144 mm | 兩個 fail 區都抓得出來，沒有 die 落在量測範圍外 |
| 64 點 | 8 × 8 方格，範圍 ±101.5 mm | 684 顆 die 有 244 顆落在量測範圍外，SE 邊緣大部分也在其中。邊緣的值是 extrapolation 出來的，整體 AUC 卻還是很好看。這是警訊，不是結果 |
| 30 點 | 中心加 70 mm、135 mm 兩圈 | 邊緣量得到，但內圈剛好沒量到凸起，那裡 fail die 的 slope 並沒有比 pass die 大 |

點多不一定比較好，點放在哪裡一樣重要。64 點的方格點數比 30 點那組多，還是看不到邊緣。

![Bin map](docs/images/fig_bin_map.png)

## 分析做了什麼

1. **表面**：先對量測點做 plane fit（這部分的 tilt 靠 leveling 就能修掉），再用 thin-plate spline 通過所有量測點。接著在每顆 die 的中心讀出高度、leveling 後的變形，以及 leveling 後的 local slope。
2. **Coverage**：標出落在量測點圍出的範圍之外的 die，並算出每顆 die 到最近量測點的距離，免得把 extrapolation 的值當成量測值。
3. **分離程度**：每一個表面量都用 AUC 和 Mann-Whitney 檢定比較 fail die 和 pass die。全部 die 算一次，只看量測範圍內的 die 再算一次。
4. **Fail rate 對 slope**：die 依 slope 分成五組，每組顆數相同，算出各組的 fail rate 和 95 % Wilson interval。
5. **Hot zone**：依方位 sector 和 radial band 算 fail rate。fail rate 達到整片 wafer 平均兩倍以上的區域，再逐一比較各 sampling plan 的結果。
6. **Demo 專用**：把每一組重建出來的表面跟真實表面比對。

| Fail rate 隨 local slope 上升 | 哪一個量最能分出 fail die |
| --- | --- |
| ![Fail rate 對 slope](docs/images/fig_fail_vs_slope.png) | ![AUC](docs/images/fig_separation.png) |

fail 跟 slope 有關聯，只能告訴你該往哪裡查，不代表原因已經找到。下一步一定要做獨立驗證，例如到 hot zone 重量一次 chuck，或把同一片 wafer 轉個角度再測一次。

## 怎麼跑

需要 Python 3.9 以上。

```
pip install -r requirements.txt
python -m chuckbin demo --open
```

Windows 上直接雙擊 `run_demo.bat` 就可以。Demo 會把模擬的輸入檔寫到 `demo_output/demo_data/`，報告（`report.html`、`report.md`）、圖和每顆 die 的資料表則寫到 `demo_output/`。

## 用自己的資料

這個專案只讀**事先定義好的格式**，bin 資料和 chuck 量測點各有一種。測試機或量測機台匯出的真實資料，要先轉成這些格式。格式、座標系，以及用在真實產品前還要先定義的項目，都寫在 [docs/DATA_FORMAT.zh-TW.md](docs/DATA_FORMAT.zh-TW.md)，template 放在 [`templates/`](templates)。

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

作者是 Vic Tu，用來示範一種分析方法。開發過程有 AI 輔助。採用 MIT License。
