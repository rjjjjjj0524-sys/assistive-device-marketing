# CARE/SCAPE — 全球與台灣智慧照護展覽公告

GitHub Pages 靜態網站展示照護科技展會的官方資訊。資料來源為 `update_data.py` 內建的全球主辦單位／展覽官網清單，不使用新聞報導或新聞 RSS。網站提供國家、領域與關鍵字篩選，卡片連結直接前往展覽官網。

## 部署到 GitHub Pages

在 repository 的 **Settings → Pages** 將 **Build and deployment** 設為 **Deploy from a branch**，選擇 `main` 分支及 `/(root)` 資料夾後儲存。網站由根目錄的 `index.html` 與 `data.json` 提供。

## 自動更新

`.github/workflows/update_exhibitions.yml` 每 12 小時執行 `update_data.py`，並支援 `workflow_dispatch` 手動執行。官方網站依歐洲、東南亞與紐澳、美洲與中東分批檢查；程式使用 Python 標準函式庫讀取各展覽官網的 JSON-LD、日期 metadata 與頁面日期範圍。找不到明確日期時顯示「依官網最新公告」，官網狀態也會記錄在資料中。資料清單涵蓋 30 個台灣與全球指標展覽；阿聯酋（杜拜）獨立分類。
