# Chuck Surface vs Die Bin

[English](README.md) | **繁體中文**

> **示範專案。本 repo 裡的所有資料都是模擬資料。** chuck 表面、量測點和 bin 都是由 `chuckbin/demo.py` 產生的，用來說明分析方法，與任何真實的機台、晶圓或產品無關。

在晶圓級測試機上，fail 的 die 有時會集中在晶圓的某一區。其中一個可能的原因是 chuck 本身：如果晶圓底下某一區的表面傾斜或變形，那一區的接觸、對焦或光學耦合就可能變差。這個專案把 chuck 表面量測和 die 的 bin map 對在一起，回答一個很具體的問題：

**fail 的 die 是否跟著 chuck 表面的某個特性走？是哪一個：高度、調平後的變形、局部斜率，還是只是離中心的距離？**

它也回答實務上更先要問的問題：**chuck 量得夠不夠密、量的位置對不對，足不足以回答上面那個問題？**

![三種取樣方式的局部斜率圖](docs/images/fig_slope_maps.png)

## 示範內容

一個虛構的 chuck 表面，帶有小小的傾斜、淺淺的碗形、右下方（SE）邊緣的下垂，以及在中心和上緣（N）之間中點的局部凸起。300 mm 晶圓上有 684 顆 die。真實局部斜率越大的地方，die 越容易 fail，另外再加上少量隨機 fail，所以 fail 集中在 SE 邊緣和北側凸起的周圍。

同一個表面再用三種方式「量測」，並加上少量雜訊：

| 取樣方式 | 佈局 | 示範結果 |
|---|---|---|
| 82 點 | 中心加四圈，最外圈到 144 mm | 兩個 fail 區都還原得出來；沒有任何 die 落在量測範圍外 |
| 64 點 | 8 × 8 方格，範圍 ±101.5 mm | 684 顆 die 中有 244 顆落在量測範圍外，包括大部分的 SE 邊緣。邊緣的數值是外插出來的，但整體 AUC 看起來還是不錯：這是警訊，不是結果 |
| 30 點 | 中心加 70 mm 和 135 mm 兩圈 | 量到了邊緣，但內圈剛好錯過凸起：那裡的 fail die，斜率跟 pass die 沒有差別 |

點數多不代表比較好，點放在哪裡一樣重要。64 點的方格比 30 點多，卻還是看不到邊緣。

![Bin map](docs/images/fig_bin_map.png)

## 分析做了什麼

1. **表面**：對量測點擬合一個平面（調平可以修掉的傾斜），再用 thin-plate spline 通過這些點。在每顆 die 的中心讀出高度、調平後的變形，以及調平後的局部斜率。
2. **覆蓋範圍**：標出所有落在量測點範圍之外的 die，以及每顆 die 到最近量測點的距離，避免把外插的數值當成量測。
3. **分離程度**：對每一種表面量，用 AUC 和 Mann-Whitney 檢定比較 fail 和 pass 的 die，分成全部 die 和只看量測範圍內的 die 兩種。
4. **fail rate 對斜率**：把 die 依斜率分成五組（每組數量相同），計算每組的 fail rate 和 95 % Wilson 信賴區間。
5. **熱區**：依方位扇區和半徑帶計算 fail rate；fail rate 達到全片平均兩倍以上的區域，逐一比較各取樣方式。
6. **僅限示範**：把每一種重建結果和真實表面比對。

| fail rate 隨局部斜率上升 | 哪一個量最能區分 fail |
| --- | --- |
| ![fail rate 對斜率](docs/images/fig_fail_vs_slope.png) | ![AUC](docs/images/fig_separation.png) |

fail 跟斜率有關聯，只說明該往哪裡看，不代表原因已經確定。下一步一定是獨立的驗證，例如在熱區重新量測 chuck，或把同一片晶圓轉一個角度再測一次。

## 執行方式

需要 Python 3.9 以上。

```
pip install -r requirements.txt
python -m chuckbin demo --open
```

在 Windows 上可以直接雙擊 `run_demo.bat`。示範會把模擬的輸入檔寫到 `demo_output/demo_data/`，報告（`report.html`、`report.md`）、圖表和每顆 die 的資料表寫到 `demo_output/`。

## 用自己的資料

這個專案需要**事先定義好的 bin 資料格式和 chuck 量測點格式**；測試機或量測機台輸出的真實資料，要先轉成這些格式。格式、座標系，以及套用到真實產品前還需要定義的事項，寫在 [docs/DATA_FORMAT.zh-TW.md](docs/DATA_FORMAT.zh-TW.md)，範本在 [`templates/`](templates)。

```
python -m chuckbin check   --points points.csv --bins bins.csv --wafer-spec wafer_spec.json
python -m chuckbin analyze --points cold.csv hot.csv --bins bins.csv --wafer-spec wafer_spec.json --out results --open
```

給好幾個 `--points` 檔時會並排比較，例如兩種取樣方式，或同一個 chuck 的冷態和熱態量測。die map 檔（`--die-map`）是選用的；沒有給的話，會依照晶圓規格自動產生。

## 專案結構

```
chuckbin/
  io.py        輸入格式與檢查
  wafer.py     依晶圓規格產生 die map
  surface.py   平面擬合、thin-plate spline 表面、斜率、覆蓋範圍
  analysis.py  每顆 die 的資料表、AUC 與檢定、依斜率分組的 fail rate、熱區
  plots.py     圖表
  report.py    Markdown 與 HTML 報告
  pipeline.py  針對一個或多個 chuck 量測執行整套分析
  demo.py      模擬的表面、取樣方式和 bin
docs/          資料格式說明、圖表
templates/     輸入檔範本
tests/         pytest 測試
```

測試用 `python -m pytest` 執行。

## 關於

由 Vic Tu 撰寫，作為分析方法的示範。本工具在 AI 輔助下開發。採用 MIT License。
