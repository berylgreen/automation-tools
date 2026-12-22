(() => {
  const state = {
    config: null,
    monitor: {
      running: false,
      interval: 10,
      next_scan_at: null,
      scan_count: 0,
      last_error: "",
      notice: "",
    },
    result: null,
    serverOffsetMs: 0,
    activeTab: "overview",
    recordFilter: "ALL",
    sortField: "sid",
    sortDir: "asc",
    searchQuery: "",
    expandedRows: new Set(),
    busy: false,
  };

  const els = {
    monitorBadge: document.getElementById("monitorBadge"),
    monitorBadgeText: document.getElementById("monitorBadgeText"),
    lastScanTime: document.getElementById("lastScanTime"),
    scanCounter: document.getElementById("scanCounter"),
    countdownWrap: document.getElementById("countdownWrap"),
    countdownText: document.getElementById("countdownText"),

    btnToggleConfig: document.getElementById("btnToggleConfig"),
    btnOpenOutput: document.getElementById("btnOpenOutput"),
    btnDownloadReport: document.getElementById("btnDownloadReport"),
    btnMonitor: document.getElementById("btnMonitor"),
    btnMonitorText: document.getElementById("btnMonitorText"),
    btnScanNow: document.getElementById("btnScanNow"),
    btnScanText: document.getElementById("btnScanText"),

    summarySource: document.getElementById("summarySource"),
    summaryRoster: document.getElementById("summaryRoster"),
    summaryPrefix: document.getElementById("summaryPrefix"),
    summaryRules: document.getElementById("summaryRules"),
    summaryInterval: document.getElementById("summaryInterval"),

    configDrawer: document.getElementById("configDrawer"),
    configForm: document.getElementById("configForm"),
    cfgSourceDir: document.getElementById("cfgSourceDir"),
    cfgRosterFile: document.getElementById("cfgRosterFile"),
    cfgOutputName: document.getElementById("cfgOutputName"),
    cfgPrefix: document.getElementById("cfgPrefix"),
    cfgTargetExt: document.getElementById("cfgTargetExt"),
    cfgRequiredExt: document.getElementById("cfgRequiredExt"),
    cfgInterval: document.getElementById("cfgInterval"),
    btnPickSource: document.getElementById("btnPickSource"),
    btnPickRoster: document.getElementById("btnPickRoster"),
    btnResetConfig: document.getElementById("btnResetConfig"),
    btnSaveAndScan: document.getElementById("btnSaveAndScan"),

    errorBanner: document.getElementById("errorBanner"),
    errorBannerText: document.getElementById("errorBannerText"),
    noticeBanner: document.getElementById("noticeBanner"),
    noticeBannerText: document.getElementById("noticeBannerText"),
    btnCloseNotice: document.getElementById("btnCloseNotice"),

    kpiPercent: document.getElementById("kpiPercent"),
    kpiSubmitted: document.getElementById("kpiSubmitted"),
    kpiTotal: document.getElementById("kpiTotal"),
    progressFill: document.getElementById("progressFill"),
    kpiFiles: document.getElementById("kpiFiles"),
    kpiSkippedWrap: document.getElementById("kpiSkippedWrap"),
    kpiSkippedCount: document.getElementById("kpiSkippedCount"),
    cardMissing: document.getElementById("cardMissing"),
    kpiMissing: document.getElementById("kpiMissing"),
    kpiMissingSub: document.getElementById("kpiMissingSub"),
    cardError: document.getElementById("cardError"),
    kpiError: document.getElementById("kpiError"),
    cardWarn: document.getElementById("cardWarn"),
    kpiWarn: document.getElementById("kpiWarn"),
    kpiCopy: document.getElementById("kpiCopy"),
    kpiSkip: document.getElementById("kpiSkip"),
    kpiRemoved: document.getElementById("kpiRemoved"),
    kpiOutputPath: document.getElementById("kpiOutputPath"),

    skippedDetails: document.getElementById("skippedDetails"),
    skippedSummaryCount: document.getElementById("skippedSummaryCount"),
    skippedList: document.getElementById("skippedList"),

    tabOverview: document.getElementById("tabOverview"),
    tabMissing: document.getElementById("tabMissing"),
    tabRecords: document.getElementById("tabRecords"),
    badgeOverviewCount: document.getElementById("badgeOverviewCount"),
    badgeMissingCount: document.getElementById("badgeMissingCount"),
    badgeRecordsCount: document.getElementById("badgeRecordsCount"),
    recordFilters: document.getElementById("recordFilters"),
    thSortJudge: document.getElementById("thSortJudge"),
    thSortSid: document.getElementById("thSortSid"),
    thSortTime: document.getElementById("thSortTime"),
    searchInput: document.getElementById("searchInput"),

    panelOverview: document.getElementById("panelOverview"),
    panelMissing: document.getElementById("panelMissing"),
    panelRecords: document.getElementById("panelRecords"),
    missingPanelCount: document.getElementById("missingPanelCount"),
    alertsPanelCount: document.getElementById("alertsPanelCount"),
    missingContainer: document.getElementById("missingContainer"),
    alertsContainer: document.getElementById("alertsContainer"),
    missingTableDesc: document.getElementById("missingTableDesc"),
    missingTbody: document.getElementById("missingTbody"),
    btnCopyMissingQuick: document.getElementById("btnCopyMissingQuick"),
    btnCopyMissingTable: document.getElementById("btnCopyMissingTable"),
    recordsTbody: document.getElementById("recordsTbody"),

    toast: document.getElementById("toast"),
  };

  let toastTimer = null;

  function showToast(message, isError = false) {
    els.toast.textContent = message;
    els.toast.classList.toggle("is-error", isError);
    els.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      els.toast.classList.add("hidden");
    }, 3000);
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  async function apiRequest(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (data.state) {
        applySnapshot(data.state);
      }
      throw new Error(data.error || `请求失败 (${res.status})`);
    }
    return data;
  }

  function applySnapshot(snapshot, syncForm = false) {
    if (!snapshot) return;
    if (snapshot.server_time) {
      state.serverOffsetMs = snapshot.server_time * 1000 - Date.now();
    }
    const isFirstConfig = state.config === null;
    state.config = snapshot.config;
    state.monitor = snapshot.monitor || state.monitor;
    state.result = snapshot.result;

    if (isFirstConfig || syncForm) {
      fillConfigForm(state.config);
    }
    renderAll();
  }

  function fillConfigForm(cfg) {
    if (!cfg) return;
    els.cfgSourceDir.value = cfg.source_dir || "";
    els.cfgRosterFile.value = cfg.student_id_list_file || "";
    els.cfgOutputName.value = cfg.output_dir_name || "output";
    els.cfgPrefix.value = cfg.student_id_prefix || "";
    els.cfgTargetExt.value = cfg.target_extensions || ".zip";
    els.cfgRequiredExt.value = cfg.required_extensions || "";
    els.cfgInterval.value = cfg.refresh_interval ?? 0;
  }

  function readConfigForm() {
    return {
      source_dir: els.cfgSourceDir.value.trim(),
      student_id_list_file: els.cfgRosterFile.value.trim(),
      output_dir_name: els.cfgOutputName.value.trim() || "output",
      student_id_prefix: els.cfgPrefix.value.trim(),
      target_extensions: els.cfgTargetExt.value.trim(),
      required_extensions: els.cfgRequiredExt.value.trim(),
      refresh_interval: Math.max(0, parseInt(els.cfgInterval.value || "0", 10) || 0),
    };
  }

  function setBusy(flag) {
    state.busy = flag;
    els.btnScanNow.disabled = flag;
    els.btnSaveAndScan.disabled = flag;
    els.btnScanText.textContent = flag ? "扫描中..." : "立即扫描";
    renderHeader();
  }

  function renderAll() {
    renderHeader();
    renderConfigSummary();
    renderBanners();
    renderKpis();
    renderSkipped();
    renderWorkspace();
  }

  function renderHeader() {
    const mon = state.monitor;
    els.monitorBadge.classList.remove("is-idle", "is-running", "is-busy");
    if (state.busy) {
      els.monitorBadge.classList.add("is-busy");
      els.monitorBadgeText.textContent = "扫描中";
    } else if (mon.running) {
      els.monitorBadge.classList.add("is-running");
      els.monitorBadgeText.textContent = `监控中 · ${mon.interval}s`;
    } else {
      els.monitorBadge.classList.add("is-idle");
      els.monitorBadgeText.textContent = "待机";
    }

    els.lastScanTime.textContent = state.result
      ? `最近扫描：${state.result.scan_time}`
      : "尚未执行扫描";
    els.scanCounter.textContent = `累计扫描 ${mon.scan_count || 0} 次`;

    els.btnMonitor.classList.toggle("is-monitoring", Boolean(mon.running));
    els.btnMonitorText.textContent = mon.running ? "停止定时监控" : "启动定时监控";
    updateCountdown();
  }

  function updateCountdown() {
    const mon = state.monitor;
    if (!mon.running || !mon.next_scan_at) {
      els.countdownWrap.classList.add("hidden");
      return;
    }
    const nowServerSec = (Date.now() + state.serverOffsetMs) / 1000;
    const remain = Math.max(0, Math.ceil(mon.next_scan_at - nowServerSec));
    els.countdownText.textContent = String(remain);
    els.countdownWrap.classList.remove("hidden");
  }

  function renderConfigSummary() {
    const cfg = state.config;
    if (!cfg) return;
    els.summarySource.textContent = cfg.source_dir || "-";
    els.summarySource.title = cfg.source_dir || "";
    els.summaryRoster.textContent = cfg.student_id_list_file || "-";
    els.summaryRoster.title = cfg.student_id_list_file || "";
    els.summaryPrefix.textContent = cfg.student_id_prefix || "(无)";
    const reqText = cfg.required_extensions ? cfg.required_extensions : "仅完整校验";
    els.summaryRules.textContent = `${cfg.target_extensions || "-"} / ${reqText}`;
    els.summaryInterval.textContent = cfg.refresh_interval > 0 ? `${cfg.refresh_interval} 秒` : "单次";
  }

  function renderBanners() {
    const err = state.monitor.last_error;
    if (err) {
      els.errorBannerText.textContent = err;
      els.errorBanner.classList.remove("hidden");
    } else {
      els.errorBanner.classList.add("hidden");
    }

    const notice = state.monitor.notice;
    if (notice) {
      els.noticeBannerText.textContent = notice;
      els.noticeBanner.classList.remove("hidden");
    } else {
      els.noticeBanner.classList.add("hidden");
    }
  }

  function renderKpis() {
    const r = state.result;
    if (!r) {
      els.kpiPercent.textContent = "0%";
      els.kpiSubmitted.textContent = "0";
      els.kpiTotal.textContent = "0";
      els.progressFill.style.width = "0%";
      els.kpiFiles.textContent = "0";
      els.kpiSkippedWrap.classList.add("hidden");
      els.kpiMissing.textContent = "0";
      els.kpiMissingSub.textContent = "等待扫描";
      els.kpiError.textContent = "0";
      els.kpiWarn.textContent = "0";
      els.kpiCopy.textContent = "0";
      els.kpiSkip.textContent = "0";
      els.kpiRemoved.textContent = "0";
      els.kpiOutputPath.textContent = "输出目录待定";
      els.cardMissing.classList.remove("has-alert");
      els.cardError.classList.remove("has-alert");
      els.cardWarn.classList.remove("has-alert");
      return;
    }

    const pct = r.total_students > 0
      ? Math.round((r.submitted_count / r.total_students) * 1000) / 10
      : 0;
    els.kpiPercent.textContent = `${pct}%`;
    els.kpiSubmitted.textContent = String(r.submitted_count);
    els.kpiTotal.textContent = String(r.total_students);
    els.progressFill.style.width = `${Math.min(100, pct)}%`;
    els.kpiFiles.textContent = String(r.target_file_count);

    const skippedCount = (r.skipped_students || []).length;
    if (skippedCount > 0) {
      els.kpiSkippedCount.textContent = String(skippedCount);
      els.kpiSkippedWrap.classList.remove("hidden");
    } else {
      els.kpiSkippedWrap.classList.add("hidden");
    }

    els.kpiMissing.textContent = String(r.missing_count);
    const suspectCount = (r.missing_students || []).filter((s) => s.suspects && s.suspects.length > 0).length;
    if (r.missing_count === 0) {
      els.kpiMissingSub.textContent = "全员已提交";
    } else if (suspectCount > 0) {
      els.kpiMissingSub.textContent = `其中 ${suspectCount} 人疑似错格式提交`;
    } else {
      els.kpiMissingSub.textContent = "暂未发现对应非目标格式文件";
    }
    els.cardMissing.classList.toggle("has-alert", r.missing_count > 0);

    els.kpiError.textContent = String(r.error_count);
    els.cardError.classList.toggle("has-alert", r.error_count > 0);

    els.kpiWarn.textContent = String(r.warn_count);
    els.cardWarn.classList.toggle("has-alert", r.warn_count > 0);

    els.kpiCopy.textContent = String(r.copy_count);
    els.kpiSkip.textContent = String(r.skip_count);
    els.kpiRemoved.textContent = String(r.removed_count);
    els.kpiOutputPath.textContent = r.output_dir || "";
    els.kpiOutputPath.title = r.output_dir || "";
  }

  function renderSkipped() {
    const skipped = state.result?.skipped_students || [];
    if (!skipped.length) {
      els.skippedDetails.classList.add("hidden");
      return;
    }
    els.skippedSummaryCount.textContent = String(skipped.length);
    els.skippedList.innerHTML = skipped
      .map(
        (item) =>
          `<span class="skipped-item">${escapeHtml(item.sid)} ${escapeHtml(item.name)}（${escapeHtml(item.remark)}）</span>`
      )
      .join("");
    els.skippedDetails.classList.remove("hidden");
  }

  function matchesQuery(textParts) {
    const q = state.searchQuery.trim().toLowerCase();
    if (!q) return true;
    return textParts.some((p) => String(p || "").toLowerCase().includes(q));
  }

  function renderWorkspace() {
    const r = state.result;
    const isOverview = state.activeTab === "overview";
    const isMissing = state.activeTab === "missing";
    const isRecords = state.activeTab === "records";

    els.tabOverview.classList.toggle("is-active", isOverview);
    els.tabOverview.setAttribute("aria-selected", String(isOverview));
    els.tabMissing.classList.toggle("is-active", isMissing);
    els.tabMissing.setAttribute("aria-selected", String(isMissing));
    els.tabRecords.classList.toggle("is-active", isRecords);
    els.tabRecords.setAttribute("aria-selected", String(isRecords));

    els.panelOverview.classList.toggle("hidden", !isOverview);
    els.panelMissing.classList.toggle("hidden", !isMissing);
    els.panelRecords.classList.toggle("hidden", !isRecords);
    els.recordFilters.classList.toggle("hidden", !isRecords);

    const missingTotal = r ? r.missing_count : 0;
    const overviewTotal = r ? r.missing_count + (r.alerts || []).length : 0;
    const hiddenJudges = new Set(["历史提交(已覆盖)", "同目录有正常提交(已消除)"]);
    const primaryRecordsCount = r
      ? (r.records || []).filter((rec) => !hiddenJudges.has(rec["异常判定"])).length
      : 0;
    const recordsTotal = primaryRecordsCount + missingTotal;
    els.badgeOverviewCount.textContent = String(overviewTotal);
    els.badgeMissingCount.textContent = String(missingTotal);
    els.badgeRecordsCount.textContent = String(recordsTotal);

    renderMissingPanel(r);
    renderMissingTable(r);
    renderAlertsPanel(r);
    renderRecordsTable(r);
  }

  function renderMissingTable(r) {
    if (!r) {
      els.missingTableDesc.textContent = "等待扫描";
      els.missingTbody.innerHTML = `<tr><td colspan="5" class="table-empty">点击右上角「立即扫描」开始核验学生提交状态。</td></tr>`;
      return;
    }
    const list = (r.missing_students || []).filter((item) =>
      matchesQuery([item.sid, item.name, ...(item.suspects || [])])
    );
    els.missingTableDesc.textContent =
      r.missing_count === 0
        ? "全员已提交，无缺交人员"
        : `共 ${r.missing_count} 人未提交目标格式文件${
            state.searchQuery.trim() ? `（当前匹配 ${list.length} 人）` : ""
          }`;

    if (r.missing_count === 0) {
      els.missingTbody.innerHTML = `<tr><td colspan="5" class="table-empty">全员已提交，无未提交人员。</td></tr>`;
      return;
    }
    if (!list.length) {
      els.missingTbody.innerHTML = `<tr><td colspan="5" class="table-empty">无匹配检索条件的未提交记录。</td></tr>`;
      return;
    }

    els.missingTbody.innerHTML = list
      .map((item, idx) => {
        const suspects = item.suspects || [];
        const suspectCell = suspects.length
          ? `<span class="suspect-box">${escapeHtml(suspects.join("、"))}</span>`
          : `<span style="color: var(--ink-subtle)">无</span>`;
        return `
          <tr class="missing-row">
            <td class="mono-cell">${idx + 1}</td>
            <td class="mono-cell" style="font-weight: 700; color: var(--danger);">${escapeHtml(item.sid)}</td>
            <td style="font-weight: 600;">${escapeHtml(item.name || "未填姓名")}</td>
            <td><span class="badge badge-ERROR">未提交</span></td>
            <td>${suspectCell}</td>
          </tr>
        `;
      })
      .join("");
  }

  async function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.select();
    document.execCommand("copy");
    document.body.removeChild(textarea);
  }

  async function copyMissingList() {
    const list = state.result?.missing_students || [];
    if (!list.length) {
      showToast("当前没有未提交人员");
      return;
    }
    const lines = list.map((item) => {
      const base = `${item.sid} ${item.name || ""}`.trim();
      return item.suspects && item.suspects.length
        ? `${base}（疑似错格式：${item.suspects.join("、")}）`
        : base;
    });
    try {
      await copyText(lines.join("\n"));
      showToast(`已复制 ${list.length} 条未提交名单`);
    } catch {
      showToast("复制失败，请手动选中复制", true);
    }
  }

  function renderMissingPanel(r) {
    if (!r) {
      els.missingPanelCount.textContent = "0";
      els.missingContainer.innerHTML = `<div class="empty-state">点击右上角「立即扫描」开始核验学生提交状态。</div>`;
      return;
    }
    const list = (r.missing_students || []).filter((item) =>
      matchesQuery([item.sid, item.name, ...(item.suspects || [])])
    );
    els.missingPanelCount.textContent = String(list.length);
    els.missingPanelCount.className = `count-pill ${r.missing_count === 0 ? "is-ok" : "is-danger"}`;

    if (r.missing_count === 0) {
      els.missingContainer.innerHTML = `<div class="empty-state is-success">全员已提交，无缺交学生。</div>`;
      return;
    }
    if (!list.length) {
      els.missingContainer.innerHTML = `<div class="empty-state">无匹配检索条件的未提交记录。</div>`;
      return;
    }

    const cards = list
      .map((item) => {
        const suspects = item.suspects || [];
        const suspectHtml = suspects.length
          ? `<div class="suspect-box">疑似错格式：${escapeHtml(suspects.slice(0, 3).join("、"))}${
              suspects.length > 3 ? ` 等 ${suspects.length} 个文件` : ""
            }</div>`
          : "";
        return `
          <div class="missing-card">
            <div class="missing-card-top">
              <span class="missing-sid">${escapeHtml(item.sid)}</span>
              <span class="missing-name">${escapeHtml(item.name || "未填姓名")}</span>
            </div>
            ${suspectHtml}
          </div>
        `;
      })
      .join("");
    els.missingContainer.innerHTML = `<div class="missing-grid">${cards}</div>`;
  }

  function renderAlertsPanel(r) {
    if (!r) {
      els.alertsPanelCount.textContent = "0";
      els.alertsContainer.innerHTML = `<div class="empty-state">暂无告警数据。</div>`;
      return;
    }
    const alerts = (r.alerts || []).filter((item) =>
      matchesQuery([item.filename, item.sid, item.name, item.path, ...(item.reasons || [])])
    );
    els.alertsPanelCount.textContent = String(alerts.length);
    els.alertsPanelCount.className = `count-pill ${
      alerts.some((a) => a.level === "ERROR")
        ? "is-danger"
        : alerts.length > 0
          ? "is-warn"
          : "is-ok"
    }`;

    if ((r.alerts || []).length === 0) {
      els.alertsContainer.innerHTML = `<div class="empty-state is-success">当前无 ERROR / WARN 异常项。</div>`;
      return;
    }
    if (!alerts.length) {
      els.alertsContainer.innerHTML = `<div class="empty-state">无匹配检索条件的异常项。</div>`;
      return;
    }

    els.alertsContainer.innerHTML = alerts
      .map((item) => {
        const studentMeta = item.sid
          ? `${item.sid} ${item.name || ""}`.trim()
          : "未识别学号";
        const reasonsHtml = (item.reasons || [])
          .map((reason) => `<span class="reason-tag">${escapeHtml(reason)}</span>`)
          .join("");
        const membersHtml = item.members
          ? `<div><strong>包内文件：</strong><code>${escapeHtml(item.members)}</code></div>`
          : "";
        return `
          <article class="alert-card level-${escapeHtml(item.level)}">
            <div class="alert-top">
              <div class="alert-title">
                <span class="badge badge-${escapeHtml(item.level)}">${escapeHtml(item.level)}</span>
                <span class="alert-filename">${escapeHtml(item.filename)}</span>
              </div>
              <span class="alert-student">${escapeHtml(studentMeta)}</span>
            </div>
            <div class="reason-list">${reasonsHtml}</div>
            <details class="alert-details">
              <summary>查看文件路径与压缩包明细</summary>
              <div class="detail-kv">
                <div>
                  <strong>路径：</strong>
                  <button class="path-link" type="button" data-open-path="${escapeHtml(item.path)}" title="点击打开所在目录">${escapeHtml(item.path)}</button>
                </div>
                ${membersHtml}
              </div>
            </details>
          </article>
        `;
      })
      .join("");
  }

  function badgeClassForJudge(judge) {
    if (judge === "ERROR") return "badge-ERROR";
    if (judge === "WARN") return "badge-WARN";
    if (judge === "正常") return "badge-OK";
    return "badge-MUTED";
  }

  const JUDGE_ORDER = {
    "未提交": 0,
    "ERROR": 1,
    "WARN": 2,
    "正常": 3,
    "同目录有正常提交(已消除)": 4,
    "历史提交(已覆盖)": 5,
  };

  function updateSortIndicators() {
    const isJudge = state.sortField === "judge";
    const isTime = state.sortField === "time";
    const isSid = state.sortField === "sid";
    const arrow = state.sortDir === "asc" ? "↑" : "↓";

    els.thSortJudge.textContent = isJudge ? arrow : "↕";
    els.thSortTime.textContent = isTime ? arrow : "↕";
    els.thSortSid.textContent = isSid ? arrow : "↕";
    document.querySelectorAll(".sortable-th").forEach((th) => {
      th.classList.toggle("is-sorted", th.dataset.sort === state.sortField);
    });
  }

  function toggleSort(field) {
    if (state.sortField === field) {
      state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
    } else {
      state.sortField = field;
      state.sortDir = field === "time" ? "desc" : "asc";
    }
    updateSortIndicators();
    renderRecordsTable(state.result);
  }

  function compareRecords(a, b) {
    const dir = state.sortDir === "asc" ? 1 : -1;
    if (state.sortField === "judge") {
      const ja = JUDGE_ORDER[a["异常判定"]] ?? 99;
      const jb = JUDGE_ORDER[b["异常判定"]] ?? 99;
      if (ja !== jb) return (ja - jb) * dir;
      const sa = String(a["学号"] || "");
      const sb = String(b["学号"] || "");
      if (Boolean(sa) !== Boolean(sb)) return sa ? -1 : 1;
      return sa.localeCompare(sb, "zh-CN", { numeric: true });
    }
    if (state.sortField === "time") {
      const ta = a._mtime_ns ?? -1;
      const tb = b._mtime_ns ?? -1;
      const aHas = ta > 0;
      const bHas = tb > 0;
      if (aHas !== bHas) return aHas ? -1 : 1;
      if (ta !== tb) return (ta - tb) * dir;
      return String(a["学号"] || "").localeCompare(String(b["学号"] || ""), "zh-CN", { numeric: true });
    }
    const sa = String(a["学号"] || "");
    const sb = String(b["学号"] || "");
    if (Boolean(sa) !== Boolean(sb)) return sa ? -1 : 1;
    const cmp = sa.localeCompare(sb, "zh-CN", { numeric: true });
    if (cmp !== 0) return cmp * dir;
    return ((b._mtime_ns ?? -1) - (a._mtime_ns ?? -1));
  }

  function parentDirOf(filePath) {
    const str = String(filePath || "");
    const idx = Math.max(str.lastIndexOf("\\"), str.lastIndexOf("/"));
    return idx > 0 ? str.slice(0, idx).toLowerCase() : "";
  }

  function renderRecordsTable(r) {
    const rawRecords = r?.records || [];
    const hiddenJudges = new Set(["历史提交(已覆盖)", "同目录有正常提交(已消除)"]);
    const historyBySid = new Map();
    const resolvedByDir = new Map();
    rawRecords.forEach((rec) => {
      if (rec["异常判定"] === "历史提交(已覆盖)" && rec["学号"]) {
        const list = historyBySid.get(rec["学号"]) || [];
        list.push(rec);
        historyBySid.set(rec["学号"], list);
      } else if (rec["异常判定"] === "同目录有正常提交(已消除)") {
        const dir = parentDirOf(rec["路径"]);
        if (dir) {
          const list = resolvedByDir.get(dir) || [];
          list.push(rec);
          resolvedByDir.set(dir, list);
        }
      }
    });
    historyBySid.forEach((list) => {
      list.sort((a, b) => (b._mtime_ns ?? -1) - (a._mtime_ns ?? -1));
    });
    resolvedByDir.forEach((list) => {
      list.sort((a, b) => (b._mtime_ns ?? -1) - (a._mtime_ns ?? -1));
    });

    const missingItems = (r?.missing_students || []).map((item) => ({
      __missing: true,
      "异常判定": "未提交",
      "学号": item.sid,
      "姓名": item.name || "",
      "文件名": item.suspects && item.suspects.length ? `疑似错格式: ${item.suspects.join("、")}` : "-",
      "文件修改时间": "-",
      "路径": "",
      "ZIP检查": "-",
      "名单状态": "名单内",
      "是否最新": "-",
      "重复提交": "-",
      "单机多人": "-",
      "包内文件": "",
      _mtime_ns: -1,
    }));
    const allRecords = [...missingItems, ...rawRecords];

    if (!r || !allRecords.length) {
      els.recordsTbody.innerHTML = `<tr><td colspan="10" class="table-empty">暂无扫描记录</td></tr>`;
      return;
    }

    const filtered = allRecords
      .filter((rec) => {
        const judge = rec["异常判定"];
        if (state.recordFilter === "ALL" && hiddenJudges.has(judge)) return false;
        if (state.recordFilter === "MISSING" && !rec.__missing) return false;
        if (state.recordFilter === "ERROR" && judge !== "ERROR") return false;
        if (state.recordFilter === "WARN" && judge !== "WARN") return false;
        if (state.recordFilter === "正常" && judge !== "正常") return false;
        if (state.recordFilter === "OTHER" && ["未提交", "ERROR", "WARN", "正常"].includes(judge)) return false;
        return matchesQuery([rec["学号"], rec["姓名"], rec["文件名"], rec["文件修改时间"] || rec["提交时间"], rec["路径"], rec["ZIP检查"]]);
      })
      .sort(compareRecords);

    if (!filtered.length) {
      els.recordsTbody.innerHTML = `<tr><td colspan="10" class="table-empty">当前筛选条件下无记录</td></tr>`;
      return;
    }

    const rowsHtml = [];
    filtered.forEach((rec, idx) => {
      const judge = rec["异常判定"];
      if (rec.__missing) {
        rowsHtml.push(`
          <tr class="missing-row">
            <td><span class="badge badge-ERROR">未提交</span></td>
            <td class="mono-cell" style="font-weight: 700; color: var(--danger);">${escapeHtml(rec["学号"] || "-")}</td>
            <td style="font-weight: 600;">${escapeHtml(rec["姓名"] || "-")}</td>
            <td class="mono-cell">${escapeHtml(rec["文件名"])}</td>
            <td class="mono-cell" style="color: var(--ink-subtle);">-</td>
            <td>-</td>
            <td>名单内</td>
            <td>-</td>
            <td>-</td>
            <td>-</td>
          </tr>
        `);
        return;
      }
      const rowKey = `${rec["路径"]}::${idx}`;
      const expanded = state.expandedRows.has(rowKey);
      const isPrimary = !hiddenJudges.has(judge);
      const sidHistory = isPrimary && rec["学号"] ? (historyBySid.get(rec["学号"]) || []) : [];
      const dirResolved = isPrimary && judge === "正常" ? (resolvedByDir.get(parentDirOf(rec["路径"])) || []) : [];
      const historyList = [...sidHistory, ...dirResolved].sort((a, b) => (b._mtime_ns ?? -1) - (a._mtime_ns ?? -1));
      const repeatCell = historyList.length
        ? `<span class="history-count-tag">含 ${historyList.length} 条历史</span>`
        : escapeHtml(rec["重复提交"]);

      rowsHtml.push(`
        <tr class="data-row" data-row-key="${escapeHtml(rowKey)}">
          <td><span class="badge ${badgeClassForJudge(judge)}">${escapeHtml(judge)}</span></td>
          <td class="mono-cell">${escapeHtml(rec["学号"] || "-")}</td>
          <td>${escapeHtml(rec["姓名"] || "-")}</td>
          <td class="mono-cell">${escapeHtml(rec["文件名"])}</td>
          <td class="mono-cell">${escapeHtml(rec["文件修改时间"] || rec["提交时间"] || "-")}</td>
          <td>${escapeHtml(rec["ZIP检查"])}</td>
          <td>${escapeHtml(rec["名单状态"])}</td>
          <td>${escapeHtml(rec["是否最新"])}</td>
          <td>${repeatCell}</td>
          <td>${escapeHtml(rec["单机多人"])}</td>
        </tr>
      `);
      if (expanded) {
        const historyHtml = historyList.length
          ? `
            <div class="history-section">
              <div class="history-section-title">历史 / 已消除提交记录（${historyList.length} 条）</div>
              <div class="history-list">
                ${historyList
                  .map(
                    (h) => `
                      <div class="history-item">
                        <div class="history-item-head">
                          <span class="badge badge-MUTED">${escapeHtml(h["异常判定"] === "同目录有正常提交(已消除)" ? "已消除" : "历史")}</span>
                          <span class="mono-cell" style="font-weight: 600;">${escapeHtml(h["文件名"])}</span>
                          <span class="mono-cell history-time">${escapeHtml(h["文件修改时间"] || h["提交时间"] || "-")}</span>
                          <span class="history-zip">${escapeHtml(h["ZIP检查"])}</span>
                        </div>
                        <div class="history-item-meta">
                          <strong>路径：</strong>
                          <button class="path-link" type="button" data-open-path="${escapeHtml(h["路径"])}" title="点击打开所在目录">${escapeHtml(h["路径"])}</button>
                        </div>
                        ${
                          h["包内文件"]
                            ? `<div class="history-item-meta"><strong>包内文件：</strong><code>${escapeHtml(h["包内文件"])}</code></div>`
                            : ""
                        }
                      </div>
                    `
                  )
                  .join("")}
              </div>
            </div>
          `
          : "";

        rowsHtml.push(`
          <tr class="detail-row">
            <td colspan="10">
              <div class="detail-row-inner">
                <div>
                  <strong>完整路径：</strong>
                  <button class="path-link" type="button" data-open-path="${escapeHtml(rec["路径"])}" title="点击打开所在目录">${escapeHtml(rec["路径"])}</button>
                </div>
                <div>
                  <strong>ZIP 包内文件：</strong>
                  <code>${escapeHtml(rec["包内文件"] || "无")}</code>
                </div>
                ${historyHtml}
              </div>
            </td>
          </tr>
        `);
      }
    });

    els.recordsTbody.innerHTML = rowsHtml.join("");
  }

  async function refreshState(syncForm = false) {
    try {
      const snap = await apiRequest("/api/state");
      applySnapshot(snap, syncForm);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function handleSaveConfig(silent = false) {
    const payload = readConfigForm();
    const res = await apiRequest("/api/config", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    applySnapshot(res.state, true);
    if (!silent) {
      showToast("配置已写回 config.ini");
    }
    return res.config;
  }

  async function handleScanNow(saveFirst = false) {
    if (state.busy) return;
    setBusy(true);
    try {
      const payload = saveFirst ? { config: readConfigForm() } : {};
      const snap = await apiRequest("/api/scan", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      applySnapshot(snap, saveFirst);
      showToast(
        `扫描完成：已交 ${snap.result.submitted_count}/${snap.result.total_students}，未交 ${snap.result.missing_count}`
      );
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setBusy(false);
    }
  }

  async function handleToggleMonitor() {
    try {
      if (state.monitor.running) {
        const snap = await apiRequest("/api/monitor/stop", { method: "POST", body: "{}" });
        applySnapshot(snap);
        showToast("定时监控已停止");
      } else {
        const cfg = readConfigForm();
        const interval = cfg.refresh_interval >= 2 ? cfg.refresh_interval : 10;
        const snap = await apiRequest("/api/monitor/start", {
          method: "POST",
          body: JSON.stringify({ config: cfg, interval }),
        });
        applySnapshot(snap, true);
        showToast(`定时监控已启动（每 ${interval} 秒刷新）`);
      }
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function handlePickPath(kind, inputEl) {
    try {
      const res = await apiRequest("/api/pick-path", {
        method: "POST",
        body: JSON.stringify({ kind, initial: inputEl.value.trim() }),
      });
      if (res.path) {
        inputEl.value = res.path;
      }
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // 事件绑定
  els.btnToggleConfig.addEventListener("click", () => {
    const isHidden = els.configDrawer.classList.toggle("hidden");
    els.btnToggleConfig.setAttribute("aria-expanded", String(!isHidden));
  });

  els.btnScanNow.addEventListener("click", () => handleScanNow(false));
  els.btnSaveAndScan.addEventListener("click", () => handleScanNow(true));
  els.btnMonitor.addEventListener("click", handleToggleMonitor);

  els.configForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await handleSaveConfig(false);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  els.btnResetConfig.addEventListener("click", () => {
    fillConfigForm(state.config);
    showToast("已还原为当前已保存的配置");
  });

  els.btnPickSource.addEventListener("click", () => handlePickPath("dir", els.cfgSourceDir));
  els.btnPickRoster.addEventListener("click", () => handlePickPath("file", els.cfgRosterFile));

  els.btnOpenOutput.addEventListener("click", async () => {
    try {
      await apiRequest("/api/open-output", { method: "POST", body: "{}" });
      showToast("已打开输出目录");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  els.btnDownloadReport.addEventListener("click", () => {
    if (!state.result) {
      showToast("请先执行一次扫描后再导出报告", true);
      return;
    }
    window.location.href = "/api/report";
  });

  els.btnCloseNotice.addEventListener("click", () => {
    state.monitor.notice = "";
    els.noticeBanner.classList.add("hidden");
  });

  function setRecordFilter(filter) {
    state.recordFilter = filter;
    els.recordFilters.querySelectorAll(".filter-pill").forEach((el) => {
      el.classList.toggle("is-active", el.dataset.filter === filter);
    });
  }

  [els.tabOverview, els.tabMissing, els.tabRecords].forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeTab = btn.dataset.tab;
      renderWorkspace();
    });
  });

  els.btnCopyMissingQuick.addEventListener("click", copyMissingList);
  els.btnCopyMissingTable.addEventListener("click", copyMissingList);

  els.cardMissing.addEventListener("click", () => {
    state.activeTab = "missing";
    renderWorkspace();
  });
  els.cardError.addEventListener("click", () => {
    state.activeTab = "records";
    setRecordFilter("ERROR");
    renderWorkspace();
  });
  els.cardWarn.addEventListener("click", () => {
    state.activeTab = "records";
    setRecordFilter("WARN");
    renderWorkspace();
  });

  els.recordFilters.addEventListener("click", (e) => {
    const pill = e.target.closest(".filter-pill");
    if (!pill) return;
    setRecordFilter(pill.dataset.filter);
    renderRecordsTable(state.result);
  });

  document.querySelectorAll(".sortable-th").forEach((th) => {
    th.addEventListener("click", () => toggleSort(th.dataset.sort));
  });

  updateSortIndicators();

  els.searchInput.addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    renderWorkspace();
  });

  async function openLocalPath(pathStr) {
    try {
      await apiRequest("/api/open-path", {
        method: "POST",
        body: JSON.stringify({ path: pathStr }),
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }

  document.addEventListener("click", (e) => {
    const openTrigger = e.target.closest("[data-open-path]");
    if (!openTrigger) return;
    e.stopPropagation();
    openLocalPath(openTrigger.dataset.openPath);
  });

  els.recordsTbody.addEventListener("click", (e) => {
    if (e.target.closest("[data-open-path]")) return;
    const row = e.target.closest("tr.data-row");
    if (!row) return;
    const key = row.dataset.rowKey;
    if (state.expandedRows.has(key)) {
      state.expandedRows.delete(key);
    } else {
      state.expandedRows.add(key);
    }
    renderRecordsTable(state.result);
  });

  // 定时拉取监控状态 & 刷新倒计时
  setInterval(() => {
    updateCountdown();
  }, 500);

  setInterval(() => {
    if (state.monitor.running) {
      refreshState(false);
    }
  }, 2000);

  // 初始化加载：若服务端尚未扫描过，自动执行一次扫描以直接呈现未提交与异常清单
  refreshState(true).then(() => {
    if (!state.result && !state.busy && !state.monitor.last_error) {
      handleScanNow(false);
    }
  });
})();
