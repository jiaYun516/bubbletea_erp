# 手搖飲店 簡易 ERP（Django + SQLite）

## 部署到 PythonAnywhere（展示用）

網址會是 `https://你的帳號.pythonanywhere.com/`。`config/settings.py` 已經允許所有 `*.pythonanywhere.com` 網域，任何一個組員的帳號都能直接部署，不用改程式。

### 第一次部署

1. 到 https://www.pythonanywhere.com/ 註冊免費帳號（Beginner），登入。
2. 上方選單 **Consoles → Bash**，開一個終端機，執行：

   ```bash
   git clone https://github.com/<GitHub帳號>/bubbletea_erp.git
   cd bubbletea_erp
   mkvirtualenv --python=python3.12 erp-venv   # 建立並進入虛擬環境
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py seed           # 建立示範資料
   python manage.py collectstatic --noinput
   ```

   > repo 若是 private，`git clone` 時要輸入 GitHub 帳號與 Personal Access Token（不是密碼）。

3. 上方選單 **Web → Add a new web app**：
   - 網域用預設的 `你的帳號.pythonanywhere.com` → Next
   - 選 **Manual configuration**（**不要**選 Django）→ 選 **Python 3.12** → Next
4. 在 Web 分頁往下設定：
   - **Source code**：`/home/你的帳號/bubbletea_erp`
   - **Virtualenv**：`/home/你的帳號/.virtualenvs/erp-venv`
   - **Static files**：新增一列，URL 填 `/static/`，Directory 填 `/home/你的帳號/bubbletea_erp/staticfiles`
5. 點 **WSGI configuration file** 的連結（`/var/www/你的帳號_pythonanywhere_com_wsgi.py`），**整個內容刪掉**，換成：

   ```python
   import os
   import sys

   path = "/home/你的帳號/bubbletea_erp"
   if path not in sys.path:
       sys.path.insert(0, path)

   os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```

   存檔。
6. 回到 Web 分頁最上方按綠色 **Reload**，打開 `https://你的帳號.pythonanywhere.com/` 用下方帳號登入。

### 更新程式

```bash
workon erp-venv
cd ~/bubbletea_erp
git pull
python manage.py migrate
python manage.py collectstatic --noinput
```

做完到 Web 分頁按 **Reload**。只改程式碼也一定要 Reload，網站才會更新。

### 注意事項

- 免費方案的網站要定期延長：登入後到 Web 分頁按 **Run until ... from today**，否則過期會被停用（期限以頁面上顯示的為準）。展示前記得確認。
- 出錯時看 Web 分頁的 **Error log**。
- `DEBUG = True` 只適合課堂展示，出錯時會顯示程式內容。
- 資料庫是伺服器上的 `db.sqlite3`，不會被 `git pull` 覆蓋。要重置示範資料，見下方「示範資料」。

## 本機執行

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed       # 建立示範資料
python manage.py runserver
```

開啟 http://127.0.0.1:8000/ 登入。資料庫檔案是專案根目錄的 `db.sqlite3`。`reset_db.py` 會刪除資料庫及 `erp/migrations/`，一般啟動不需要執行。

| 帳號 | 密碼 | 角色 | 可使用 |
|---|---|---|---|
| boss | boss123 | 店長（綁定員工：王店長） | 全部（點單、打卡、庫存叫貨、財會、月報表、人資） |
| staff | staff123 | 店員（綁定員工：阿明） | 點單、打卡、查看庫存 |
| acct | acct123 | 會計（未綁定員工） | 點單、財會、月報表 |
| admin | admin123 | 超級管理員 | 全部 + /admin/ 後台（管理帳號、群組、補打卡） |

## 示範資料

`python manage.py seed` 會建立前 3 個完整月份到昨天的訂單、打卡、叫貨紀錄，已結束的月份會一併結算薪資（本月留給現場示範），另加今天 12 張訂單。月份以執行當天往前推算，資料量可在 `erp/demo_history.py` 開頭調整。

營運紀錄只在空資料庫建立。已經跑過 seed 的環境要換成新資料，請先停掉伺服器，再執行（手動輸入的紀錄也會一起清掉）：

```bash
rm db.sqlite3              # Windows PowerShell 同樣可用
python manage.py migrate
python manage.py seed
```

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
    ├── demo_history.py     # 歷史示範資料（月報表用）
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

## 系統邊界

| 情境 | 處理方式 |
|---|---|
| 帳號沒綁定員工（會計、超管） | 打卡頁顯示提示，不能打卡 |
| 重複上班打卡 / 沒上班就下班打卡 | 服務層拒絕；資料庫另有「每人最多一筆未下班」的唯一限制 |
| 跨午夜、跨月的班次 | 以「上班時間」所在月份歸屬 |
| 忘了打下班卡 | 不計工時；結算薪資時會被擋下，由超級管理員到後台補上下班時間 |
| 同月重複結算薪資 | 已結算的員工自動略過 |
| 月報表網址亂填月份 | 退回本月，不會報錯 |
| 不做 | 請假、加班費、補打卡申請流程、打卡地點驗證 |
