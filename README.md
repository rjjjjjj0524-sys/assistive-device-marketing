# CARE/SCAPE — 全球與台灣智慧照護展覽公告

GitHub Pages 靜態網站展示指標照護展會的官方資訊。資料來源為 `update_data.py` 內建的主辦單位／展覽官網清單，不使用新聞報導、搜尋結果或新聞 RSS。網站可按國家與領域即時篩選，卡片連結直接前往展覽官網。

## 部署到 GitHub Pages

在 repository 的 **Settings → Pages** 將 **Build and deployment** 設為 **Deploy from a branch**，選擇 `main` 分支及 `/(root)` 資料夾後儲存。網站由根目錄的 `index.html` 與 `data.json` 提供。

## 自動更新

`.github/workflows/update_exhibitions.yml` 每 12 小時執行 `update_data.py`，並支援 `workflow_dispatch` 手動執行。更新程式使用 Python 標準函式庫讀取各展覽官網的 JSON-LD、日期 metadata 與頁面日期範圍；只有官方頁面可更新展期，找不到明確日期或網站暫時無法讀取時，仍保留指標展覽並顯示「依官網最新公告」。資料檔包含 14 個台灣、日本、德國、美國、韓國、新加坡及阿聯酋的官方展覽來源。
