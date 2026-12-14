# CARE/SCAPE — 全球與台灣智慧照護展覽公告

靜態網站部署在 GitHub Pages，從台灣、美國/全球、日本與德國/歐洲的 Google News RSS 彙整智慧照護相關展覽公告。前端可即時依國家與領域篩選；每張公告提供來源連結。

## 部署到 GitHub Pages

在 repository 的 **Settings → Pages** 將 **Build and deployment** 設為 **Deploy from a branch**，選擇 `main` 分支及 `/(root)` 資料夾後儲存。網站會從根目錄提供 `index.html` 與 `data.json`。

## 自動更新

`.github/workflows/update_exhibitions.yml` 每 12 小時執行 `update_data.py`，也可從 **Actions → Update exhibition announcements → Run workflow** 手動觸發。若 `data.json` 有變更，workflow 會提交並推送回 `main`。RSS 暫時不可用時，更新程式會保留既有資料並讓 workflow 失敗，避免以空資料覆蓋網站內容。

更新程式只使用 Python 標準函式庫，確認標題或摘要同時含有照護領域與展覽相關詞彙後，才會寫入 UTF-8 的 `data.json`。國家會依新聞內容辨識為台灣、日本、美國、德國、韓國、新加坡或其他國家。初次部署後，請先手動執行一次 workflow 以載入公告。
