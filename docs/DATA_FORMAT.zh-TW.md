# 輸入資料格式

[English](DATA_FORMAT.md) | **繁體中文**

這個專案要回答「fail 的 die 有沒有跟著 chuck 表面走」。前提是 chuck 量測和 die 的結果在同一個座標系、用同一套單位。所以下面的格式都是固定的，讀檔時會逐項檢查。不管哪一種機台或測試機，真實資料都要先轉成這些格式。怎麼轉要看產品和機台，不在這個專案的範圍內。

每一種檔案的 template 都在 [`templates/`](../templates)。只想檢查檔案、不跑分析的話：

```
python -m chuckbin check --points my_points.csv --bins my_bins.csv --wafer-spec my_spec.json
```

## 座標系

- 單位：位置用 **mm**，高度用 **µm**，slope 用 **mrad**（= µm/mm）。
- **Chuck 座標系**：原點在 chuck 中心，+x 向右。wafer 的 notch 朝 6 點鐘方向擺放時，+y 是遠離 notch 的方向。報告裡的方位名稱都照這個座標系（N = +y）。
- **Wafer 座標系**：原點在 wafer 中心，軸的方向跟 chuck 座標系相同。die 的位置用 wafer 座標系表示，再用 wafer spec 裡的 `wafer_offset_x_mm`、`wafer_offset_y_mm`、`wafer_rotation_deg` 換到 chuck 座標系。wafer 置中、沒有旋轉時，這三個值都留 0。

## 1. Chuck 量測點（`--points`，CSV，必要）

一個量測點一列。可以一次給好幾個檔，用來比較不同的 sampling plan 或不同的熱狀態。

| 欄位 | 型別 | 意義 |
|---|---|---|
| `point_id` | 文字 | 量測點的名稱，不能重複 |
| `x_mm`、`y_mm` | 數字 | 在 chuck 座標系裡的位置 |
| `z_um` | 數字 | 高度 |

規則：至少 6 個點；任兩個點不能在同一個位置；一個檔只放一個表面、一種熱狀態。`#` 開頭的行會略過。

## 2. Wafer spec（`--wafer-spec`，JSON，必要）

| Key | 預設值 | 意義 |
|---|---|---|
| `diameter_mm` | 300 | wafer 直徑 |
| `edge_exclusion_mm` | 3 | 只產生完整落在「直徑/2 − 排除寬度」以內的 die |
| `die_pitch_x_mm`、`die_pitch_y_mm` | 10 | die 的 pitch |
| `grid_offset_x`、`grid_offset_y` | 0.5 | die 中心相對於 wafer 中心的 offset，以 pitch 為單位（0.5 = wafer 中心沒有正對任何一顆 die 的中心） |
| `pass_bins` | [1] | 算 pass 的 bin，其他 bin 一律算 fail |
| `wafer_offset_x_mm`、`wafer_offset_y_mm` | 0 | wafer 中心在 chuck 座標系裡的位置 |
| `wafer_rotation_deg` | 0 | wafer 在 chuck 座標系裡的旋轉角，逆時針為正 |

`_` 開頭的 key 是註解。不認得的 key 會直接報錯，這樣打錯字才不會沒人發現。

## 3. Die map（`--die-map`，CSV，選用）

die 中心在 wafer 座標系裡的位置。沒給這個檔時，會依 wafer spec 自動產生（規則格點上的完整 die，`die_id` = `C<欄>R<列>`）。產品的 layout 不是單純格點時，才需要給這個檔。

| 欄位 | 型別 | 意義 |
|---|---|---|
| `die_id` | 文字 | die 的名稱，不能重複，要跟 bins 檔對得上 |
| `x_mm`、`y_mm` | 數字 | die 中心在 wafer 座標系裡的位置 |

## 4. Bin 結果（`--bins`，CSV，必要）

| 欄位 | 型別 | 意義 |
|---|---|---|
| `die_id` | 文字 | 必須是 die map 裡有的 die |
| `bin` | 整數 | 這顆 die 的 bin |

一顆 die 一列。重測過的 die，只留要分析的那一次結果。

## 用在真實資料之前，還要先定義的事

要用在真實產品上，下面幾件事得先講定、寫下來：

1. 測試機匯出 bin 的格式，以及它的 die 命名怎麼對應到 `die_id`。
2. wafer 的 layout（pitch、offset、不完整或跳過的 die），或者直接從產品 layout 產生 die map。
3. Chuck 量測：量哪一個表面、在哪一種熱狀態、量幾個點、點在哪裡，以及量測座標跟上面的 chuck 座標系怎麼對應。
4. 測試時 wafer 在 chuck 上的位置（offset 和旋轉），如果不是置中的話。
5. 哪些 bin 算 pass，以及有沒有哪些 fail bin 要分開分析。
