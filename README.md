# CARE/SCAPE — 全球與台灣智慧照護展覽公告

靜態網站部署在 GitHub Pages，從台灣、美國/全球、日本與德國/歐洲的 Google News RSS 彙整智慧照護相關展覽公告。前端可即時依國家與領域篩選；每張公告提供來源連結。

## 部署到 GitHub Pages

在 repository 的 **Settings → Pages** 將 **Build and deployment** 設為 **Deploy from a branch**，選擇 `main` 分支及 `/(root)` 資料夾後儲存。網站會從根目錄提供 `index.html` 與 `data.json`。

## 自動更新

`.github/workflows/update_exhibitions.yml` 在 `main` 有程式變更時立即執行，之後每 12 小時自動更新，也可從 **Actions → Update exhibition announcements → Run workflow** 手動觸發。若 `data.json` 有變更，workflow 會提交並推送回 `main`；資料檔自身的更新不會觸發重複執行。RSS 暫時不可用時，更新程式會保留既有資料並讓 workflow 失敗，避免以空資料覆蓋網站內容。

更新程式只使用 Python 標準函式庫，從展覽相關 RSS 搜尋中保留所有標題或摘要含有照護領域關鍵字的公告，不要求文章本身重複出現「展覽／Expo」字樣。國家會依新聞內容辨識為台灣、日本、美國、德國、韓國、新加坡或其他國家。首次程式更新合併到 `main` 後會自動執行抓取。
