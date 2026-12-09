  // ---------- Tabs ----------
  let lastImportNoticeHtml = ""; // เก็บเนื้อหารายละเอียดล่าสุดไว้ กดป้ายแล้วกางดูในหน้าเดิมได้เลย

  function setImportNoticeBadge(visible, hasRealWarning, detailHtml) {
    const badge = document.getElementById("importNoticeBadge");
    const detail = document.getElementById("importNoticeDetail");
    if (!badge) return;
    badge.classList.toggle("hidden", !visible);
    badge.classList.toggle("has-warning", !!hasRealWarning);
    badge.classList.remove("expanded");
    const link = badge.querySelector(".import-notice-link");
    if (link) link.textContent = "ดูรายละเอียด ▾"; // รีเซ็ตข้อความปุ่ม เผื่อรอบก่อนเคยกดกางไว้ค้าง
    document.getElementById("importNoticeBadgeText").textContent = hasRealWarning
      ? "มีรายการจากการนำเข้าล่าสุดที่ควรตรวจสอบ"
      : "ระบบปรับบางอย่างให้อัตโนมัติตอนนำเข้าล่าสุด (ไม่ใช่ปัญหา)";
    if (detailHtml !== undefined) lastImportNoticeHtml = detailHtml;
    if (detail) {
      detail.classList.add("hidden");
      detail.classList.toggle("has-warning", !!hasRealWarning);
      detail.innerHTML = "";
    }
  }

  function toggleImportNoticeDetail() {
    const badge = document.getElementById("importNoticeBadge");
    const detail = document.getElementById("importNoticeDetail");
    if (!badge || !detail) return;
    const nowOpen = detail.classList.contains("hidden");
    detail.classList.toggle("hidden", !nowOpen);
    badge.classList.toggle("expanded", nowOpen);
    badge.querySelector(".import-notice-link").textContent = nowOpen ? "ซ่อนรายละเอียด ▴" : "ดูรายละเอียด ▾";
    if (nowOpen) detail.innerHTML = lastImportNoticeHtml;
  }

  // v1.37.89: แท็บ "นำเข้าข้อมูล" ไม่มีปุ่ม "ถัดไป" แบบเดินหน้าเฉยๆ อีกต่อไป เพราะ "ยืนยันนำเข้า" (ปุ่ม
  // เดียวกับที่ใช้เขียนข้อมูลจริง) ทำหน้าที่นั้นอยู่แล้ว — กดสำเร็จแล้วพาไปแท็บพนักงานอัตโนมัติ (ดู
  // runImportConfirm) มีปุ่มแยกสองปุ่มที่ทำงานซ้ำกันเลยตัดออกเหลือปุ่มเดียว ย้าย "ยืนยันนำเข้า" มาไว้ที่
  // แถบบนสุดแทน (ตำแหน่งเดียวกับที่ "ถัดไป" เคยอยู่ตอนอยู่แท็บนี้)
  const WORKFLOW_NEXT_STEPS = {
    "tab-emp": { label: "ถัดไป: คำนวณเลื่อนค่าตอบแทน →", target: "tab-calc" },
  };
  function updateGlobalWorkflowNav(tabId) {
    const nextBtn = document.getElementById("globalWorkflowNextBtn");
    const confirmBtn = document.getElementById("importConfirmBtn");
    if (confirmBtn) confirmBtn.classList.toggle("hidden", tabId !== "tab-import");
    if (!nextBtn) return;
    const step = WORKFLOW_NEXT_STEPS[tabId];
    if (!step) { nextBtn.classList.add("hidden"); return; }
    nextBtn.textContent = step.label;
    nextBtn.dataset.target = step.target;
    nextBtn.classList.remove("hidden");
  }

  function initTabs() {
    const btns = document.querySelectorAll(".tab-btn");
    btns.forEach((btn) => {
      btn.addEventListener("click", () => {
        btns.forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(btn.dataset.tab).classList.add("active");
        updateGlobalWorkflowNav(btn.dataset.tab);
        // ไปดูแท็บนำเข้าแล้ว = ถือว่าเห็นรายละเอียดแล้ว เลิกโชว์จุดเตือนที่แท็บพนักงาน
        if (btn.dataset.tab === "tab-import") setImportNoticeBadge(false);
        // สลับแท็บ = "เปิดใหม่" กันการเรียงจากรอบก่อนค้างอยู่โดยผู้ใช้ไม่รู้ตัว (ทั้งตอนออกจากแท็บ
        // และตอนกลับเข้ามาใหม่ ครอบคลุมทั้งสองทิศทางด้วยการเคลียร์ทุกครั้งที่มีการคลิกแท็บใดๆ)
        resetTableSort("empTable");
        resetTableSort("calcDetailTable", "position_no");
        resetTableSort("scenarioMatrixTable");
        if (btn.dataset.tab === "tab-emp") {
          loadEmployees().catch((e) => toast(e.message, true));
          if (getActiveFiscalYear(false)) loadEvalTable().catch((e) => toast(e.message, true));
          else renderEvalEmptyState();
        }
        if (btn.dataset.tab === "tab-calc") {
          syncCalcFiscalYearFromContext();
        }
        if (btn.dataset.tab === "tab-settings") {
          // v1.38.23: เดิมช่อง "ปีงบประมาณ" ในหน้าตั้งค่าเริ่มต้นว่างเปล่าเสมอ ต้องเลือกเอง — เสี่ยง
          // แก้ตารางเพดานกลุ่มงานให้คนละปีกับปีที่กำลังคำนวณอยู่จริงโดยไม่รู้ตัว (แก้ปีหนึ่ง แต่คำนวณ
          // อีกปีหนึ่ง ตกไปใช้ค่าเริ่มต้นเดิมแทนค่าที่เพิ่งตั้งไป) — ถ้ามีปีที่กำลังทำงานอยู่แล้ว (badge
          // บนสุด) ให้เติมให้อัตโนมัติทันทีที่เปิดแท็บนี้ พร้อมโหลดข้อมูลของปีนั้นขึ้นมาเลย ยังแก้เป็น
          // ปีอื่นเองได้ตามปกติถ้าต้องการ
          const fyInput = document.getElementById("fySettingsYear");
          const activeFy = getActiveFiscalYear(false);
          if (fyInput && !fyInput.value && activeFy) {
            fyInput.value = String(activeFy);
            loadFySettings().catch((e) => toast(e.message, true));
          }
        }
      });
    });
    document.getElementById("globalWorkflowNextBtn")?.addEventListener("click", (ev) => {
      const target = ev.currentTarget.dataset.target;
      if (!target) return;
      document.querySelector(`.tab-btn[data-tab="${target}"]`)?.click();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
    const activeBtn = document.querySelector(".tab-btn.active");
    updateGlobalWorkflowNav(activeBtn ? activeBtn.dataset.tab : "tab-import");
    const selector = document.getElementById("activeFiscalYearSelect");
    if (selector) {
      selector.addEventListener("change", () => {
        const fy = validFiscalYear(selector.value);
        setActiveFiscalYear(fy, { notify: !!fy });
        if (document.getElementById("tab-emp").classList.contains("active")) {
          loadEmployees().catch((e) => toast(e.message, true));
          loadEvalTable().catch((e) => toast(e.message, true));
        }
        if (document.getElementById("tab-calc").classList.contains("active")) {
          syncCalcFiscalYearFromContext();
          scenarios = []; activeScenarioId = null; scenariosFiscalYear = null; calcResults = []; calcSummary = {};
          setCalcPostActionsVisible(false);
          updateActiveScenarioBadge();
          updateCustomTopPctHint();
          updateTSweepTable();
          document.getElementById("calcSummary").textContent = `เปลี่ยนเป็นปี ${fy || "ใหม่"} แล้ว — กรุณากดคำนวณ`;
          showScenarioOverview();
        }
      });
    }
  }

