# 手搖飲店 簡易 ERP（Django + SQLite）

## 執行

```bash
pip install -r requirements.txt
python reset_db.py          # 建立資料庫 + 示範資料（會刪除舊的 db.sqlite3 與 erp/migrations/）
python manage.py runserver
```

開啟 http://127.0.0.1:8000/ 登入。資料庫檔案是專案根目錄的 `db.sqlite3`。

| 帳號 | 密碼 | 角色 | 可使用 |
|---|---|---|---|
| boss | boss123 | 店長（綁定員工：王店長） | 全部（點單、打卡、庫存叫貨、財會、月報表、人資） |
| staff | staff123 | 店員（綁定員工：阿明） | 點單、打卡、查看庫存 |
| acct | acct123 | 會計（未綁定員工） | 點單、財會、月報表 |
| admin | admin123 | 超級管理員 | 全部 + /admin/ 後台（管理帳號、群組、補打卡） |

## 專案結構

```
bubbletea_erp/
├── manage.py / reset_db.py
├── config/                 # settings（SQLite）、總路由
└── erp/                    # 唯一的 app，四大模組都在這裡
    ├── models.py           # 資料表
    ├── services.py         # 業務規則：下單、打卡、工時薪資計算、月報表彙整
    ├── permissions.py      # 角色權限（Django 群組）
    ├── views.py / urls.py  # 頁面邏輯與路由（薄薄一層，規則在 services.py）
    ├── templates/erp/      # 前端頁面
    └── management/commands/seed.py   # 示範資料
```

## 四大模組與資料表

| 模組 | 頁面 | 資料表 |
|---|---|---|
| 生產製造 | 庫存（低於安全庫存亮紅燈、一鍵叫貨） | Ingredient、Product、Recipe |
| 行銷 | POS 點單、熱銷排行、月報表的銷量 | Order、OrderItem |
| 財會 | 累計總覽、月報表 | Transaction |
| 人資 | 打卡、工時與薪資結算 | Employee、Attendance、Payroll |

## 模組連動

- **下單** → 依配方扣原物料庫存 → 財會寫入「銷售收入」（庫存不足整單不成立）
- **叫貨** → 補庫存 → 財會寫入「進貨成本」
- **打卡** → 每次下班自動累計工時（`Attendance`，一筆 = 一個班次）
- **結算薪資** → 依打卡工時算薪 → 產生薪資紀錄 → 財會寫入「薪資支出」
- 毛利 = 營收 − 進貨成本；淨利 = 毛利 − 薪資

## 系統邊界（刻意不做的 / 已防護的）

| 情境 | 處理方式 |
|---|---|
| 帳號沒綁定員工（會計、超管） | 打卡頁顯示提示，不能打卡 |
| 重複上班打卡 / 沒上班就下班打卡 | 服務層拒絕；資料庫另有「每人最多一筆未下班」的唯一限制 |
| 跨午夜、跨月的班次 | 以「上班時間」所在月份歸屬 |
| 忘了打下班卡 | 不計工時；結算薪資時會被擋下，由超級管理員到後台補上下班時間 |
| 同月重複結算薪資 | 已結算的員工自動略過 |
| 月報表網址亂填月份 | 退回本月，不會報錯 |
| 不做 | 請假、加班費、補打卡申請流程、打卡地點驗證 |
