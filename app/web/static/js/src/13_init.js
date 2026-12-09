  // [v1.41.0] เลขเวอร์ชันมาจาก app/version.py ที่เดียว ไม่ต้องตามแก้ใน index.html
  api("/api/version").then((v) => {
    const b = document.getElementById("versionBadge");
    if (b && v && v.version) b.textContent = v.version;
  }).catch(() => {});
  // ---------- init ----------
  function initStickyLayout() {
    const setOffset = () => {
      const tabs = document.querySelector(".tabs");
      if (!tabs) return;
      document.documentElement.style.setProperty("--sticky-offset", tabs.getBoundingClientRect().height + "px");
    };
    setOffset();
    window.addEventListener("resize", setOffset);

    // เติมเงาให้ toolbar ตอน "ติดขอบจอ" จริง (แยกจากตอนอยู่ตำแหน่งปกติ) ด้วย IntersectionObserver
    // ผ่าน sentinel บางๆ ที่วางไว้ก่อนหน้า toolbar แต่ละอัน
    document.querySelectorAll(".sticky-toolbar").forEach((toolbar) => {
      const sentinel = document.createElement("div");
      sentinel.style.height = "1px";
      toolbar.parentNode.insertBefore(sentinel, toolbar);
      const observer = new IntersectionObserver(
        ([entry]) => toolbar.classList.toggle("is-stuck", !entry.isIntersecting),
        { rootMargin: `-${1}px 0px 0px 0px`, threshold: 0 }
      );
      observer.observe(sentinel);
    });
  }

  document.addEventListener("DOMContentLoaded", async () => {
    restoreActiveFiscalYear();
    initTabs();
    initDeptTab();
    initEmployeeTab();
    initImportTab();
    initEvalTab();
    initCalcTab();
    initCalcSidebarToggle();
    syncCalcFiscalYearFromContext();
    initSettingsTab();
    initStickyLayout();
    initStorageSettings();

    // เปิดครั้งแรก: ต้องเลือกที่เก็บข้อมูลก่อน ไม่โหลดข้อมูลอื่น
    try {
      const st = await api("/api/storage");
      if (st.show_setup) return showFirstRunSetup(st);
    } catch (e) { /* ตรวจไม่ได้ -> ทำงานต่อตามปกติ */ }

    try {
      await loadKnownFiscalYears();
      await loadDepartments();
      await loadDeptOptions();
      await loadJobGroupOptions();
      await loadPositionJobGroupMap();
      initPosJobGroupTab();
      await loadEmployees();
    } catch (e) {
      toast(e.message, true);
    }
  });

  // เตือนก่อนปิดแท็บ ถ้ามีแบบคำนวณค้างอยู่ — แบบคำนวณเก็บในเบราว์เซอร์อย่างเดียว ปิดแท็บแล้ว
  // โปรแกรมปิดตัวเองด้วย งานที่ปรับมือไว้จะหายทั้งหมด
  window.addEventListener("beforeunload", (ev) => {
    if ((scenarios.length > 0 && calcResultsSignature() !== lastSavedSignature) || fyDirty) {
      ev.preventDefault();
      ev.returnValue = "";
    }
  });

  // ---- v1.39.0: แถบขั้นตอน 1→4 + ป้าย "ตอนนี้ใช้" ของตัวเลือกขั้นสูง ----
  function updateWorkflowSteps() {
    const hasEmp = Array.isArray(empRowsCache) && empRowsCache.length > 0;
    const hasCalc = calcResults.length > 0;
    const saved = hasCalc && calcResultsSignature() === lastSavedSignature;
    const activeTab = document.querySelector(".tab-btn.active")?.dataset.tab;
    const done = { import: hasEmp, check: hasEmp && (hasCalc || activeTab === "tab-calc"), calc: hasCalc, export: saved };
    let current = "import";
    if (activeTab === "tab-emp") current = "check";
    else if (activeTab === "tab-calc") current = hasCalc ? "export" : "calc";
    else if (activeTab !== "tab-import") current = null;
    document.querySelectorAll("#workflowSteps .wf-step").forEach((btn) => {
      btn.classList.toggle("is-done", !!done[btn.dataset.step]);
      btn.classList.toggle("is-current", btn.dataset.step === current);
      if (btn.dataset.step === current) btn.setAttribute("aria-current", "step");
      else btn.removeAttribute("aria-current");
    });
    const cur = document.getElementById("calcAdvancedCurrent");
    if (cur) {
      const m = document.getElementById("calcMethod").value;
      const d = document.getElementById("calcDecimalPlaces").value;
      cur.textContent = `ตอนนี้ใช้: ${METHOD_LABELS[m] || m} · ทศนิยม ${d} ตำแหน่ง`;
    }
  }

  document.querySelectorAll("#workflowSteps .wf-step").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelector(`.tab-btn[data-tab="${btn.dataset.tab}"]`)?.click();
      if (btn.dataset.step === "export") {
        const exp = document.getElementById("calcExportBtn");
        if (exp && !exp.classList.contains("hidden")) exp.focus();
        else toast("กด “คำนวณ” ก่อน แล้วจึงบันทึก + ส่งออกได้");
      }
      updateWorkflowSteps();
    });
  });
  document.getElementById("calcSummary")?.addEventListener("click", (ev) => {
    const b = ev.target.closest("#fillRemainingBtn");
    if (!b) return;
    b.disabled = true;
    fillRemainingBudget().catch((e) => toast(e.message, true)).finally(() => { b.disabled = false; });
  });
  setInterval(updateWorkflowSteps, 700);
  updateWorkflowSteps();
