# CARE/SCAPE — 全球與台灣智慧照護展覽公告

靜態網站部署在 GitHub Pages，從 Google News RSS 彙整台灣與國際的智慧照護相關展覽公告。前端的地區、領域篩選會即時套用；每張公告提供來源連結。

## 部署到 GitHub Pages

在 repository 的 **Settings → Pages** 將 **Build and deployment** 設為 **Deploy from a branch**，選擇 `main` 分支及 `/(root)` 資料夾後儲存。網站會從根目錄提供 `index.html` 與 `data.json`。

## 自動更新

`.github/workflows/update_exhibitions.yml` 每 12 小時執行 `update_data.py`，也可從 **Actions → Update exhibition announcements → Run workflow** 手動觸發。若 `data.json` 有變更，workflow 會提交並推送回 `main`。RSS 暫時不可用時，更新程式會保留既有資料並讓 workflow 失敗，避免以空資料覆蓋網站內容。

更新程式只使用 Python 標準函式庫，並將命中的關鍵字、發布時間及來源連結寫入 UTF-8 的 `data.json`。初次部署後，請先手動執行一次 workflow 以載入公告。