# (全日) 收陽燭定陰燭 — Daily Hong Kong Weekday Tracker

Cloud-hosted web dashboard + automated weekday scraper that extracts **陽燭 (%)** and **陰燭 (%)** from `*2.jpg` pie-chart images in the public Google Drive folder (`1AXu3G0Hc91tkDGqyn0pszylhd9VRd7cs`) every Hong Kong weekday morning, skipping Hong Kong public holidays.

## How It Works

1. **Schedule (`09:30 HKT`, Mon–Fri + `10:15 HKT` backup check)**  
   `.github/workflows/daily_extract.yml` runs on GitHub's cloud servers even when your Mac is turned off.
2. **Hong Kong Public Holiday Detection**  
   `scripts/fetch_and_extract.py` checks official GovHK (`1823.gov.hk`) general holidays (with Python `holidays` offline fallback) in `Asia/Hong_Kong` time and automatically skips weekends and HK public holidays.
3. **Zero-API-Key Google Drive + Dual-Engine Chart Extraction**  
   - Lists `*2.jpg` files from the public Drive folder (`embeddedfolderview`) and downloads high-resolution rendered images (`sz=w2000`, handling iPhone HEIC `.JPG` uploads automatically).
   - Extracts **陽燭** and **陰燭** percentages using **Tesseract OCR + Arial glyph template matching**, cross-verified against **3,600-ray geometric slice angles** (`陽燭 + 陰燭 = 100.0%`).
4. **Static Web Dashboard (`docs/`)**  
   - Latest weekday donut & split card, summary KPIs, interactive historical trend chart, searchable daily table, **Excel-compatible UTF-8 CSV download**, and an **in-browser drag-and-drop `*2.jpg` image analyzer**.

---

## Deploy to GitHub Pages (Free, ~2 Minutes)

1. **Create a new GitHub repository** (public repositories include free GitHub Pages & GitHub Actions minutes) and push this folder:
   ```bash
   cd /Users/i/Desktop/Trial/hk-candle-tracker
   git init -b main
   git add .
   git commit -m "Initial commit: HK weekday candle sentiment tracker"
   git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO>.git
   git push -u origin main
   ```

2. **Enable GitHub Pages**:
   - In your GitHub repo, open **Settings → Pages**.
   - Under **Build and deployment → Source**, choose **Deploy from a branch**.
   - Select branch **`main`** and folder **`/docs`**, then click **Save**.
   - Your website will be live at `https://<YOUR_USERNAME>.github.io/<YOUR_REPO>/` in ~30 seconds.

3. **Verify Automated Permissions**:
   - In **Settings → Actions → General → Workflow permissions**, ensure **Read and write permissions** is selected (default on new repos, and declared via `permissions: contents: write` in the workflow).
   - Optional: go to the **Actions** tab → **Weekday HK Candle Sentiment Scrape** → click **Run workflow** anytime to test manually.

---

## Run Locally (Optional)

```bash
cd /Users/i/Desktop/Trial/hk-candle-tracker

# Run scraper right now (--force runs even on weekends / HK public holidays)
python3 scripts/fetch_and_extract.py --force

# Preview the web dashboard locally at http://127.0.0.1:8080 (includes local HEIC .JPG & Drive URL API)
python3 scripts/serve_local.py --port 8080
```

### Optional Configuration

- **Change Google Drive folder**: Set repository variable `DRIVE_FOLDER_ID` in **Settings → Secrets and variables → Actions → Variables**, or pass `--folder-id <ID>` locally.
- **Optional Gemini Vision fallback**: Add `GEMINI_API_KEY` under **Repository secrets** (not required — built-in OCR + geometric verification works with zero API keys).
