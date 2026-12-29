(() => {
  const state = {
    history: null,
    records: [],
    range: "20",
    search: "",
    majority: "all",
    templates: null,
    heicLibPromise: null,
  };

  const els = {
    driveFolderLink: document.getElementById("driveFolderLink"),
    exportCsvBtn: document.getElementById("exportCsvBtn"),
    latestHeading: document.getElementById("latestHeading"),
    latestMajorityBadge: document.getElementById("latestMajorityBadge"),
    latestFileLink: document.getElementById("latestFileLink"),
    donutYangArc: document.getElementById("donutYangArc"),
    donutYinArc: document.getElementById("donutYinArc"),
    donutCenterTitle: document.getElementById("donutCenterTitle"),
    donutCenterSpread: document.getElementById("donutCenterSpread"),
    latestYangVal: document.getElementById("latestYangVal"),
    latestYinVal: document.getElementById("latestYinVal"),
    heroBarYang: document.getElementById("heroBarYang"),
    heroBarYin: document.getElementById("heroBarYin"),
    lastUpdatedText: document.getElementById("lastUpdatedText"),
    latestMethodText: document.getElementById("latestMethodText"),
    kpiTotalDays: document.getElementById("kpiTotalDays"),
    kpiAvgYang: document.getElementById("kpiAvgYang"),
    kpiAvgYin: document.getElementById("kpiAvgYin"),
    kpiYangMajorityDays: document.getElementById("kpiYangMajorityDays"),
    kpiYangMajorityPct: document.getElementById("kpiYangMajorityPct"),
    trendSvg: document.getElementById("trendSvg"),
    chartTooltip: document.getElementById("chartTooltip"),
    searchInput: document.getElementById("searchInput"),
    majorityFilter: document.getElementById("majorityFilter"),
    historyTableBody: document.getElementById("historyTableBody"),
    testerCard: document.getElementById("testerCard"),
    testSampleBtn: document.getElementById("testSampleBtn"),
    dropZone: document.getElementById("dropZone"),
    fileInput: document.getElementById("fileInput"),
    driveUrlInput: document.getElementById("driveUrlInput"),
    analyzeUrlBtn: document.getElementById("analyzeUrlBtn"),
    testerStatus: document.getElementById("testerStatus"),
    testerResult: document.getElementById("testerResult"),
    testerCanvas: document.getElementById("testerCanvas"),
    testerFileName: document.getElementById("testerFileName"),
    testerYang: document.getElementById("testerYang"),
    testerYin: document.getElementById("testerYin"),
    testerNote: document.getElementById("testerNote"),
  };

  function setStatus(msg, isError = false) {
    if (!msg) {
      els.testerStatus.hidden = true;
      els.testerStatus.textContent = "";
      els.testerStatus.className = "tester-status";
      return;
    }
    els.testerStatus.hidden = false;
    els.testerStatus.textContent = msg;
    els.testerStatus.className = "tester-status" + (isError ? " error" : "");
  }

  function showTesterOutput({ filename, yangPct, yinPct, note, previewDataUrl }) {
    setStatus("");
    els.testerResult.hidden = false;
    els.testerFileName.textContent = filename;
    els.testerYang.textContent = `${Number(yangPct).toFixed(1)}%`;
    els.testerYin.textContent = `${Number(yinPct).toFixed(1)}%`;
    els.testerNote.textContent = note || "";

    if (previewDataUrl) {
      const pImg = new Image();
      pImg.onload = () => {
        els.testerCanvas.width = pImg.naturalWidth;
        els.testerCanvas.height = pImg.naturalHeight;
        els.testerCanvas.getContext("2d").drawImage(pImg, 0, 0);
      };
      pImg.src = previewDataUrl;
    }
  }

  function setBadge(el, majority) {
    el.textContent = majority === "陽燭" ? "陽燭多數" : majority === "陰燭" ? "陰燭多數" : "持平";
    el.className = "majority-badge " + (majority === "陽燭" ? "badge-yang" : "badge-yin");
  }

  function renderHero() {
    const records = state.records;
    if (!records.length) {
      els.latestHeading.textContent = "尚無紀錄";
      return;
    }
    const latest = records[0];
    els.latestHeading.textContent = `${latest.date} (${latest.weekday_zh || latest.weekday})`;
    setBadge(els.latestMajorityBadge, latest.majority);

    els.latestFileLink.textContent = `${latest.filename} ↗`;
    els.latestFileLink.href = latest.view_url || state.history.folder_url || "#";

    const yang = Number(latest.yang_pct);
    const yin = Number(latest.yin_pct);
    els.latestYangVal.textContent = `${yang.toFixed(1)}%`;
    els.latestYinVal.textContent = `${yin.toFixed(1)}%`;
    els.heroBarYang.style.width = `${yang}%`;
    els.heroBarYin.style.width = `${yin}%`;

    const C = 2 * Math.PI * 80;
    const yangLen = (yang / 100) * C;
    const yinLen = (yin / 100) * C;
    els.donutYangArc.setAttribute("stroke-dasharray", `${yangLen} ${C}`);
    els.donutYangArc.setAttribute("stroke-dashoffset", "0");
    els.donutYinArc.setAttribute("stroke-dasharray", `${yinLen} ${C}`);
    els.donutYinArc.setAttribute("stroke-dashoffset", `${-yangLen}`);

    els.donutCenterTitle.textContent = latest.majority;
    els.donutCenterTitle.style.color = latest.majority === "陽燭" ? "var(--yang)" : "var(--yin)";
    const diff = Math.abs(yang - yin).toFixed(1);
    els.donutCenterSpread.textContent = `差距 +${diff}%`;

    els.lastUpdatedText.textContent = state.history.updated_at_hkt || latest.extracted_at_hkt || "—";
    els.latestMethodText.textContent = latest.method || "ocr+angle";
    if (state.history.folder_url) {
      els.driveFolderLink.href = state.history.folder_url;
    }
  }

  function renderKpis() {
    const records = state.records;
    const n = records.length;
    els.kpiTotalDays.textContent = String(n);
    if (!n) return;

    const sumYang = records.reduce((acc, r) => acc + Number(r.yang_pct), 0);
    const sumYin = records.reduce((acc, r) => acc + Number(r.yin_pct), 0);
    const yangDays = records.filter((r) => Number(r.yang_pct) > Number(r.yin_pct)).length;

    els.kpiAvgYang.textContent = `${(sumYang / n).toFixed(1)}%`;
    els.kpiAvgYin.textContent = `${(sumYin / n).toFixed(1)}%`;
    els.kpiYangMajorityDays.textContent = `${yangDays} / ${n}`;
    els.kpiYangMajorityPct.textContent = `佔總日數 ${((yangDays / n) * 100).toFixed(1)}%`;
  }

  function renderTrendChart() {
    const svg = els.trendSvg;
    svg.innerHTML = "";
    if (!state.records.length) return;

    let subset = [...state.records];
    if (state.range !== "all") {
      subset = subset.slice(0, Number(state.range));
    }
    subset.reverse();

    const W = 860;
    const H = 280;
    const padL = 52;
    const padR = 26;
    const padT = 22;
    const padB = 42;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const ns = "http://www.w3.org/2000/svg";
    const mk = (tag, attrs) => {
      const el = document.createElementNS(ns, tag);
      for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
      return el;
    };

    for (const pct of [0, 25, 50, 75, 100]) {
      const y = padT + plotH * (1 - pct / 100);
      svg.appendChild(
        mk("line", {
          x1: padL,
          y1: y,
          x2: W - padR,
          y2: y,
          stroke: pct === 50 ? "#94a3b8" : "#e2e8f0",
          "stroke-width": pct === 50 ? 1.5 : 1,
          "stroke-dasharray": pct === 50 ? "5 4" : "",
        })
      );
      const lbl = mk("text", {
        x: padL - 10,
        y: y + 4,
        "text-anchor": "end",
        fill: "#64748b",
        "font-size": "11",
      });
      lbl.textContent = `${pct}%`;
      svg.appendChild(lbl);
    }

    const xFor = (i) =>
      subset.length === 1 ? padL + plotW / 2 : padL + (i / (subset.length - 1)) * plotW;
    const yFor = (pct) => padT + plotH * (1 - pct / 100);

    if (subset.length > 1) {
      const yangPts = subset.map((r, i) => `${xFor(i).toFixed(1)},${yFor(r.yang_pct).toFixed(1)}`).join(" ");
      const yinPts = subset.map((r, i) => `${xFor(i).toFixed(1)},${yFor(r.yin_pct).toFixed(1)}`).join(" ");
      svg.appendChild(
        mk("polyline", {
          points: yangPts,
          fill: "none",
          stroke: "#3366cc",
          "stroke-width": 2.75,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
        })
      );
      svg.appendChild(
        mk("polyline", {
          points: yinPts,
          fill: "none",
          stroke: "#dc3912",
          "stroke-width": 2.25,
          "stroke-dasharray": "4 3",
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
        })
      );
    }

    const labelStep = Math.max(1, Math.ceil(subset.length / 8));
    subset.forEach((rec, i) => {
      const cx = xFor(i);
      const yYang = yFor(Number(rec.yang_pct));
      const yYin = yFor(Number(rec.yin_pct));

      if (i % labelStep === 0 || i === subset.length - 1) {
        const dl = mk("text", {
          x: cx,
          y: H - 14,
          "text-anchor": "middle",
          fill: "#64748b",
          "font-size": "11",
        });
        dl.textContent = rec.date.slice(5);
        svg.appendChild(dl);
      }

      svg.appendChild(
        mk("circle", {
          cx,
          cy: yYin,
          r: subset.length === 1 ? 6 : 4,
          fill: "#dc3912",
          stroke: "#ffffff",
          "stroke-width": 1.5,
        })
      );
      svg.appendChild(
        mk("circle", {
          cx,
          cy: yYang,
          r: subset.length === 1 ? 6.5 : 4.5,
          fill: "#3366cc",
          stroke: "#ffffff",
          "stroke-width": 1.5,
        })
      );

      const colW = subset.length === 1 ? 120 : Math.max(16, plotW / subset.length);
      const hit = mk("rect", {
        x: cx - colW / 2,
        y: padT,
        width: colW,
        height: plotH,
        fill: "transparent",
        style: "cursor: pointer",
      });
      hit.addEventListener("mouseenter", () => {
        els.chartTooltip.hidden = false;
        els.chartTooltip.innerHTML =
          `<strong>${rec.date} (${rec.weekday_zh || rec.weekday})</strong><br>` +
          `陽燭：${Number(rec.yang_pct).toFixed(1)}% · 陰燭：${Number(rec.yin_pct).toFixed(1)}%<br>` +
          `<span style="opacity:0.8">${rec.filename}</span>`;
        const rect = svg.getBoundingClientRect();
        const scaleX = rect.width / W;
        const leftPx = Math.min(rect.width - 190, Math.max(8, cx * scaleX - 75));
        els.chartTooltip.style.left = `${leftPx}px`;
        els.chartTooltip.style.top = `12px`;
      });
      hit.addEventListener("mouseleave", () => {
        els.chartTooltip.hidden = true;
      });
      svg.appendChild(hit);
    });
  }

  function renderTable() {
    const q = state.search.trim().toLowerCase();
    const filtered = state.records.filter((r) => {
      if (state.majority !== "all" && r.majority !== state.majority) return false;
      if (!q) return true;
      return (
        String(r.date).toLowerCase().includes(q) ||
        String(r.filename).toLowerCase().includes(q) ||
        String(r.weekday_zh || "").toLowerCase().includes(q) ||
        String(r.weekday || "").toLowerCase().includes(q)
      );
    });

    if (!filtered.length) {
      els.historyTableBody.innerHTML = `<tr><td colspan="7" class="empty-cell">沒有符合條件的紀錄</td></tr>`;
      return;
    }

    els.historyTableBody.innerHTML = filtered
      .map((r) => {
        const yang = Number(r.yang_pct).toFixed(1);
        const yin = Number(r.yin_pct).toFixed(1);
        const badgeCls = r.majority === "陽燭" ? "badge-yang" : "badge-yin";
        const fileCell = r.view_url
          ? `<a class="file-pill" href="${r.view_url}" target="_blank" rel="noopener noreferrer">${r.filename} ↗</a>`
          : `<code>${r.filename}</code>`;
        return `
          <tr>
            <td><strong>${r.date}</strong></td>
            <td>${r.weekday_zh || r.weekday}</td>
            <td>${fileCell}</td>
            <td class="num-col cell-yang">${yang}%</td>
            <td class="num-col cell-yin">${yin}%</td>
            <td>
              <div class="mini-split" title="陽燭 ${yang}% / 陰燭 ${yin}%">
                <div class="split-yang" style="width:${yang}%"></div>
                <div class="split-yin" style="width:${yin}%"></div>
              </div>
            </td>
            <td><span class="majority-badge ${badgeCls}">${r.majority}</span></td>
          </tr>
        `;
      })
      .join("");
  }

  function downloadExcelCompatibleCsv() {
    if (!state.records.length) return;
    const headers = ["日期", "星期", "檔案名稱", "陽燭(%)", "陰燭(%)", "多數", "Google_Drive連結", "提取時間_HKT"];
    const lines = [headers.join(",")];
    for (const r of state.records) {
      const row = [
        r.date,
        r.weekday_zh || r.weekday,
        r.filename,
        Number(r.yang_pct).toFixed(1),
        Number(r.yin_pct).toFixed(1),
        r.majority,
        r.view_url || "",
        r.extracted_at_hkt || "",
      ].map((v) => `"${String(v).replace(/"/g, '""')}"`);
      lines.push(row.join(","));
    }
    const blob = new Blob(["\uFEFF" + lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `收陽燭定陰燭_${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // --- Client-Side Connected-Component Pie Detector & OCR ---
  function findTopPieCircleBbox(w, h, px) {
    const step = Math.max(1, Math.floor(Math.min(w, h) / 420));
    const gw = Math.floor(w / step);
    const gh = Math.floor(h / step);
    if (gw < 20 || gh < 20) return null;

    const sat = new Uint8Array(gw * gh);
    for (let gy = 0; gy < gh; gy++) {
      const sy = gy * step;
      for (let gx = 0; gx < gw; gx++) {
        const [r, g, b] = px(gx * step, sy);
        if (Math.max(r, g, b) - Math.min(r, g, b) > 65) {
          sat[gy * gw + gx] = 1;
        }
      }
    }

    const visited = new Uint8Array(gw * gh);
    const minCells = Math.max(100, Math.floor(gw * gh * 0.0025));
    const circles = [];
    const qx = new Int32Array(gw * gh);
    const qy = new Int32Array(gw * gh);

    for (let gy = 0; gy < gh; gy++) {
      for (let gx = 0; gx < gw; gx++) {
        const startIdx = gy * gw + gx;
        if (!sat[startIdx] || visited[startIdx]) continue;
        visited[startIdx] = 1;
        let head = 0,
          tail = 0;
        qx[tail] = gx;
        qy[tail] = gy;
        tail++;
        let x0 = gx,
          x1 = gx,
          y0 = gy,
          y1 = gy;

        while (head < tail) {
          const cxG = qx[head];
          const cyG = qy[head];
          head++;
          if (cxG < x0) x0 = cxG;
          if (cxG > x1) x1 = cxG;
          if (cyG < y0) y0 = cyG;
          if (cyG > y1) y1 = cyG;

          for (let dy = -2; dy <= 2; dy++) {
            const ny = cyG + dy;
            if (ny < 0 || ny >= gh) continue;
            for (let dx = -2; dx <= 2; dx++) {
              const nx = cxG + dx;
              if (nx < 0 || nx >= gw) continue;
              const nIdx = ny * gw + nx;
              if (sat[nIdx] && !visited[nIdx]) {
                visited[nIdx] = 1;
                qx[tail] = nx;
                qy[tail] = ny;
                tail++;
              }
            }
          }
        }

        const cnt = tail;
        const bw = x1 - x0 + 1;
        const bh = y1 - y0 + 1;
        if (cnt < minCells || bw < 18 || bh < 18) continue;
        const aspect = bw / bh;
        const fill = cnt / (bw * bh);
        if (aspect >= 0.78 && aspect <= 1.28 && fill >= 0.45 && fill <= 0.96) {
          circles.push([
            y0 * step,
            x0 * step,
            Math.min(w - 1, (x1 + 1) * step + step),
            Math.min(h - 1, (y1 + 1) * step + step),
          ]);
        }
      }
    }

    if (!circles.length) return null;
    circles.sort((a, b) => a[0] - b[0]);
    const [ty0, tx0, tx1, ty1] = circles[0];
    const pad = Math.max(6, step * 2);

    let fx0 = w,
      fx1 = 0,
      fy0 = h,
      fy1 = 0;
    for (let y = Math.max(0, ty0 - pad); y < Math.min(h, ty1 + pad); y++) {
      for (let x = Math.max(0, tx0 - pad); x < Math.min(w, tx1 + pad); x++) {
        const [r, g, b] = px(x, y);
        if (Math.max(r, g, b) - Math.min(r, g, b) > 70) {
          if (x < fx0) fx0 = x;
          if (x > fx1) fx1 = x;
          if (y < fy0) fy0 = y;
          if (y > fy1) fy1 = y;
        }
      }
    }
    return fx1 > fx0 && fy1 > fy0 ? [fx0, fy0, fx1, fy1] : null;
  }

  function ocrWithTemplates(inkGrid, templates) {
    if (!templates || !inkGrid.length || !inkGrid[0].length) return null;
    const gh = inkGrid.length;
    const gw = inkGrid[0].length;
    const colInk = new Array(gw).fill(0);
    for (let x = 0; x < gw; x++) {
      let s = 0;
      for (let y = 0; y < gh; y++) {
        if (inkGrid[y][x] > 0.38) s += inkGrid[y][x];
      }
      colInk[x] = s;
    }

    const rawSegs = [];
    let inSeg = false;
    let s0 = 0;
    for (let x = 0; x < gw; x++) {
      if (colInk[x] > 0.45 && !inSeg) {
        inSeg = true;
        s0 = x;
      } else if (colInk[x] <= 0.45 && inSeg) {
        inSeg = false;
        rawSegs.push([s0, x - 1]);
      }
    }
    if (inSeg) rawSegs.push([s0, gw - 1]);
    if (!rawSegs.length) return null;

    let hd = 0;
    for (const [x0, x1] of rawSegs) {
      let yMin = gh,
        yMax = -1;
      for (let y = 0; y < gh; y++) {
        for (let x = x0; x <= x1; x++) {
          if (inkGrid[y][x] > 0.38) {
            if (y < yMin) yMin = y;
            if (y > yMax) yMax = y;
            break;
          }
        }
      }
      if (yMax >= yMin) hd = Math.max(hd, yMax - yMin + 1);
    }
    if (hd < 10) return null;

    const last = rawSegs[rawSegs.length - 1];
    if (last[1] - last[0] + 1 >= 0.84 * hd) rawSegs.pop();

    const finalSegs = [];
    for (const [x0, x1] of rawSegs) {
      const sw = x1 - x0 + 1;
      if (sw >= 0.9 * hd) {
        const midLo = x0 + Math.floor(sw / 3);
        const midHi = x0 + Math.floor((2 * sw) / 3);
        let splitX = midLo;
        for (let x = midLo + 1; x <= midHi; x++) {
          if (colInk[x] < colInk[splitX]) splitX = x;
        }
        finalSegs.push([x0, splitX - 1], [splitX + 1, x1]);
      } else {
        finalSegs.push([x0, x1]);
      }
    }

    let text = "";
    for (const [x0, x1] of finalSegs) {
      let y0 = gh,
        y1 = -1;
      for (let y = 0; y < gh; y++) {
        for (let x = x0; x <= x1; x++) {
          if (inkGrid[y][x] > 0.38) {
            if (y < y0) y0 = y;
            if (y > y1) y1 = y;
            break;
          }
        }
      }
      if (y1 < y0) continue;
      const bh = y1 - y0 + 1;
      const bw = x1 - x0 + 1;
      if (bh < 0.38 * hd && bw < 0.38 * hd) {
        text += ".";
        continue;
      }
      const vec = [];
      for (let ty = 0; ty < 16; ty++) {
        const iy = Math.max(y0, Math.min(y1, Math.round(y0 + ((ty + 0.5) * bh) / 16 - 0.5)));
        for (let tx = 0; tx < 12; tx++) {
          const ix = Math.max(x0, Math.min(x1, Math.round(x0 + ((tx + 0.5) * bw) / 12 - 0.5)));
          vec.push(inkGrid[iy][ix]);
        }
      }
      const mean = vec.reduce((a, b) => a + b, 0) / vec.length;
      let normSq = 0;
      for (let i = 0; i < vec.length; i++) {
        vec[i] -= mean;
        normSq += vec[i] * vec[i];
      }
      const norm = Math.sqrt(normSq) || 1;
      for (let i = 0; i < vec.length; i++) vec[i] /= norm;

      const aspect = bw / Math.max(1, bh);
      let bestD = "0";
      let bestScore = -99;
      for (const [d, tvec] of Object.entries(templates)) {
        let s = 0;
        for (let i = 0; i < vec.length; i++) s += vec[i] * tvec[i];
        if ((d === "1") !== (aspect < 0.48)) s -= 0.25;
        if (s > bestScore) {
          bestScore = s;
          bestD = d;
        }
      }
      text += bestD;
    }

    if (/^\d+(\.\d+)?$/.test(text)) {
      const val = parseFloat(text);
      if (val >= 0 && val <= 100) return Math.round(val * 10) / 10;
    }
    return null;
  }

  function analyzeImageElement(img, filename) {
    const offscreen = document.createElement("canvas");
    offscreen.width = img.naturalWidth;
    offscreen.height = img.naturalHeight;
    const ctx = offscreen.getContext("2d");
    ctx.drawImage(img, 0, 0);
    const w = offscreen.width;
    const h = offscreen.height;
    const data = ctx.getImageData(0, 0, w, h).data;

    const px = (x, y) => {
      const cx = Math.max(0, Math.min(w - 1, x));
      const cy = Math.max(0, Math.min(h - 1, y));
      const i = (cy * w + cx) * 4;
      return [data[i], data[i + 1], data[i + 2]];
    };

    const bbox = findTopPieCircleBbox(w, h, px);
    if (!bbox) {
      throw new Error("在此圖片中找不到「(全日) 收陽燭定陰燭」藍紅圓餅圖，請確認上傳包含圓餅圖的圖片。");
    }

    const [minX, minY, maxX, maxY] = bbox;
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const R = (maxX - minX + (maxY - minY)) / 4;

    const padP = Math.round(R * 0.35);
    const sx = Math.max(0, Math.floor(cx - R - padP));
    const sy = Math.max(0, Math.floor(cy - R - padP));
    const sw = Math.min(w - sx, Math.ceil((R + padP) * 2.35));
    const sh = Math.min(h - sy, Math.ceil((R + padP) * 2));
    els.testerCanvas.width = sw;
    els.testerCanvas.height = sh;
    els.testerCanvas.getContext("2d").drawImage(offscreen, sx, sy, sw, sh, 0, 0, sw, sh);

    const N = 3600;
    const sliceAt = new Uint8Array(N);
    let blueCount = 0;
    for (let i = 0; i < N; i++) {
      const ang = (2 * Math.PI * i) / N;
      const ca = Math.cos(ang),
        sa = Math.sin(ang);
      let diff = 0;
      for (const rf of [0.3, 0.42, 0.5]) {
        const [r, , b] = px(Math.round(cx + rf * R * ca), Math.round(cy + rf * R * sa));
        diff += b - r;
      }
      if (diff > 0) {
        sliceAt[i] = 1;
        blueCount++;
      }
    }

    const yangAngle = (blueCount / N) * 100;
    const yinAngle = 100 - yangAngle;
    const far = new Uint8Array(N).fill(1);
    for (let i = 0; i < N; i++) {
      if (sliceAt[i] !== sliceAt[(i - 1 + N) % N] || sliceAt[i] !== sliceAt[(i + 1) % N]) {
        for (let d = -45; d <= 45; d++) far[(i + d + N) % N] = 0;
      }
    }

    const extractLabel = (target, bg) => {
      let bx0 = w,
        bx1 = 0,
        by0 = h,
        by1 = 0,
        wcnt = 0;
      for (let y = Math.max(0, Math.floor(cy - R * 0.92)); y <= Math.min(h - 1, Math.ceil(cy + R * 0.92)); y++) {
        for (let x = Math.max(0, Math.floor(cx - R * 0.92)); x <= Math.min(w - 1, Math.ceil(cx + R * 0.92)); x++) {
          const dx = x - cx,
            dy = y - cy;
          const rr = Math.hypot(dx, dy);
          if (rr < 0.18 * R || rr > 0.91 * R) continue;
          const ang = ((Math.atan2(dy, dx) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
          const ai = Math.round((ang / (2 * Math.PI)) * N) % N;
          if (sliceAt[ai] !== target || !far[ai]) continue;
          const [r, g, b] = px(x, y);
          if (Math.min(r, g, b) > 125) {
            if (x < bx0) bx0 = x;
            if (x > bx1) bx1 = x;
            if (y < by0) by0 = y;
            if (y > by1) by1 = y;
            wcnt++;
          }
        }
      }
      if (wcnt < 10) return null;
      const pad = Math.max(4, Math.round(R * 0.045));
      bx0 = Math.max(0, bx0 - pad);
      bx1 = Math.min(w - 1, bx1 + pad);
      by0 = Math.max(0, by0 - pad);
      by1 = Math.min(h - 1, by1 + pad);

      const scale = Math.max(3, Math.min(7, Math.round(230 / Math.max(40, R))));
      const grid = [];
      for (let y = by0; y <= by1; y++) {
        const row = [];
        for (let x = bx0; x <= bx1; x++) {
          const rgb = px(x, y);
          let alpha =
            ((rgb[0] - bg[0]) / Math.max(1, 255 - bg[0]) +
              (rgb[1] - bg[1]) / Math.max(1, 255 - bg[1]) +
              (rgb[2] - bg[2]) / Math.max(1, 255 - bg[2])) /
            3;
          alpha = Math.max(0, Math.min(1, alpha));
          for (let s = 0; s < scale; s++) row.push(alpha);
        }
        for (let s = 0; s < scale; s++) grid.push(row);
      }
      return ocrWithTemplates(grid, state.templates);
    };

    const yangOcr = extractLabel(1, [65, 101, 197]);
    const yinOcr = extractLabel(0, [203, 70, 39]);

    let yangPct, yinPct, methodNote;
    if (yangOcr !== null && yinOcr !== null && Math.abs(yangOcr + yinOcr - 100) <= 0.25) {
      yangPct = yangOcr;
      yinPct = yinOcr;
      methodNote = "雙重驗證通過：字元識別 (OCR) 與圓餅角度比例一致";
    } else if (yangOcr !== null && yinOcr === null && Math.abs(yangOcr - yangAngle) <= 2.5) {
      yangPct = yangOcr;
      yinPct = Math.round((100 - yangOcr) * 10) / 10;
      methodNote = "單側字元識別 + 互補角度驗證";
    } else if (yinOcr !== null && yangOcr === null && Math.abs(yinOcr - yinAngle) <= 2.5) {
      yinPct = yinOcr;
      yangPct = Math.round((100 - yinOcr) * 10) / 10;
      methodNote = "單側字元識別 + 互補角度驗證";
    } else {
      yangPct = Math.round(yangAngle * 10) / 10;
      yinPct = Math.round((100 - yangPct) * 10) / 10;
      methodNote = "幾何圓心角度測量 (3,600 射線取樣)";
    }

    showTesterOutput({ filename, yangPct, yinPct, note: methodNote });
  }

  function isHeicMagic(buffer) {
    if (!buffer || buffer.byteLength < 16) return false;
    const bytes = new Uint8Array(buffer, 0, 16);
    const boxType = String.fromCharCode(bytes[4], bytes[5], bytes[6], bytes[7]);
    if (boxType !== "ftyp") return false;
    const brand = String.fromCharCode(bytes[8], bytes[9], bytes[10], bytes[11]).toLowerCase();
    return ["heic", "heix", "hevc", "hevx", "mif1", "msf1"].includes(brand);
  }

  function loadHeic2AnyFromCdn() {
    if (window.heic2any) return Promise.resolve(window.heic2any);
    if (state.heicLibPromise) return state.heicLibPromise;
    state.heicLibPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://cdn.jsdelivr.net/npm/heic2any@0.0.4/dist/heic2any.min.js";
      script.onload = () => (window.heic2any ? resolve(window.heic2any) : reject(new Error("HEIC 解碼庫載入失敗")));
      script.onerror = () => reject(new Error("無法載入 HEIC 瀏覽器解碼庫"));
      document.head.appendChild(script);
    });
    return state.heicLibPromise;
  }

  async function tryLocalServerExtract(arrayBuffer, filename) {
    try {
      const resp = await fetch("/api/extract", {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: arrayBuffer,
      });
      if (resp.status === 404 || resp.status === 405) return null;
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        throw new Error(data.error || `HTTP ${resp.status}`);
      }
      showTesterOutput({
        filename,
        yangPct: data.yang_pct,
        yinPct: data.yin_pct,
        note: `提取完成 (${data.method})`,
        previewDataUrl: data.preview_data_url,
      });
      return true;
    } catch (err) {
      if (err && String(err.message || "").includes("Failed to fetch")) return null;
      throw err;
    }
  }

  function loadBlobIntoImage(blob) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(blob);
      const img = new Image();
      img.onload = () => {
        URL.revokeObjectURL(url);
        resolve(img);
      };
      img.onerror = () => {
        URL.revokeObjectURL(url);
        reject(new Error("瀏覽器無法直接解碼此圖片格式"));
      };
      img.src = url;
    });
  }

  async function handleImageFile(file) {
    if (!file) return;
    setStatus(`正在分析圖片：${file.name}…`);
    try {
      const buffer = await file.arrayBuffer();
      const heic = isHeicMagic(buffer) || /\.(heic|heif)$/i.test(file.name);

      if (heic) {
        setStatus(`偵測到 iPhone HEIC 編碼 (${file.name})，正在解碼並提取…`);
        const handledLocally = await tryLocalServerExtract(buffer, file.name);
        if (handledLocally) return;

        const heic2any = await loadHeic2AnyFromCdn();
        const converted = await heic2any({
          blob: new Blob([buffer], { type: "image/heic" }),
          toType: "image/png",
        });
        const pngBlob = Array.isArray(converted) ? converted[0] : converted;
        const img = await loadBlobIntoImage(pngBlob);
        analyzeImageElement(img, file.name);
        return;
      }

      try {
        const img = await loadBlobIntoImage(file);
        analyzeImageElement(img, file.name);
      } catch (_decodeErr) {
        // Fallback if a non-standard file format was dropped
        const handledLocally = await tryLocalServerExtract(buffer, file.name);
        if (handledLocally) return;
        throw new Error("無法解碼此圖片檔案，請確認上傳的是 JPG / PNG / HEIC 圓餅圖圖片。");
      }
    } catch (err) {
      setStatus(err.message || String(err), true);
    } finally {
      els.fileInput.value = "";
    }
  }

  async function handleUrlExtract(rawUrl) {
    const trimmed = (rawUrl || "").trim();
    if (!trimmed) {
      setStatus("請先貼上 Google Drive 圖片或資料夾連結。", true);
      return;
    }
    setStatus("正在從連結載入圖片並提取百分比…");

    try {
      // 1. Try local preview backend first (handles any Drive file or folder URL seamlessly)
      try {
        const resp = await fetch(`/api/extract-drive?url=${encodeURIComponent(trimmed)}`);
        if (resp.status !== 404 && resp.status !== 405) {
          const data = await resp.json();
          if (!resp.ok || !data.ok) throw new Error(data.error || `HTTP ${resp.status}`);
          showTesterOutput({
            filename: data.filename || "Google Drive 圖片",
            yangPct: data.yang_pct,
            yinPct: data.yin_pct,
            note: `已從 Google Drive 即時提取 (${data.method})`,
            previewDataUrl: data.preview_data_url,
          });
          return;
        }
      } catch (localErr) {
        if (!String(localErr.message || "").includes("Failed to fetch") && !String(localErr.message || "").includes("404")) {
          throw localErr;
        }
      }

      // 2. Static GitHub Pages fallback: load image URL or Drive file thumbnail in browser
      let imgUrl = trimmed;
      let displayLabel = trimmed.split("/").pop() || "遠端圖片";
      const driveMatch = trimmed.match(/\/file\/d\/([A-Za-z0-9_-]{15,})/) || trimmed.match(/[?&]id=([A-Za-z0-9_-]{15,})/);
      if (driveMatch) {
        imgUrl = `https://drive.google.com/thumbnail?id=${driveMatch[1]}&sz=w2000`;
        displayLabel = `Drive_${driveMatch[1].slice(0, 8)}.JPG`;
      }

      const resp = await fetch(imgUrl);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const blob = await resp.blob();
      const file = new File([blob], displayLabel, { type: blob.type || "image/png" });
      await handleImageFile(file);
    } catch (err) {
      setStatus(
        `無法直接從此連結讀取圖片（可能受跨網域限制或權限保護）。請下載圖片後點擊上方區域上傳，或使用 ⌘V 貼上截圖。(${err.message || err})`,
        true
      );
    }
  }

  async function runSampleDemo() {
    setStatus("正在載入 12282.JPG 範例圖片進行即時瀏覽器分析…");
    try {
      const resp = await fetch("data/sample_12282.png", { cache: "no-cache" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const blob = await resp.blob();
      const img = await loadBlobIntoImage(blob);
      analyzeImageElement(img, "12282.JPG (範例實測)");
    } catch (err) {
      setStatus(`載入範例失敗：${err.message || err}`, true);
    }
  }

  function extractDroppedPayload(dt) {
    if (!dt) return false;
    if (dt.files && dt.files.length > 0) {
      handleImageFile(dt.files[0]);
      return true;
    }
    if (dt.items) {
      for (const item of dt.items) {
        if (item.kind === "file") {
          const f = item.getAsFile();
          if (f) {
            handleImageFile(f);
            return true;
          }
        }
      }
    }
    const uri = dt.getData("text/uri-list") || dt.getData("text/plain");
    if (uri && /^https?:\/\//i.test(uri.trim())) {
      const firstLine = uri.trim().split(/\r?\n/)[0];
      els.driveUrlInput.value = firstLine;
      handleUrlExtract(firstLine);
      return true;
    }
    return false;
  }

  async function init() {
    els.exportCsvBtn.addEventListener("click", downloadExcelCompatibleCsv);

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.range = btn.dataset.range;
        renderTrendChart();
      });
    });

    els.searchInput.addEventListener("input", (e) => {
      state.search = e.target.value;
      renderTable();
    });
    els.majorityFilter.addEventListener("change", (e) => {
      state.majority = e.target.value;
      renderTable();
    });

    els.fileInput.addEventListener("change", (e) => {
      if (e.target.files && e.target.files[0]) {
        handleImageFile(e.target.files[0]);
      }
    });

    els.testSampleBtn.addEventListener("click", runSampleDemo);
    els.analyzeUrlBtn.addEventListener("click", () => handleUrlExtract(els.driveUrlInput.value));
    els.driveUrlInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        handleUrlExtract(els.driveUrlInput.value);
      }
    });

    // Global dragover/drop prevention so dropping slightly outside dropZone doesn't navigate away
    window.addEventListener("dragover", (e) => {
      e.preventDefault();
    });
    window.addEventListener("drop", (e) => {
      e.preventDefault();
      els.dropZone.classList.remove("dragover");
      extractDroppedPayload(e.dataTransfer);
    });

    for (const target of [els.dropZone, els.testerCard]) {
      target.addEventListener("dragenter", (e) => {
        e.preventDefault();
        els.dropZone.classList.add("dragover");
      });
      target.addEventListener("dragover", (e) => {
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
        els.dropZone.classList.add("dragover");
      });
      target.addEventListener("dragleave", (e) => {
        if (!els.dropZone.contains(e.relatedTarget)) {
          els.dropZone.classList.remove("dragover");
        }
      });
    }

    // Clipboard paste (Cmd+V / Ctrl+V) support anywhere on the page
    document.addEventListener("paste", (e) => {
      if (document.activeElement === els.driveUrlInput || document.activeElement === els.searchInput) {
        return;
      }
      const items = e.clipboardData && e.clipboardData.items;
      if (!items) return;
      for (const item of items) {
        if (item.type && item.type.startsWith("image/")) {
          const blob = item.getAsFile();
          if (blob) {
            e.preventDefault();
            const f = new File([blob], "剪貼簿截圖.png", { type: blob.type });
            handleImageFile(f);
            els.testerCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
            return;
          }
        }
      }
    });

    try {
      const [histResp, tmplResp] = await Promise.all([
        fetch("data/history.json", { cache: "no-cache" }),
        fetch("data/arial_templates.json").catch(() => null),
      ]);
      if (tmplResp && tmplResp.ok) {
        state.templates = await tmplResp.json();
      }
      if (!histResp.ok) throw new Error(`HTTP ${histResp.status}`);
      state.history = await histResp.json();
      state.records = Array.isArray(state.history.records) ? state.history.records : [];
      renderHero();
      renderKpis();
      renderTrendChart();
      renderTable();
    } catch (err) {
      els.latestHeading.textContent = "無法載入 data/history.json";
      els.historyTableBody.innerHTML = `<tr><td colspan="7" class="empty-cell">請透過 HTTP 伺服器或 GitHub Pages 開啟此頁面 (${err.message})</td></tr>`;
    }
  }

  init();
})();
