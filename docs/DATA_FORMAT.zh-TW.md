# 輸入資料格式

[English](DATA_FORMAT.md) | **繁體中文**

這個專案要回答的問題是「fail 的 die 是否跟著 chuck 表面走」。要回答這個問題，chuck 量測和 die 的結果必須在同一個座標系、用同樣的單位。所以下面的格式是固定的，讀檔時會逐項檢查。任何機台或測試機的真實資料，都要先轉成這些格式；轉換方式取決於產品和機台，不在本專案的範圍內。

每一種檔案的範本都在 [`templates/`](../templates)。不跑分析、只檢查檔案：

```
python -m chuckbin check --points my_points.csv --bins my_bins.csv --wafer-spec my_spec.json
```

## 座標系

- 單位：位置用 **mm**，高度用 **µm**，斜率用 **mrad**（= µm/mm）。
- **Chuck 座標**：原點在 chuck 中心，+x 向右；晶圓 notch 朝 6 點鐘方向放置時，+y 指向遠離 notch 的方向。報告裡的方位名稱都依照這個座標系（N = +y）。
- **晶圓座標**：原點在晶圓中心，軸的方向相同。die 的位置用晶圓座標表示，再用 wafer spec 裡的 `wafer_offset_x_mm`、`wafer_offset_y_mm`、`wafer_rotation_deg` 換算到 chuck 座標。晶圓置中、沒有旋轉時，這三個值都填 0。

## 1. Chuck 量測點（`--points`，CSV，必要）

一個量測點一列。可以同時給好幾個檔，用來比較不同的取樣方式或不同的熱狀態。

| 欄位 | 型別 | 意義 |
|---|---|---|
| `point_id` | 文字 | 量測點的唯一名稱 |
| `x_mm`、`y_mm` | 數字 | chuck 座標中的位置 |
| `z_um` | 數字 | 高度 |

規則：至少 6 個點；不能有兩個點在同一個位置；一個檔只放一個表面、一種熱狀態。`#` 開頭的行會被忽略。

## 2. 晶圓規格（`--wafer-spec`，JSON，必要）

| 鍵 | 預設值 | 意義 |
|---|---|---|
| `diameter_mm` | 300 | 晶圓直徑 |
| `edge_exclusion_mm` | 3 | 只產生落在「直徑/2 − 排除寬度」以內的完整 die |
| `die_pitch_x_mm`、`die_pitch_y_mm` | 10 | die 的間距 |
| `grid_offset_x`、`grid_offset_y` | 0.5 | die 中心相對於晶圓中心的偏移，以間距為單位（0.5 = 晶圓中心沒有正對任何一顆 die） |
| `pass_bins` | [1] | 算作 pass 的 bin；其他 bin 一律算 fail |
| `wafer_offset_x_mm`、`wafer_offset_y_mm` | 0 | 晶圓中心在 chuck 座標中的位置 |
| `wafer_rotation_deg` | 0 | 晶圓在 chuck 座標中的旋轉角，逆時針為正 |

`_` 開頭的鍵是註解。不認得的鍵會直接報錯，避免打錯字卻被默默忽略。

## 3. Die map（`--die-map`，CSV，選用）

晶圓座標中的 die 中心位置。沒有這個檔時，會依照晶圓規格自動產生（規則格點上的完整 die，`die_id` = `C<欄>R<列>`）。產品佈局不是單純格點時使用這個檔。

| 欄位 | 型別 | 意義 |
|---|---|---|
| `die_id` | 文字 | die 的唯一名稱，要跟 bins 檔一致 |
| `x_mm`、`y_mm` | 數字 | 晶圓座標中的 die 中心 |

## 4. Bin 結果（`--bins`，CSV，必要）

| 欄位 | 型別 | 意義 |
|---|---|---|
| `die_id` | 文字 | 必須存在於 die map 中 |
| `bin` | 整數 | 這顆 die 的 bin |

一顆 die 一列。重測過的 die，只保留要分析的那一次結果。

## 用在真實資料之前，還需要先定義的事

要套用到真實產品之前，以下幾件事需要先講清楚、寫下來：

1. 測試機輸出 bin 的格式，以及它的 die 命名如何對應到 `die_id`。
2. 晶圓佈局（間距、偏移、不完整或跳過的 die），或者直接由產品佈局產生 die map。
3. Chuck 量測：量的是哪一個表面、在哪一種熱狀態、幾個點、點在哪裡，以及它的座標和上面的 chuck 座標系如何對應。
4. 測試時晶圓放在 chuck 上的位置（偏移和旋轉），如果不是置中的話。
5. 哪些 bin 算 pass，以及是否有某些 fail bin 需要分開分析。
