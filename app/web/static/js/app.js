// ไฟล์นี้สร้างอัตโนมัติจาก js/src/*.js โดย tools/build_js.py — อย่าแก้ตรงนี้ ให้แก้ใน src/
// app.js — ตรรกะหน้าจอของระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ
(function () {
  "use strict";

  // ---------- ตัวช่วยทั่วไป ----------
  async function api(path, method = "GET", body) {
    const opts = { method, headers: {} };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    if (!res.ok) {
      let msg = `เกิดข้อผิดพลาด (${res.status})`;
      try {
        const j = await res.json();
        if (j.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
      } catch (e) { /* ignore */ }
      throw new Error(msg);
    }
    const ct = res.headers.get("content-type") || "";
    return ct.includes("application/json") ? res.json() : res;
  }

  function toast(msg, isError = false) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    el.classList.toggle("error", isError);
    clearTimeout(toast._t);
    toast._t = setTimeout(() => el.classList.add("hidden"), 3500);
  }

  /** ห่อ handler ปุ่มที่เรียก async action ไว้ กันกดซ้ำระหว่างรอผลลัพธ์ (เช่น เผลอดับเบิลคลิก หรือกด
   * ซ้ำเพราะคิดว่ายังไม่ได้กด ตอนเน็ตช้า) — ปิดปุ่ม+เปลี่ยนข้อความชั่วคราวระหว่างรอ แล้วคืนสภาพเดิมเสมอ
   * ไม่ว่าจะสำเร็จหรือ error (finally) กันเคสร้ายแรงสุดคือกด "ยืนยันนำเข้า" ซ้ำแล้วได้พนักงานซ้ำสองชุด */
  // [v1.43.1] ไอคอนเส้น (SVG) แทนอีโมจิสี — แสดงเหมือนกันทุกเครื่อง สีตามตัวอักษร
  const ICON_PENCIL = "<svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z'/></svg>";
  const ICON_LOCK = "<svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><rect x='3' y='11' width='18' height='11' rx='2'/><path d='M7 11V7a5 5 0 0 1 10 0v4'/></svg>";

  function withButtonLoading(btn, loadingLabel, fn) {
    return async (...args) => {
      if (btn.disabled) return; // กันกดซ้ำจริงๆ เผื่อ event ยิงซ้อนกันเอง
      const originalLabel = btn.textContent;
      btn.disabled = true;
      btn.textContent = loadingLabel;
      try {
        await fn(...args);
      } finally {
        btn.disabled = false;
        btn.textContent = originalLabel;
      }
    };
  }

  function fmtMoney(n) {
    return Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
  }

  function fmtMoneyDecimal(n) {
    // ใช้เฉพาะคอลัมน์ "ก่อนปัด" ที่ต้องเห็นเศษสตางค์ชัดๆ ว่าทำไมถึงถูกปัดขึ้นไปเท่านั้น
    return Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function roundUp10(v) {
    return Math.ceil(Math.round(v * 1e6) / 1e6 / 10) * 10;
  }


  // ---------- ปีงบประมาณปัจจุบัน (ใช้ร่วมกันทั้ง workflow) ----------
  let activeFiscalYear = null;

  function validFiscalYear(value) {
    const fy = Number(value);
    return Number.isInteger(fy) && fy >= 2500 && fy <= 3000 ? fy : null;
  }

  function setActiveFiscalYear(value, { persist = true, notify = false } = {}) {
    const fy = validFiscalYear(value);
    activeFiscalYear = fy;
    const calcInput = document.getElementById("calcFiscalYear");
    if (calcInput) calcInput.value = fy ? String(fy) : "";
    if (persist) {
      if (fy) localStorage.setItem("salaryRaise.activeFiscalYear", String(fy));
      else localStorage.removeItem("salaryRaise.activeFiscalYear");
    }
    const badge = document.getElementById("activeFiscalYearBadge");
    if (badge) badge.textContent = fy ? `ปีงบประมาณ ${fy}` : "ยังไม่ได้เลือกปีงบประมาณ";
    const workflowSub = document.getElementById("workflowStepSub");
    if (workflowSub) workflowSub.textContent = fy
      ? `ตรวจสอบข้อมูลและคะแนนของปี ${fy} แล้วไปคำนวณต่อได้เลย`
      : "ยังไม่ได้เลือกปีงบประมาณ — เลือกปีจากขั้นตอนนำเข้าหรือบริบทปีงบประมาณด้านบนก่อน";
    const selector = document.getElementById("activeFiscalYearSelect");
    if (selector) selector.value = fy ? String(fy) : "";
    if (notify && fy) toast(`เปลี่ยนปีงบประมาณปัจจุบันเป็น ${fy} แล้ว`);
    return fy;
  }

  function getActiveFiscalYear(required = true) {
    const fy = validFiscalYear(activeFiscalYear);
    if (!fy && required) {
      toast("กรุณาเลือกปีงบประมาณก่อน โดยเลือก/นำเข้าปีจากแท็บนำเข้าข้อมูล", true);
      return null;
    }
    return fy;
  }

  function restoreActiveFiscalYear() {
    const saved = validFiscalYear(localStorage.getItem("salaryRaise.activeFiscalYear"));
    setActiveFiscalYear(saved, { persist: false });
  }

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

  // ================= หน่วยงาน =================
  async function loadDepartments() {
    const rows = await api("/api/departments"); // เรียงตามลำดับที่ตั้งไว้แล้ว (sort_order) จาก backend
    const tbody = document.getElementById("deptTableBody");
    tbody.innerHTML = "";
    rows.forEach((d, i) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="row-seq">
          <button class="btn small" data-move="up" data-id="${d.dept_id}" title="ย้ายขึ้น" ${i === 0 ? "disabled" : ""}>▲</button>
          <button class="btn small" data-move="down" data-id="${d.dept_id}" title="ย้ายลง" ${i === rows.length - 1 ? "disabled" : ""}>▼</button>
        </td>
        <td>${d.dept_id}</td>
        <td class="left">${escapeHtml(d.dept_name)}</td>
        <td><button class="btn danger small" data-id="${d.dept_id}">ลบ</button></td>`;
      tr.querySelector("button.btn.danger").addEventListener("click", async () => {
        if (!confirm("ลบหน่วยงานนี้หรือไม่?")) return;
        await api(`/api/departments/${d.dept_id}`, "DELETE");
        await loadDepartments();
        await loadDeptOptions();
        toast("ลบหน่วยงานแล้ว");
      });
      tr.querySelectorAll("button[data-move]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const dir = btn.dataset.move;
          const idx = rows.findIndex((x) => x.dept_id === d.dept_id);
          const swapWith = dir === "up" ? idx - 1 : idx + 1;
          if (swapWith < 0 || swapWith >= rows.length) return;
          const newOrder = rows.map((x) => x.dept_id);
          [newOrder[idx], newOrder[swapWith]] = [newOrder[swapWith], newOrder[idx]];
          try {
            await api("/api/departments/reorder", "POST", { dept_ids: newOrder });
            await loadDepartments();
          } catch (e) {
            toast(e.message, true);
          }
        });
      });
      tbody.appendChild(tr);
    });
    return rows;
  }

  function initDeptTab() {
    document.getElementById("addDeptBtn").addEventListener("click", async () => {
      const input = document.getElementById("deptNameInput");
      const name = input.value.trim();
      if (!name) return toast("กรุณาระบุชื่อหน่วยงาน", true);
      await api("/api/departments", "POST", { name });
      input.value = "";
      await loadDepartments();
      await loadDeptOptions();
      toast("เพิ่มหน่วยงานแล้ว");
    });
  }

  // v1.38.18: จัดการแผนที่ "ตำแหน่ง -> กลุ่มงาน" ได้จากหน้าเว็บโดยตรง — เดิมมีแค่ค่าเริ่มต้นว่างเปล่า
  // (DEFAULT_POSITION_JOB_GROUP_MAP = {}) และไม่มีทางแก้ได้เลยตั้งแต่ฟอร์ม "ข้อมูลพนักงาน" ถูกลบไป
  // (v1.37.79) แผนที่นี้ใช้เป็น fallback ตอนนำเข้า Excel เท่านั้น (ดู resolve_job_group ใน
  // import_data.py) ไม่แก้ข้อมูลพนักงานที่มีอยู่แล้วย้อนหลัง
  function renderPosJobGroupTable() {
    const tbody = document.getElementById("posJobGroupTableBody");
    const entries = Object.entries(positionJobGroupMapCache).sort((a, b) => genericCompare(a[0], b[0]));
    if (!entries.length) {
      tbody.innerHTML = `<tr><td colspan="3" class="empty-state">ยังไม่มีตำแหน่งไหนผูกกลุ่มงานไว้</td></tr>`;
      return;
    }
    tbody.innerHTML = entries.map(([title, gid]) => `
      <tr>
        <td class="left">${escapeHtml(title)}</td>
        <td>${escapeHtml(jobGroupLabel(gid) || gid)}</td>
        <td><button type="button" class="btn danger btn-sm pos-job-group-delete-btn" data-title="${escapeHtml(title)}">ลบ</button></td>
      </tr>`).join("");
  }

  function initPosJobGroupTab() {
    const select = document.getElementById("posJobGroupSelect");
    select.innerHTML = jobGroupOptionsCache.map((g) => `<option value="${g.id}">${escapeHtml(g.label)}</option>`).join("");
    renderPosJobGroupTable();

    document.getElementById("addPosJobGroupBtn").addEventListener("click", async () => {
      const titleInput = document.getElementById("posJobGroupTitleInput");
      const title = titleInput.value.trim();
      if (!title) return toast("กรุณาระบุชื่อตำแหน่ง", true);
      const gid = select.value;
      const updated = { ...positionJobGroupMapCache, [title]: gid };
      await api("/api/employees/position-job-group-map", "PUT", { mapping: updated });
      positionJobGroupMapCache = updated;
      titleInput.value = "";
      renderPosJobGroupTable();
      toast(`ผูก "${title}" กับ "${jobGroupLabel(gid)}" แล้ว`);
    });

    document.getElementById("posJobGroupTableBody").addEventListener("click", async (ev) => {
      const btn = ev.target.closest(".pos-job-group-delete-btn");
      if (!btn) return;
      const title = btn.dataset.title;
      const updated = { ...positionJobGroupMapCache };
      delete updated[title];
      await api("/api/employees/position-job-group-map", "PUT", { mapping: updated });
      positionJobGroupMapCache = updated;
      renderPosJobGroupTable();
      toast(`ลบ "${title}" ออกจากแผนที่แล้ว`);
    });
  }

  // ================= พนักงาน =================
  let deptOptionsCache = [];
  let jobGroupOptionsCache = [];
  let positionJobGroupMapCache = {};

  async function loadPositionJobGroupMap() {
    positionJobGroupMapCache = await api("/api/employees/position-job-group-map", "GET");
  }

  async function loadDeptOptions() {
    deptOptionsCache = await api("/api/departments");
  }

  async function loadJobGroupOptions() {
    const data = await api("/api/settings/job-group-salary-ranges", "GET");
    jobGroupOptionsCache = data.ranges;
  }

  function jobGroupLabel(id) {
    const g = jobGroupOptionsCache.find((x) => x.id === id);
    return g ? g.label : "";
  }

  function jobGroupCeilingCellHtml(e) {
    // v1.38.15: เดิมคอลัมน์ "กลุ่มงาน" โชว์แค่ชื่อกลุ่ม ไม่บอกเพดานที่ใช้จริงหรือคนนี้อยู่ในเพดานไหม —
    // ต่อท้ายด้วยช่วงเงินเดือน (ขั้นต่ำ-ขั้นสูง) ของกลุ่มนั้น พร้อมเตือนสีแดงถ้าเงินเดือนปัจจุบันหลุด
    // เพดาน (สูง/ต่ำกว่าที่ตั้งไว้) ให้เห็นได้จากตารางเดียวโดยไม่ต้องไปเทียบกับหน้าตั้งค่าเอง
    if (!e.job_group) return `<span class="hint">— ไม่ได้ระบุ —</span>`;
    const g = jobGroupOptionsCache.find((x) => x.id === e.job_group);
    if (!g) return escapeHtml(e.job_group);
    const salary = Number(e.current_salary) || 0;
    const min = Number(g.min) || 0;
    const max = Number(g.max) || 0;
    const outOfRange = salary > 0 && (salary < min || salary > max);
    const rangeText = `${fmtMoney(min)}–${fmtMoney(max)} บาท`;
    return `${escapeHtml(g.label)}<br><span class="hint${outOfRange ? " job-group-out-of-range" : ""}" title="เพดานกลุ่มงาน ${escapeHtml(g.label)}: ${rangeText}">${outOfRange ? "⚠ " : ""}${rangeText}</span>`;
  }

  let empRowsCache = [];
  const empSortComparators = {
    position_no: (a, b) => comparePositionNo(a.position_no, b.position_no),
    full_name: (a, b) => genericCompare(a.full_name, b.full_name),
    position_title: (a, b) => genericCompare(a.position_title, b.position_title),
    job_group: (a, b) => genericCompare(jobGroupLabel(a.job_group), jobGroupLabel(b.job_group)),
    dept_name: (a, b) => genericCompare(a.dept_name, b.dept_name),
    start_date: (a, b) => genericCompare(a.start_date, b.start_date),
    end_date: (a, b) => genericCompare(a.end_date, b.end_date),
    current_salary: (a, b) => genericCompare(Number(a.current_salary) || 0, Number(b.current_salary) || 0),
  };

  function renderEmpTable() {
    const rows = applyTableSort("empTable", empRowsCache, empSortComparators);
    const tbody = document.getElementById("empTableBody");
    tbody.innerHTML = "";
    rows.forEach((e) => {
      const tr = document.createElement("tr");
      tr.dataset.id = e.emp_id;
      tr.innerHTML = `
        <td>${escapeHtml(e.position_no || "")}</td>
        <td class="left">${escapeHtml(e.full_name)}</td>
        <td class="left">${escapeHtml(e.position_title || "")}</td>
        <td class="left">${jobGroupCeilingCellHtml(e)}</td>
        <td class="left">${escapeHtml(e.dept_name || "")}</td>
        <td>${e.start_date || ""}</td>
        <td>${e.end_date || ""}</td>
        <td>${fmtMoney(e.current_salary)}${e.current_salary_fiscal_year ? ` <span class="hint">(ปี ${e.current_salary_fiscal_year})</span>` : ` <span class="hint">(เงินเดือนตั้งต้น)</span>`}${cappedHistoryBadgeHtml(e)}</td>
        <td><button type="button" class="btn danger btn-sm emp-row-delete-btn" data-id="${e.emp_id}" data-name="${escapeHtml(e.full_name)}">ลบ</button></td>`;
      tbody.appendChild(tr);
    });
  }

  /** [v1.46.0] สถิติย้อนหลัง: เคยติดเพดานกลุ่มงานกี่ปี ควรได้แต่ไม่ได้รวมเท่าไร (ชี้เมาส์ดูรายปี) */
  function cappedHistoryBadgeHtml(e) {
    const total = Number(e.capped_shortfall_total || 0);
    if (!(total > 0)) return "";
    const lines = (e.capped_history || []).map((h) =>
      `ปี ${h.fiscal_year}: ควรได้ ${fmtMoney(h.amount_before_cap)} ได้จริง ${fmtMoney(h.amount_increase)} ขาด ${fmtMoney(h.capped_shortfall)}`);
    return `<div class="pct-hint capped-gap" title="${escapeHtml(lines.join("\n"))}">ติดเพดาน ${e.capped_years} ปี · ขาดรวม ${fmtMoney(total)} ฿</div>`;
  }

  async function loadEmployees() {
    const fy = getActiveFiscalYear(false);
    const rows = await api(fy ? `/api/employees?fiscal_year=${fy}` : "/api/employees");
    empRowsCache = rows;
    renderEmpTable();
    return rows;
  }

  function initEmployeeTab() {
    wireSortableHeaders("empTable", () => renderEmpTable());
    document.getElementById("importNoticeBadge")?.addEventListener("click", () => {
      toggleImportNoticeDetail();
    });
    // v1.37.79: เอากล่อง "ข้อมูลพนักงาน" (ฟอร์มดู+ลบทีละคน) ออกทั้งกล่องตามที่ผู้ใช้ขอ — ตารางรายชื่อ
    // ก็แสดงข้อมูลครบอยู่แล้ว ไม่ต้องมีฟอร์มซ้ำข้างบนอีก เหลือแค่ปุ่ม "ลบ" ต่อแถวในตารางแทนปุ่มลบใน
    // ฟอร์มเดิม (ต้องเลือกก่อนถึงจะลบได้) — คลิกลบแล้ว confirm เหมือนเดิม
    document.getElementById("empTableBody").addEventListener("click", async (ev) => {
      const btn = ev.target.closest(".emp-row-delete-btn");
      if (!btn) return;
      const id = btn.dataset.id;
      if (!confirm(`ลบ "${btn.dataset.name}" และประวัติที่เกี่ยวข้องหรือไม่?`)) return;
      await api(`/api/employees/${id}`, "DELETE");
      await loadEmployees();
      toast("ลบพนักงานแล้ว");
    });
  }

  async function refreshEvalYearIfNeeded() {
    const empTab = document.getElementById("tab-emp");
    if (empTab.classList.contains("active")) await loadEvalTable();
  }

  // ================= บันทึกคะแนนประเมิน =================
  function renderEvalEmptyState() {
    const tbody = document.getElementById("evalTableBody");
    if (!tbody) return;
    tbody.innerHTML = `<tr><td colspan="8" class="empty-state">ยังไม่ได้เลือกปีงบประมาณ — เมื่อเลือกปีจากขั้นตอนนำเข้าแล้ว รายชื่อจะปรากฏที่นี่อัตโนมัติ</td></tr>`;
  }

  async function loadEvalTable() {
    const fy = getActiveFiscalYear();
    if (!fy) { renderEvalEmptyState(); return; }
    const rows = await api(`/api/evaluations?fiscal_year=${fy}`);
    const tbody = document.getElementById("evalTableBody");
    tbody.innerHTML = "";
    rows.forEach((r) => {
      const tr = document.createElement("tr");
      tr.dataset.empId = r.emp_id;
      tr.innerHTML = `
        <td class="left">${escapeHtml(r.full_name)}</td>
        <td data-field="r1_1">${r.r1_1 ?? ""}</td>
        <td data-field="r1_2">${r.r1_2 ?? ""}</td>
        <td data-field="r1_total">${r.r1_total ?? ""}</td>
        <td data-field="r2_1">${r.r2_1 ?? ""}</td>
        <td data-field="r2_2">${r.r2_2 ?? ""}</td>
        <td data-field="r2_total">${r.r2_total ?? ""}</td>
        <td data-field="final_score">${r.final_score ?? ""}</td>`;
      tbody.appendChild(tr);
    });
  }

  function initEvalTab() {
    renderEvalEmptyState();
  }

  function syncCalcFiscalYearFromContext() {
    const input = document.getElementById("calcFiscalYear");
    if (input) input.value = activeFiscalYear ? String(activeFiscalYear) : "";
    prefillCarryOptions();  // [v1.42.0] ตัวเลือกยอดสะสมของปีนี้
    refreshStaleNotice().catch(() => {});
  }

  // ================= คำนวณเลื่อนค่าตอบแทน =================
  let calcResults = [];
  let calcSummary = {};
  let pendingImpactSnapshot = null; // snapshot ก่อนปรับมือ เพื่ออธิบายผลกระทบต่อทั้งงบและคนอื่น

  // ---- scenario (แบบคำนวณ) state: เก็บในเบราว์เซอร์เท่านั้น ปิดแท็บแล้วหาย ไม่ยิงลง server ----
  let scenarios = [];        // [{ id, name, results, summary, method, decimalPlaces }]
  // v1.39.0: ลายเซ็นของผลที่บันทึกล่าสุด — ใช้ตัดสินว่ามีงานที่ยังไม่ได้บันทึกไหม (เตือนก่อนปิดแท็บ/แถบขั้นตอน)
  let lastSavedSignature = null;
  function calcResultsSignature() {
    return JSON.stringify((calcResults || []).map((r) => [r.emp_id, r.amount_increase, r.eligible]));
  }
  let activeScenarioId = null;
  let scenarioCounter = 0;
  let scenariosFiscalYear = null;  // ปีงบที่ scenario ชุดปัจจุบันใช้อยู่ - เปลี่ยนปีต้องเริ่มใหม่เสมอ

  function getActiveScenario() {
    return scenarios.find((s) => s.id === activeScenarioId) || null;
  }

  /** ปุ่ม "ส่งออก Excel" มีผลกับผลคำนวณเท่านั้น ไม่มีประโยชน์อะไรก่อนกด "คำนวณ" ครั้งแรก — ซ่อนไว้จนกว่า
   * จะมีผลจริง แทนที่จะโชว์ค้างเป็นปุ่มสีจางกดไม่ได้ (v1.38.11: select "กำลังดู" ไม่ต้อง toggle จากที่นี่
   * แล้ว เพราะมี updateActiveScenarioBadge() จัดการ hidden ของตัวเองอยู่แล้วตามว่ามี active scenario
   * หรือยัง ซึ่งจะเป็นจริงพร้อมกับตอนมีผลคำนวณครั้งแรกพอดีอยู่แล้วโดยธรรมชาติ ไม่ต้องคุมซ้ำสองที่) */
  function setCalcPostActionsVisible(visible) {
    document.getElementById("calcExportBtn")?.classList.toggle("hidden", !visible);
  }

  /** v1.37.48: โชว์ว่าควรพิมพ์ T เท่าไรถึงจะใช้วงเงินได้เต็มที่สำหรับรูปแบบที่เลือกอยู่ — ผู้ใช้เคยงงว่า
   * พิมพ์ T=6 (เพดานสูงสุด) แล้วทำไมเงินยังเหลือ (T คือ % ของคนคะแนนสูงสุดคนเดียว ไม่ใช่ % ที่ทุกคนได้
   * เท่ากัน คนอื่นได้น้อยกว่าตามรูปแบบไล่ลดเสมอ) เลขแนะนำนี้มาจาก summary.custom_suggested_top_pct ซึ่ง
   * backend คำนวณด้วย floor_ratio เดียวกับที่โหมด "กำหนดเอง" จะใช้จริง (ดู calc.py/allocation.py) จึง
   * รับประกันว่าเอาเลขนี้ไปพิมพ์ในช่อง T จริงจะได้ผลลัพธ์ตรงกับที่แนะนำเป๊ะ ไม่ใช่แค่เลขอ้างอิงเฉยๆ */
  function updateCustomTopPctHint() {
    const hint = document.getElementById("customTopPctHint");
    if (!hint) return;
    const method = document.getElementById("calcMethod")?.value;
    const suggested = calcSummary.custom_suggested_top_pct;
    if (method !== "custom" || suggested == null) {
      hint.style.display = "none";
      hint.innerHTML = "";
      return;
    }
    const remaining = Number(calcSummary.remaining || 0);
    const typed = document.getElementById("customTopPct")?.value.trim();
    const matchesSuggested = typed !== "" && Math.abs(Number(typed) - suggested) < 0.005;
    const topupMode = document.getElementById("customTopupMode")?.value || "none";
    // v1.37.49: ถ้ายังเหลืองบและยังไม่ได้เปิดโหมดแบ่งเศษ ชวนลองเปิดแทนแค่บอกว่า "เหลือ" เฉยๆ
    const topupSuggestNote = (remaining > 0.5 && topupMode === "none")
      ? ` ถ้าอยากให้ระบบช่วยแบ่งเศษนี้ให้คนที่ยังไม่ถึงเพดานอัตโนมัติ ลองเปิด "แบ่งวงเงินคงเหลือ" ด้านบนดูได้`
      : "";
    const leftoverNote = remaining > 0.5
      ? ` (ที่ค่านี้จะเหลืองบ ~${fmtMoney(Math.max(0, remaining))} บาท — เหลือได้เพราะมีแค่คนคะแนนสูงสุดที่ได้ % นี้เต็ม คนอื่นได้น้อยกว่าตามรูปแบบไล่ลดเสมอ ไม่ใช่ทุกคนได้เท่ากัน${topupSuggestNote})`
      : "";
    hint.style.display = "block";
    hint.innerHTML = matchesSuggested
      ? `✓ % สูงสุดตอนนี้ (${suggested.toFixed(2)}%) ใช้วงเงินได้เต็มที่สุดแล้วสำหรับรูปแบบนี้${leftoverNote}`
      : `<svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M9 18h6'/><path d='M10 22h4'/><path d='M15.1 14c.2-1 .7-1.7 1.5-2.5A5.5 5.5 0 1 0 7.5 11.5c.7.7 1.3 1.5 1.5 2.5'/></svg> แนะนำ: % สูงสุด ≈ <strong>${suggested.toFixed(2)}%</strong> จะใช้วงเงินได้เต็มที่สุดสำหรับรูปแบบนี้${leftoverNote} <button type="button" class="btn small" id="useCustomTopPctSuggestBtn">ใช้ค่านี้</button>`;
    const useBtn = document.getElementById("useCustomTopPctSuggestBtn");
    if (useBtn) {
      useBtn.addEventListener("click", () => {
        const input = document.getElementById("customTopPct");
        if (input) input.value = suggested.toFixed(2);
        runCalculate().catch((e) => toast(e.message, true));
      });
    }
    // v1.37.54: แยกกล่องรายชื่อออกมาต่างหาก (chip แถวเดียว) แทนที่จะยัดในประโยคเดียวกับ hint
    // ข้างบน — เดิมทำให้พารากราฟยาวจนบัง UI ด้านล่าง (ดู CHANGELOG v1.37.54)
    const suggestBox = document.getElementById("leftoverSuggestBox");
    if (suggestBox) {
      const list = calcSummary.leftover_suggestions || [];
      if (remaining > 0.5 && list.length > 0) {
        const chips = list
          .map((s) => `<span class="chip">${s.full_name} <span class="amt">+${fmtMoney(s.headroom_amount)}฿</span></span>`)
          .join("");
        suggestBox.innerHTML = `<span class="label"><svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M9 18h6'/><path d='M10 22h4'/><path d='M15.1 14c.2-1 .7-1.7 1.5-2.5A5.5 5.5 0 1 0 7.5 11.5c.7.7 1.3 1.5 1.5 2.5'/></svg> ควรเพิ่มให้ก่อน (คะแนนสูงสุดก่อน):</span>${chips}`;
        suggestBox.classList.remove("hidden");
      } else {
        suggestBox.innerHTML = "";
        suggestBox.classList.add("hidden");
      }
    }
  }

  /** v1.37.56: ตารางเทียบผลของ T หลายค่าในครั้งเดียว — เดิมต้องพิมพ์ T ทีละค่าแล้วกดคำนวณใหม่ทุกครั้ง
   * ถึงจะเทียบได้ว่าค่าไหนเหมาะ โดยเฉพาะตอนต้องชั่งน้ำหนักระหว่าง "แยกคนเก่งให้ชัด" กับ "ไม่ลงโทษคน
   * คะแนนรองมากเกินไป" คลิกแถวไหนก็เอา T ค่านั้นไปคำนวณจริงได้ทันที */
  /** v1.37.66: เติมค่า "ขั้นลดหลั่นต่ออันดับ" จากหน้าตั้งค่าของปีที่กำลังทำ ลงในช่องบนหน้าคำนวณ เพื่อให้
   * ผู้ใช้เห็นค่าที่กำลังใช้อยู่จริง (ไม่ใช่ช่องว่างเปล่าที่ต้องเดาเอง) แล้วแก้ทับเฉพาะรอบนี้ได้ถ้าต้องการ */

  /** v1.37.73: ขยายตาราง Matrix เต็มจอ — refactor ให้ใช้ Fullscreen API ของเบราว์เซอร์จริง
   * (Element.requestFullscreen()) แทนการจำลองด้วย position:fixed + ซ่อนส่วนอื่นด้วย CSS selector เอง
   *
   * เหตุผลที่เปลี่ยน: วิธีจำลองเดิม (v1.37.67-72) ต้องเดาโครง DOM ทุกครั้งว่า element ไหนควรถูกซ่อน
   * ระหว่างเต็มจอ พังซ้ำ 2 รอบติดเพราะเดาความลึกผิด (ครั้งแรกไปจับ .card ทั้งก้อน ครั้งที่สองยังหาสาเหตุ
   * ที่แท้จริงไม่เจอ) — Fullscreen API ของเบราว์เซอร์ทำสิ่งนี้ให้ "ถูกต้องโดยธรรมชาติ" อยู่แล้ว:
   * เบราว์เซอร์จะซ่อนทุกอย่างนอก element ที่สั่ง fullscreen ให้เอง ไม่ต้องเขียน selector ไล่ซ่อนเองเลย
   * ต่อให้โครง HTML เปลี่ยนไปยังไงในอนาคตก็ไม่มีทางพังแบบเดิมอีก เพราะไม่ได้พึ่งการเดาโครงสร้างอะไรทั้งสิ้น
   *
   * ผลพลอยได้: ปุ่ม Esc ของเบราว์เซอร์จัดการให้เองอัตโนมัติ (ไม่ต้องดักด้วย keydown เอง) และ
   * fullscreenchange event เป็นแหล่งความจริงเดียวว่ากำลังเต็มจออยู่จริงไหม (ไม่ใช่ตัวแปร JS ที่อาจหลุด
   * sync กับสถานะจริงได้เหมือนที่ผ่านมา) */
  function isMatrixFullscreen() {
    return document.fullscreenElement === document.getElementById("calcPopoutScope");
  }

  function enterMatrixFullscreen() {
    const scope = document.getElementById("calcPopoutScope");
    if (!scope || !scope.requestFullscreen) {
      toast("เบราว์เซอร์นี้ไม่รองรับโหมดเต็มจอ ลองใช้ Chrome/Edge/Firefox รุ่นล่าสุด", true);
      return;
    }
    scope.requestFullscreen().catch((e) => toast("ขยายเต็มจอไม่สำเร็จ: " + e.message, true));
  }

  function exitMatrixFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  }

  function syncMatrixExpandBtn() {
    const fs = isMatrixFullscreen();
    const btn = document.getElementById("matrixExpandBtn");
    if (btn) {
      btn.textContent = fs ? "✕ ย่อกลับ (Esc)" : "⤢ ขยายเต็มจอ";
      btn.title = fs
        ? "ย่อกลับเป็นขนาดปกติ (กด Esc ก็ได้)"
        : "ขยายเต็มจอ — กดช่องไหนก็เข้าไปแก้ไขรายละเอียดคนนั้นได้เต็มหน้าจอ แล้วกลับมาที่ตารางได้เลย";
      btn.onclick = () => { if (isMatrixFullscreen()) exitMatrixFullscreen(); else enterMatrixFullscreen(); };
    }
    // v1.37.69: หน้ารายละเอียดก็เป็นเต็มจอได้ด้วย จึงต้องมีปุ่มย่อกลับที่หัวหน้านั้นเหมือนกัน
    const detailHead = document.querySelector("#calcScenarioDetail .scenario-detail-head");
    if (detailHead) {
      let exitBtn = detailHead.querySelector(".fullscreen-exit-btn");
      if (fs && !exitBtn) {
        exitBtn = document.createElement("button");
        exitBtn.type = "button";
        exitBtn.className = "btn small fullscreen-exit-btn";
        exitBtn.textContent = "✕ ย่อกลับ (Esc)";
        exitBtn.addEventListener("click", exitMatrixFullscreen);
        detailHead.appendChild(exitBtn);
      } else if (!fs && exitBtn) {
        exitBtn.remove();
      }
    }
  }

  // v1.37.73: fullscreenchange คือแหล่งความจริงเดียว ไม่ว่าจะออกด้วยปุ่ม/Esc/เบราว์เซอร์เอง event นี้ยิงเสมอ
  document.addEventListener("fullscreenchange", () => {
    document.body.classList.toggle("matrix-fullscreen-open", isMatrixFullscreen());
    syncMatrixExpandBtn();
  });

  /** v1.37.70: บันทึก "ขั้นลดหลั่นต่ออันดับ" ที่แก้ในหน้าคำนวณ ลงเป็นค่าของปีงบนั้น
   * ส่งเฉพาะฟิลด์นี้ฟิลด์เดียว — backend merge กับค่าเดิมอยู่แล้ว ค่าตั้งค่าอื่นจึงไม่ถูกแตะ */
  async function saveRankStepToFiscalYear() {
    const input = document.getElementById("customRankStep");
    const fy = getActiveFiscalYear(false);
    if (!input || !fy) return;
    const raw = input.value.trim();
    if (raw === "") return;                       // เว้นว่าง = ไม่เปลี่ยนค่าที่บันทึกไว้
    const val = Number(raw);
    if (!Number.isFinite(val) || val < 0) return; // ค่าไม่ถูกต้อง ไม่ต้องบันทึก
    try {
      await api("/api/settings/fiscal-year", "POST", {
        fiscal_year: fy, values: { rank_step_percent: val },
      });
      toast(`บันทึกขั้นลดหลั่นต่ออันดับ ${val}% เป็นค่าของปีงบ ${fy} แล้ว`);
    } catch (e) {
      toast("บันทึกค่าขั้นลดหลั่นไม่สำเร็จ: " + e.message, true);
    }
  }

  // ---------- [v1.42.0] ยอดสะสม (ส่วนที่ควรได้แต่ติดเพดานกลุ่มงาน) ----------
  /** [v1.46.0] โหมดส่วนเกินเพดานกลุ่มงาน: "0" แบ่งให้คนอื่น, "1" เก็บสะสม, "2" แบ่ง + บันทึกสถิติ */
  function carryModeOf(v) {
    if (v === true) return "1";
    const n = Math.round(Number(v));
    return n === 1 || n === 2 ? String(n) : "0";
  }

  // ตัวเลือก "ส่วนที่เกินเพดานกลุ่มงาน": แต่ละแบบทำอะไร + ดูผลตรงไหน (ใช้ทั้งหน้าคำนวณและหน้าตั้งค่า)
  const OVERFLOW_EXPLAIN = {
    "0": {
      title: "แบ่งให้คนอื่นที่ยังไม่ชนเพดาน",
      what: "คนชนเพดานได้เลื่อนแค่ถึงเพดาน เงินส่วนที่ได้ไม่ครบกลับเข้าวงเงิน แล้วแบ่งเพิ่มให้คนที่ยังไม่ชนเพดาน",
      see: "ตารางผล: คนชนเพดานมีหมายเหตุ \"ถูกจำกัดไม่ให้เกินเพดานกลุ่มงาน\" · คนอื่นได้ % เพิ่มจากวงเงินเหลือ · ไม่มีบันทึกย้อนหลังว่าคนชนเพดานควรได้เท่าไร",
    },
    "2": {
      title: "แบ่งให้คนอื่น + บันทึกสถิติ",
      what: "จ่ายเงินเหมือนแบบแรกทุกบาท ต่างกันแค่บันทึกไว้ด้วยว่าคนชนเพดานควรได้เท่าไร ขาดไปเท่าไร (ไม่ได้จ่ายส่วนที่ขาด)",
      see: "ตารางผล: ช่อง % สุดท้ายของคนชนเพดานมีบรรทัด \"ควรได้ … · ขาด … ฿\" · กล่องสรุปบอกยอดขาดรวม · ดูย้อนหลังได้ที่หน้าพนักงาน และในไฟล์ส่งออกครบถ้วน",
    },
    "1": {
      title: "เก็บสะสมไว้ให้คนนั้น (ยกยอดข้ามปี)",
      what: "ส่วนที่ได้ไม่ครบไม่แบ่งให้ใคร เก็บเป็นยอดสะสมของคนนั้น ปีที่เพดานขยับ (มีที่ว่างใต้เพดาน) ระบบจ่ายยอดสะสมก่อน โดยใช้วงเงินของปีนั้น",
      see: "ตารางผล: คนชนเพดานมีป้ายยอดสะสมเพิ่ม · กล่องสรุปบอกยอดสะสมเพิ่ม/จ่าย/ยกไป · ชีต \"ตั้งต้นปีถัดไป\" มียอดยกไป · ไฟล์ส่งออกครบถ้วนมีบัญชียอดสะสมรายก้อน",
    },
  };

  let overflowRows = null;
  let overflowSummary = null;  // ผลคำนวณล่าสุดของปีที่เลือก (ตารางหลักอาจยังไม่โหลดจนกด "ดูรายละเอียด")

  /** กล่องอธิบายตัวเลือกที่เลือกอยู่ + (ถ้ามีผลคำนวณ) ผลจริงของปีนี้ */
  function renderOverflowExplain(boxId, mode, rows) {
    const box = document.getElementById(boxId);
    if (!box) return;
    const ex = OVERFLOW_EXPLAIN[String(mode)] || OVERFLOW_EXPLAIN["0"];
    let html = `<b>เลือกอยู่: ${escapeHtml(ex.title)}</b><ul><li>${escapeHtml(ex.what)}</li>`
      + `<li><b>ดูผลที่:</b> ${escapeHtml(ex.see)}</li></ul>`;
    if (rows && rows.length) {
      const capped = rows.filter((r) => r.capped_by_job_group_ceiling);
      if (!capped.length) {
        html += `<div class="oe-effect">ผลปีนี้: <b>ไม่มีใครชนเพดานกลุ่มงาน</b> — เลือกแบบไหนผลเงินก็เท่ากัน</div>`;
      } else {
        const lost = capped.reduce((t, r) => t + Math.max(0, Number(r.amount_before_cap || 0)
          - Math.max(0, Number(r.amount_increase || 0) - Number(r.carry_paid || 0))), 0);
        const shared = rows.reduce((t, r) => t + Number(r.job_group_topup_amount || 0), 0);
        const where = String(mode) === "1"
          ? `เก็บเป็นยอดสะสมของคนนั้น ${fmtMoney(capped.reduce((t, r) => t + Number(r.carry_added || 0), 0))} บาท`
          : `แบ่งให้คนที่ยังไม่ชนเพดาน ${fmtMoney(shared)} บาท` + (String(mode) === "2" ? " (บันทึกยอดขาดไว้เป็นสถิติ)" : "")
            + (overflowSummary && overflowSummary.remaining_reason
              ? `<br>วงเงินคงเหลือ ${fmtMoney(overflowSummary.remaining)} บาท: ${escapeHtml(overflowSummary.remaining_reason)}` : "");
        const names = capped.slice(0, 5).map((r) => `${escapeHtml(r.full_name)} (ขาด ${fmtMoney(Math.max(0,
          Number(r.amount_before_cap || 0) - Math.max(0, Number(r.amount_increase || 0) - Number(r.carry_paid || 0))))})`).join(", ");
        html += `<div class="oe-effect">ผลปีนี้: <b>ชนเพดาน ${capped.length} คน</b> ได้ไม่ครบรวม <b>${fmtMoney(lost)} บาท</b> → ${where}`
          + `<br>${names}${capped.length > 5 ? ` และอีก ${capped.length - 5} คน` : ""}</div>`;
      }
    } else if (boxId === "calcOverflowExplain") {
      html += `<div class="oe-effect">กด "คำนวณ" เพื่อดูว่าปีนี้มีใครชนเพดานบ้าง และเงินส่วนนั้นไปไหน</div>`;
    }
    box.innerHTML = html;
  }

  function syncCarryOptionSelects(mode, carryInBase, cappedPctFull) {
    const a = document.getElementById("calcOverflowCarry");
    const b = document.getElementById("calcCarryInBase");
    const c = document.getElementById("calcCappedPctFull");
    if (!a || !b) return;
    a.value = carryModeOf(mode);
    const overflowCarry = a.value === "1";
    b.value = carryInBase ? "1" : "0";
    if (c) c.value = cappedPctFull ? "1" : "0";
    document.getElementById("calcCarryInBaseWrap")?.classList.toggle("hidden", !overflowCarry);
    document.getElementById("calcCappedPctFullWrap")?.classList.toggle("hidden", !overflowCarry);
    renderOverflowExplain("calcOverflowExplain", a.value, overflowRows);
  }

  /** [v1.42.2] ช่อง % สุดท้าย: คนชนเพดานในโหมด "% เต็ม" โชว์ % ก่อนชนเพดาน + บอก % ของเงินจริงไว้ใต้ */
  function pctFinalCellHtml(r) {
    const dp = getActiveCalcDecimalPlaces();
    if (r.percent_display != null) {
      const notes = [];
      if (Number(r.carry_paid || 0) > 0) notes.push(`ไม่นับยอดสะสมที่จ่าย ${fmtMoney(r.carry_paid)}`);
      if (r.capped_by_job_group_ceiling && r.percent_display === r.percent_before_cap) notes.push("ส่วนเกินเพดานหักเก็บสะสม");
      return `${fmtPct(r.percent_display, dp)}<div class="carry-badge" title="% ตามผลประเมินของปีนี้ ไม่รวมยอดสะสมจากรอบก่อน — % ของเงินที่จ่ายทั้งหมด ${fmtPct(r.percent_final, dp)}">${notes.join(" · ") || "% ของการเลื่อนปีนี้"}</div>`;
    }
    let html = fmtPct(r.percent_final, dp);
    if (r.capped_by_job_group_ceiling && r.percent_before_cap != null && r.percent_before_cap !== r.percent_final) {
      html += `<div class="pct-hint" title="% ตามผลประเมินก่อนชนเพดานกลุ่มงาน">ตามเกณฑ์ ${fmtPct(r.percent_before_cap, dp)} · เต็มเพดาน</div>`;
    }
    html += cappedShortfallHtml(r);
    return html;
  }

  /** [v1.46.0] สถิติ "ควรได้แต่ติดเพดานกลุ่มงาน" ของปีนี้ — บันทึกไว้ดูย้อนหลัง ไม่ได้จ่าย */
  function cappedShortfallHtml(r) {
    const gap = Number(r.capped_shortfall || 0);
    if (!(gap > 0)) return "";
    return `<div class="pct-hint capped-gap" title="เงินเลื่อนปีนี้ตามผลประเมินที่ได้ไม่ครบเพราะเพดานกลุ่มงาน — บันทึกเป็นสถิติตอนกด &quot;บันทึกผล&quot; ดูย้อนหลังได้ที่หน้าพนักงาน">ควรได้ ${fmtMoney(r.amount_before_cap)} · ขาด ${fmtMoney(gap)} ฿</div>`;
  }

  async function prefillCarryOptions() {
    const fy = getActiveFiscalYear(false);
    overflowRows = null;
    overflowSummary = null;
    if (!fy) return;
    try {
      const data = await api(`/api/settings/fiscal-year/${fy}`);
      const eff = data.effective || data.defaults || {};
      syncCarryOptionSelects(eff.job_group_overflow_carry, Number(eff.carry_in_base) > 0,
        Number(eff.capped_pct_full) > 0);
    } catch (e) { /* ดึงไม่ได้ก็ใช้ค่าในหน้าจอไปก่อน */ }
  }

  async function saveCarryOptionsAndRecalc() {
    const fy = getActiveFiscalYear(true);
    if (!fy) return;
    const overflow = Number(document.getElementById("calcOverflowCarry").value);
    const inBase = Number(document.getElementById("calcCarryInBase").value);
    const pctFull = Number(document.getElementById("calcCappedPctFull")?.value || 0);
    syncCarryOptionSelects(overflow, inBase > 0, pctFull > 0);
    try {
      await api("/api/settings/fiscal-year", "POST", {
        fiscal_year: fy, values: { job_group_overflow_carry: overflow, carry_in_base: inBase, capped_pct_full: pctFull },
      });
      toast(`บันทึกเป็นค่าของปีงบ ${fy} แล้ว: ${overflow === 1 ? "เก็บสะสมไว้ให้" : overflow === 2 ? "แบ่งให้คนอื่น + บันทึกสถิติ" : "แบ่งให้คนอื่น"}`
        + (overflow === 1 ? ` · ฐาน ${inBase ? "เงินเดือน + ยอดสะสม" : "เงินเดือนจริง"}` : ""));
    } catch (e) {
      return toast("บันทึกตัวเลือกยอดสะสมไม่สำเร็จ: " + e.message, true);
    }
    // มีผลคำนวณอยู่แล้ว -> คำนวณใหม่เป็นแบบใหม่ ให้เทียบกับแบบเดิมได้ในตารางเปรียบเทียบ
    if (calcResults && calcResults.length) {
      document.getElementById("calcRunBtn")?.click();
    }
  }

  function carryBadgeHtml(r) {
    const n = (k) => Number(r[k] || 0);
    if (!n("carry_in") && !n("carry_added") && !n("carry_paid")) return "";
    const parts = [];
    if (n("carry_in")) parts.push(`ยกมา ${fmtMoney(n("carry_in"))}`);
    if (n("carry_paid")) parts.push(`จ่ายปีนี้ ${fmtMoney(n("carry_paid"))}`);
    if (n("carry_added")) parts.push(`สะสมเพิ่ม ${fmtMoney(n("carry_added"))}`);
    const out = r.carry_out ?? (n("carry_in") - n("carry_paid") + n("carry_added"));
    return `<div class="carry-badge" title="ยอดสะสม = ส่วนที่ควรได้แต่ติดเพดานกลุ่มงาน เก็บไว้จ่ายในปีที่เพดานขยับ"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8"/><path d="M12 13v8"/></svg> ${parts.join(" · ")} → ยกไป ${fmtMoney(out)}</div>`;
  }

  /** [v1.46.0] กล่องสรุป: ติดเพดานกลุ่มงานกี่คน ควรได้แต่ไม่ได้รวมเท่าไร (สถิติ) */
  function cappedSummaryHtml(s) {
    const total = Number(s.capped_shortfall_total || 0);
    if (!(total > 0)) return "";
    const how = s.overflow_carry ? "เก็บเป็นยอดสะสม" : "แบ่งให้คนอื่นแล้ว · บันทึกเป็นสถิติ";
    return `<div class="summary-item" title="เงินเลื่อนตามผลประเมินที่คนชนเพดานกลุ่มงานได้ไม่ครบ — บันทึกไว้ตอนกด &quot;บันทึกผล&quot; ดูย้อนหลังรายคนได้ที่หน้าพนักงาน">
        <span class="summary-label">ติดเพดานกลุ่มงาน ${Number(s.capped_count || 0)} คน — ควรได้แต่ไม่ได้ (${how})</span>
        <span class="summary-value">${fmtMoney(total)} ฿</span>
      </div>`;
  }

  function carrySummaryHtml(s) {
    const paid = Number(s.carry_paid_total || 0);
    const added = Number(s.carry_added_total || 0);
    const out = Number(s.carry_out_total || 0);
    if (!s.overflow_carry && !paid && !out) return "";
    return `<div class="summary-item" title="ยอดสะสมไม่ได้แบ่งให้คนอื่น จึงทำให้วงเงินคงเหลือสูงขึ้น">
        <span class="summary-label"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8"/><path d="M12 13v8"/></svg> ยอดสะสม — จ่ายปีนี้ ${fmtMoney(paid)} · กันไว้เพิ่มปีนี้ ${fmtMoney(added)}</span>
        <span class="summary-value">ยกไป ${fmtMoney(out)} ฿</span>
      </div>`;
  }

  async function prefillRankStepFromSettings() {
    const input = document.getElementById("customRankStep");
    if (!input || input.value.trim() !== "") return;  // ผู้ใช้พิมพ์เองไว้แล้ว อย่าไปทับ
    const fy = getActiveFiscalYear(false);
    if (!fy) return;
    try {
      const data = await api(`/api/settings/fiscal-year/${fy}`);
      const eff = data.effective || data.defaults || {};
      if (eff.rank_step_percent != null) input.value = eff.rank_step_percent;
    } catch (e) {
      /* ดึงไม่ได้ก็ปล่อยว่าง backend จะใช้ค่าจากตั้งค่าเองอยู่แล้ว */
    }
  }

  async function updateTSweepTable() {
    const box = document.getElementById("tSweepBox");
    const content = document.getElementById("tSweepContent");
    if (!box || !content) return;
    const method = document.getElementById("calcMethod")?.value;
    const fy = getActiveFiscalYear(false);  // false = ไม่เด้ง toast เตือน เพราะฟังก์ชันนี้ถูกเรียก
                                             // อัตโนมัติทุกครั้งที่สลับวิธี ไม่ใช่การกดสั่งของผู้ใช้โดยตรง
    if (method !== "custom" || !fy) {
      box.classList.add("hidden");
      return;
    }
    box.classList.remove("hidden");
    if (!box.open) return;  // ยังไม่กางออก ไม่ต้องยิง request ให้เปลือง
    content.textContent = "กำลังคำนวณ…";
    let rows;
    try {
      const body = {
        fiscal_year: fy,
        decimal_places: Number(document.getElementById("calcDecimalPlaces").value),
        method: "custom",
        custom_shape: document.getElementById("customShape").value,
        custom_topup_mode: document.getElementById("customTopupMode").value,
      };
      const fr = document.getElementById("customFloorRatio")?.value.trim();
      body.custom_floor_ratio = !fr ? null : Number(fr) / 100;
      const data = await api("/api/calculate/top-pct-sweep", "POST", body);
      rows = data.rows || [];
    } catch (e) {
      content.textContent = "คำนวณตารางเทียบไม่สำเร็จ: " + e.message;
      return;
    }
    if (!rows.length) {
      content.textContent = "ยังไม่มีข้อมูลพอสำหรับเทียบ (ต้องมีผู้มีสิทธิ์เลื่อนอย่างน้อย 1 คน)";
      return;
    }
    const typed = Number(document.getElementById("customTopPct")?.value);
    const html = `
      <table class="t-sweep-table">
        <thead><tr>
          <th>% สูงสุดที่ตั้ง</th><th>คนสูงสุดได้</th><th>คนต่ำสุดได้</th>
          <th>ต่ำสุดเทียบสูงสุด</th><th>ใช้งบ</th><th></th>
        </tr></thead>
        <tbody>
          ${rows.map((r) => {
            const flags = [];
            if (r.is_suggested) flags.push("อัตโนมัติ");
            if (r.is_best_budget_use) flags.push("ใช้งบคุ้มสุด");
            const cur = Math.abs(typed - r.top_pct_input) < 0.005 ? " is-current" : "";
            return `<tr class="t-sweep-row${cur}" data-t="${r.top_pct_input}" title="คลิกเพื่อใช้ % สูงสุด = ${r.top_pct_input.toFixed(2)}% คำนวณจริง">
              <td>${r.top_pct_input.toFixed(2)}</td>
              <td>${r.highest_percent.toFixed(2)}%</td>
              <td>${r.lowest_percent.toFixed(2)}%</td>
              <td>${r.lowest_vs_highest_ratio.toFixed(0)}%</td>
              <td>${fmtMoney(r.total_used)}</td>
              <td class="flag">${flags.join(" · ")}</td>
            </tr>`;
          }).join("")}
        </tbody>
      </table>
      <p class="t-sweep-note">"ต่ำสุดเทียบสูงสุด" ยิ่งตัวเลขน้อย = ช่วงห่างกันมาก (คนคะแนนรองได้น้อยกว่าคนคะแนนสูงสุดเยอะ) · ยิ่งมาก = ทุกคนได้ใกล้เคียงกัน · คลิกแถวไหนเพื่อใช้ค่านั้นคำนวณจริงได้เลย</p>`;
    content.innerHTML = html;
    content.querySelectorAll(".t-sweep-row").forEach((tr) => {
      tr.addEventListener("click", () => {
        const input = document.getElementById("customTopPct");
        if (input) input.value = Number(tr.dataset.t).toFixed(2);
        runCalculate().catch((e) => toast(e.message, true));
      });
    });
  }

  /** อัปเดตป้าย "กำลังดูแบบไหนอยู่" ข้างปุ่มบันทึก/ส่งออก — ปุ่มเหล่านั้นกระทำกับแบบที่กำลังดูอยู่
   * (activeScenarioId) เท่านั้น ไม่ใช่ทุกแบบ ผู้ใช้เดิมไม่มีทางรู้จากตรงนี้เลยว่าเป็นแบบไหน ต้องเลื่อนลง
   * ไปดูตารางเปรียบเทียบข้างล่างถึงจะเห็น — เรียกทุกครั้งที่ active scenario เปลี่ยน (สลับแบบ/คำนวณใหม่) */
  function updateActiveScenarioBadge() {
    const wrap = document.getElementById("activeScenarioSelectWrap");
    const select = document.getElementById("activeScenarioSelect");
    const hint = document.getElementById("exportScopeHint");
    if (!wrap || !select) return;
    const s = getActiveScenario();
    if (!s) {
      wrap.classList.add("hidden");
      select.innerHTML = "";
      if (hint) hint.style.display = "none";
      return;
    }
    // สร้าง option ใหม่ทุกครั้งที่จำนวน/ชื่อแบบเปลี่ยน (สร้าง/ลบแบบ) — ถูกกว่าเทียบ diff ทีละรายการ
    // เพราะจำนวนแบบมักไม่เกินหลักหน่วย ไม่กระทบ performance และประกันว่ารายการตรงกับ scenarios เสมอ
    // v1.38.12: ใช้ scenarioShortName() (แค่ "แบบที่ N") แทนชื่อเต็มที่มีวิธี/Max/Min/Floor ต่อท้าย —
    // select ตรงนี้แคบ ชื่อเต็มยาวเกินจนล้น ส่วนรายละเอียดเต็ม ๆ ยังดูได้จาก title ตอน hover/tap และ
    // จากตารางเปรียบเทียบ/Matrix ที่มีพื้นที่พออยู่แล้ว
    select.innerHTML = scenarios.map((sc) => `<option value="${sc.id}">${escapeHtml(scenarioShortName(sc))}</option>`).join("");
    select.value = String(s.id);
    wrap.title = `เลือกแบบคำนวณที่จะบันทึก/ส่งออก — ตอนนี้เลือก "${scenarioDisplayName(s)}" อยู่`;
    wrap.classList.remove("hidden");
    if (hint) hint.style.display = scenarios.length > 1 ? "block" : "none";
  }

  function syncActiveScenarioFromGlobals() {
    const s = getActiveScenario();
    if (s) { s.results = calcResults; s.summary = calcSummary; }
  }

  const METHOD_LABELS = {
    rank: "ไล่ตามอันดับ",
    proportional: "ตามสัดส่วนคะแนน", tier: "แบ่งตามช่วงคะแนน (% เท่ากัน)",
    balanced: "สมดุล (ช่องว่างคะแนนจริง + ขั้นต่ำ)",
    custom: "กำหนดเอง",
    // "gap" (ไล่ตามช่องว่างคะแนน) ถูกถอดออกจาก dropdown แล้ว (v1.37.6) เพราะคนคะแนนต่ำสุดในกลุ่มได้ 0%
    // เสมอโดยสูตร ทำให้เกิดคำถามซ้ำๆ ว่าทำไมได้ 0 — คงป้ายชื่อไว้แค่ให้ scenario เก่าที่เคยคำนวณด้วยวิธีนี้
    // (ก่อน v1.37.6) ยังโชว์ชื่อไทยได้ถูกต้องเวลาเปิดดู ไม่ใช่ตัวเลือกที่เลือกใหม่ได้อีกแล้ว
    gap: "ไล่ตามช่องว่างคะแนน",
  };

  function scenarioDisplayName(s) {
    // v1.37.99: คำนวณ "แบบที่ N" จากตำแหน่งปัจจุบันใน scenarios[] สด ๆ ทุกครั้งที่เรียก แทนที่จะฝัง
    // เลขไว้ตายตัวตอนสร้าง (s.name เดิม) — พอลบแบบใดแบบหนึ่งออก ตัวเลขของแบบที่เหลือจะเลื่อนขึ้นเองให้
    // อัตโนมัติ (เช่น ลบ "แบบที่ 2" ออก "แบบที่ 3" เดิมจะกลายเป็น "แบบที่ 2" ทันที) ไม่ต้องมี logic
    // renumber แยกตอน deleteScenario() เลย เพราะไม่มีอะไรถูก "จำ" เลขไว้ตั้งแต่แรก
    const idx = scenarios.findIndex((x) => x.id === s.id) + 1;
    return `แบบที่ ${idx || "?"}${s.suffix || ""}`;
  }

  function scenarioShortName(s) {
    // v1.38.12: ใช้กับ select "กำลังดู" ที่แถบบนสุดเท่านั้น (พื้นที่แคบ) — เอาแค่ "แบบที่ N" ไม่ต่อท้าย
    // ด้วยวิธี/Max/Min/Floor เหมือน scenarioDisplayName() เต็ม ๆ เพราะยาวเกินจนล้นกล่อง/ตัดไม่สวย ส่วน
    // จุดอื่นที่มีพื้นที่พอ (Matrix, ตารางเปรียบเทียบ, หัวหน้ารายละเอียด) ยังใช้ชื่อเต็มเหมือนเดิม
    const idx = scenarios.findIndex((x) => x.id === s.id) + 1;
    return `แบบที่ ${idx || "?"}`;
  }

  function buildScenarioSuffix(results, method, summary, customShape) {
    // v1.38.8: เดิมประกอบชื่อจากหลายชิ้นแยกกัน (label ใน "()" + badge ต่อท้ายเป็น string ดิบๆ) ทำให้
    // หน้าตาดูเหมือนแปะชิ้นส่วนต่อกันมากกว่าออกแบบมาด้วยกัน — เขียนใหม่เป็นฟังก์ชันเดียวที่ประกอบทุก
    // ส่วน (วิธี/รูปแบบ/Max-Min/Floor) เป็น "ชิ้นเดียวกัน" คั่นด้วย " · " สม่ำเสมอตลอดทั้งชื่อ อ่านเป็น
    // ชุดข้อมูลเดียวกัน ไม่ใช่ป้ายที่แปะทีหลัง
    const parts = [];
    if (method === "custom") {
      parts.push(customShape ? `กำหนดเอง (${METHOD_LABELS[customShape] || customShape})` : "กำหนดเอง");
    } else {
      parts.push(METHOD_LABELS[method] || method);
    }
    const eligible = results.filter((r) => r.eligible);
    const fmt = (v) => (Math.round(v * 100) / 100).toString();
    if (eligible.length) {
      const percents = eligible.map((r) => r.percent_final);
      const top = fmt(Math.max(...percents));
      const bottom = fmt(Math.min(...percents));
      parts.push(method === "custom" ? `Max ${top}% / Min ${bottom}%` : `Max ${top}%`);
    }
    if (summary && summary.floor_ratio_used != null) {
      parts.push(`Floor ${summary.floor_ratio_used}%`);
    }
    // ส่วนเกินเพดานกลุ่มงานเปลี่ยนเงินของทุกคน — ต้องเห็นในชื่อแบบ ไม่งั้นสองแบบที่ต่างกันแค่ตรงนี้ดูเหมือนกัน
    if (summary) {
      const mode = summary.overflow_carry ? "เก็บสะสม" : summary.capped_record ? "แบ่งให้คนอื่น + สถิติ" : "แบ่งให้คนอื่น";
      const nCapped = results.filter((r) => r.capped_by_job_group_ceiling).length;
      parts.push(`เกินเพดาน: ${mode}${nCapped ? "" : " (ไม่มีใครชน)"}`);
    }
    return ` · ${parts.join(" · ")}`;
  }

  function resetScenarios(results, summary, method, decimalPlaces = 2, customShape = null) {
    scenarioCounter = 1;
    const s = { id: scenarioCounter, suffix: buildScenarioSuffix(results, method, summary, customShape), results, summary, method, decimalPlaces };
    scenarios = [s];
    activeScenarioId = s.id;
    calcResults = s.results;
    calcSummary = s.summary;
    updateActiveScenarioBadge();
  }

  function addFreshScenario(results, summary, method, decimalPlaces = 2, customShape = null) {
    // ใช้ตอนกด "คำนวณ" ซ้ำด้วยวิธีอื่น ขณะมีแบบอยู่แล้ว -> เพิ่มเป็นแบบใหม่ให้เทียบ ไม่ทับของเดิม
    scenarioCounter += 1;
    const s = { id: scenarioCounter, suffix: buildScenarioSuffix(results, method, summary, customShape), results, summary, method, decimalPlaces };
    scenarios.push(s);
    switchScenario(s.id, false);
    showScenarioOverview();
  }

  function switchScenario(id, render = true) {
    syncActiveScenarioFromGlobals();
    activeScenarioId = id;
    const s = getActiveScenario();
    calcResults = s.results;
    calcSummary = s.summary;
    pendingImpactSnapshot = null;
    // สลับแบบคำนวณ = เปิดมุมมองใหม่ กลับไปเรียงตามตำแหน่งเลขที่เสมอ ไม่พกการเรียงจากแบบก่อนหน้ามาด้วย
    resetTableSort("calcDetailTable", "position_no");
    updateActiveScenarioBadge();
    updateCustomTopPctHint();
    updateTSweepTable();
    if (render) renderCalcTable();
  }

  function deleteScenario(id) {
    if (scenarios.length <= 1) {
      toast("เหลือแบบเดียว ลบไม่ได้", true);
      return;
    }
    if (!confirm("ลบแบบคำนวณนี้หรือไม่? (ลบแล้วกู้คืนไม่ได้ ถ้ายังไม่ได้บันทึกผลลัพธ์)")) return;
    scenarios = scenarios.filter((s) => s.id !== id);
    if (activeScenarioId === id) {
      switchScenario(scenarios[0].id);
    } else {
      renderCalcTable();
    }
    renderScenarioCompare();
    toast("ลบแบบคำนวณนี้แล้ว");
  }

  function scenarioPrincipleTag(results, method) {
    const methodLabel = METHOD_LABELS[method] || method || "-";
    const manualCount = results.filter((r) => r.manual).length;
    const manualTag = manualCount === 0 ? "อัตโนมัติทั้งหมด" : `ปรับมือ ${manualCount} คน`;
    return `${methodLabel} (${manualTag})`;
  }

  function showScenarioOverview() {
    syncMatrixExpandBtn();  // v1.37.69: กลับมาหน้าเปรียบเทียบ ให้สถานะเต็มจอ/ปุ่มตรงกับความจริง
    const overview=document.getElementById("calcScenarioOverview"), detail=document.getElementById("calcScenarioDetail"), table=document.getElementById("calcEmployeeDetailTable");
    if(overview) overview.classList.remove("hidden"); if(detail) detail.classList.add("hidden"); if(table) table.classList.add("hidden");
    // กลับมาที่หน้าเปรียบเทียบ (ไม่ว่าจะมาจากการคำนวณใหม่หรือกด "กลับ" จากรายละเอียด) = เปิดมุมมองใหม่
    // กันการเรียง Matrix จากรอบก่อนค้างอยู่โดยผู้ใช้ไม่รู้ตัว
    resetTableSort("scenarioMatrixTable");
    renderScenarioCompare();
    // [v1.43.1] กล่องสรุปแผงซ้ายเดิมอัปเดตเฉพาะตอนเข้าดูรายละเอียด จึงค้าง "ยังไม่ได้คำนวณ" ทั้งที่คำนวณแล้ว
    const box = document.getElementById("calcSummary");
    if (box && scenarios.length) {
      box.innerHTML = `<div class="summary-overview-note"><strong>คำนวณแล้ว ${scenarios.length} แบบ</strong><div class="hint">เทียบผลในตารางด้านขวา แล้วกด "ดูรายละเอียด" ของแบบที่จะใช้ เพื่อปรับรายคนหรือบันทึกผล</div></div>`;
    }
  }

  function showScenarioDetail(id) {
    if(id!=null) switchScenario(id,false);
    const s=getActiveScenario(); if(!s) return;
    document.getElementById("calcScenarioOverview")?.classList.add("hidden");
    document.getElementById("calcScenarioDetail")?.classList.remove("hidden");
    document.getElementById("calcEmployeeDetailTable")?.classList.remove("hidden");
    syncMatrixExpandBtn();  // v1.37.69: ติดปุ่มย่อกลับให้หัวหน้ารายละเอียดถ้ากำลังเต็มจออยู่
    const title=document.getElementById("scenarioDetailTitle"), hint=document.getElementById("scenarioDetailHint");
    if(title) title.textContent=`${scenarioDisplayName(s)} — ปรับเงินจริงรายบุคคล`;
    if(hint) hint.textContent=`${scenarioPrincipleTag(s.results,s.method)} · ตรวจผลกระทบก่อนยืนยัน`;
    renderCalcTable();
  }

  function scenarioStats(s) {
    const results=s.results||[];
    return {recipients:results.filter(r=>r.eligible&&Number(r.amount_increase||0)>0).length};
  }

  function positionNoSortKey(posNo) {
    // ให้ผลลัพธ์เรียงเหมือนกับที่ backend เรียง (db.py: ว่างไปท้ายสุด, ตัวเลขล้วนเทียบเป็นจำนวนเต็ม,
    // ที่เหลือเทียบเป็นข้อความ) — ใช้จุดเดียวกันนี้ทุกที่ที่ต้องเรียงตามตำแหน่งเลขที่ ไม่ต้องเขียนซ้ำ
    const trimmed = String(posNo ?? "").trim();
    if (!trimmed) return [1, Infinity, ""];
    if (/^\d+$/.test(trimmed)) return [0, Number(trimmed), trimmed];
    return [0, Infinity, trimmed];
  }
  function comparePositionNo(a, b) {
    const ka = positionNoSortKey(a), kb = positionNoSortKey(b);
    if (ka[0] !== kb[0]) return ka[0] - kb[0];
    if (ka[1] !== kb[1]) return ka[1] - kb[1];
    return ka[2].localeCompare(kb[2], "th");
  }

  // ---------- ตารางคลิกหัวคอลัมน์เพื่อเรียงเอง ----------
  // ใช้ร่วมกันทุกตารางที่อยากให้ผู้ใช้กดเรียง A-Z/มาก-น้อยเองได้ ไม่ต้องเขียนตรรกะ sort ซ้ำทุกที่
  const genericCollator = new Intl.Collator("th", { numeric: true, sensitivity: "base" });
  function genericCompare(a, b) {
    if (a == null || a === "") return b == null || b === "" ? 0 : 1;
    if (b == null || b === "") return -1;
    if (typeof a === "number" && typeof b === "number") return a - b;
    return genericCollator.compare(String(a), String(b));
  }

  const tableSortState = {}; // { [tableId]: { key, dir } } — จำไว้ต่อตาราง ไม่ปนกัน

  /** ผูก event คลิกหัวคอลัมน์ (th[data-sort-key]) ของตาราง ให้เรียกใช้ rerender(key, dir) เมื่อคลิก
   * เรียกซ้ำได้ทุกครั้งหลัง innerHTML ถูกสร้างใหม่ (เช่นตารางที่ render ด้วย innerHTML ทั้งก้อน) */
  function wireSortableHeaders(tableId, rerender) {
    const table = document.getElementById(tableId);
    if (!table) return;
    const theadRow = table.querySelector("thead tr");
    if (!theadRow) return;
    // ใช้ querySelectorAll ทั่วทั้งแถวหัวตาราง ไม่จำกัดแค่ th ตรงๆ เผื่อบางคอลัมน์รวมหลายค่าไว้ในช่อง
    // เดียว (เช่น "ชื่อ/คะแนน/เงินเดือนเดิม") แล้วอยากให้คลิกแยกได้ทีละค่าย่อยภายในหัวคอลัมน์เดียวกัน
    const allTh = theadRow.querySelectorAll("[data-sort-key]");
    const st = tableSortState[tableId];
    allTh.forEach((th) => {
      th.classList.add("sortable-th");
      if (st && st.key === th.dataset.sortKey) th.classList.add(st.dir === "asc" ? "sort-asc" : "sort-desc");
      th.addEventListener("click", () => {
        const key = th.dataset.sortKey;
        const prev = tableSortState[tableId];
        allTh.forEach((h) => h.classList.remove("sort-asc", "sort-desc"));
        if (!prev || prev.key !== key) {
          // คลิกครั้งแรกที่คอลัมน์นี้ (หรือย้ายมาจากคอลัมน์อื่น) -> เรียงน้อย->มาก
          tableSortState[tableId] = { key, dir: "asc" };
          th.classList.add("sort-asc");
          rerender(key, "asc");
        } else if (prev.dir === "asc") {
          // คลิกครั้งที่ 2 ที่คอลัมน์เดิม -> สลับมาก->น้อย
          tableSortState[tableId] = { key, dir: "desc" };
          th.classList.add("sort-desc");
          rerender(key, "desc");
        } else {
          // คลิกครั้งที่ 3 ที่คอลัมน์เดิม -> เลิกเรียง กลับไปลำดับเดิมของระบบ (ค่าเริ่มต้นตอนเปิดหน้า)
          // ไม่งั้นพอเรียงไปแล้วจะไม่มีทางกลับไปลำดับตั้งต้นได้เลย ต้องรีเฟรชหน้าใหม่เท่านั้น
          delete tableSortState[tableId];
          rerender(null, null);
        }
      });
    });
  }

  /** เรียง items (array ใดก็ได้) ตาม sort state ปัจจุบันของตาราง โดยใช้ comparators[key] เป็นตัวเทียบ
   * ไม่เรียงถ้ายังไม่เคยคลิก (คืน array เดิมตามลำดับที่ระบบคำนวณ/ backend ส่งมา) */
  function applyTableSort(tableId, items, comparators) {
    const st = tableSortState[tableId];
    if (!st || !comparators[st.key]) return items;
    const sorted = [...items].sort(comparators[st.key]);
    if (st.dir === "desc") sorted.reverse();
    return sorted;
  }

  /** เคลียร์การเรียงของตารางกลับไปที่ค่าเริ่มต้น (ไม่มี defaultKey = กลับไปลำดับธรรมชาติของระบบ,
   * มี defaultKey = ล็อกไว้ที่คอลัมน์นั้นเสมอ เช่น calcDetailTable ต้องเรียงตามตำแหน่งเลขที่ทุกครั้งที่
   * เปิดหน้าใหม่/คำนวณใหม่/สลับแบบคำนวณ) เรียกตอนเปลี่ยนหน้า/ปิดหน้าต่าง กัน "ค้าง" การเรียงจากรอบก่อน
   * ไว้โดยผู้ใช้ไม่รู้ตัว — เคลียร์ทั้ง state ใน memory และ class ▲/▼ บนหัวตารางที่ยังค้างอยู่ */
  function resetTableSort(tableId, defaultKey) {
    if (defaultKey) tableSortState[tableId] = { key: defaultKey, dir: "asc" };
    else delete tableSortState[tableId];
    const table = document.getElementById(tableId);
    if (!table) return;
    table.querySelectorAll("[data-sort-key]").forEach((el) => {
      el.classList.remove("sort-asc", "sort-desc");
      if (defaultKey && el.dataset.sortKey === defaultKey) el.classList.add("sort-asc");
    });
  }

  function renderScenarioCompare() {
    const budgetBox=document.getElementById("scenarioBudgetCompare"), matrixBox=document.getElementById("scenarioMatrix"), overview=document.getElementById("calcScenarioOverview");
    if(!budgetBox||!matrixBox) return;
    if(!scenarios.length){overview?.classList.add("hidden");budgetBox.innerHTML="";matrixBox.innerHTML="";return;}
    // v1.38.10: เดิมบรรทัดนี้ unhide #calcScenarioOverview ทุกครั้งที่ฟังก์ชันนี้ถูกเรียก โดยไม่สนว่า
    // ตอนนี้กำลังดูหน้า "รายละเอียดรายบุคคล" อยู่หรือเปล่า — ฟังก์ชันนี้ถูกเรียกจากหลายจุดที่ตั้งใจแค่
    // "รีเฟรชเนื้อหา Matrix ในเบื้องหลัง" เท่านั้น (เช่น หลังแก้เงินรายคนตอนอยู่โหมดเต็มจอ, ตอนสลับแบบ
    // จาก dropdown ขณะเปิดหน้ารายละเอียดค้างอยู่) ทำให้ Matrix โผล่มาซ้อนทับหน้ารายละเอียดที่กำลังดูอยู่
    // กลายเป็นทั้งสองหน้าโชว์พร้อมกันมั่วไปหมด — เอาการ "โชว์" ออกจากฟังก์ชันนี้ ให้เหลือแค่ผู้เรียกที่
    // ตั้งใจจะกลับไปหน้าเปรียบเทียบจริง ๆ (showScenarioOverview) เป็นคนสั่ง unhide เองแทน
    const valid=scenarios.filter(s=>!s.summary.over_budget);
    const bestId=valid.length?valid.reduce((a,b)=>Number(b.summary.total_used||0)>Number(a.summary.total_used||0)?b:a).id:null;
    const budgetRows=scenarios.map(s=>{
      const st=scenarioStats(s), rem=Number(s.summary.remaining||0), active=s.id===activeScenarioId;
      const status=s.summary.over_budget?`<span class="scenario-status danger">⚠ เกิน ${fmtMoney(Math.abs(rem))}</span>`:`<span class="scenario-status ok">✓ เหลือ ${fmtMoney(rem)}</span>`;
      return `<tr class="${active?"scenario-row-active":""}"><td class="left"><strong>${escapeHtml(scenarioDisplayName(s))}</strong><div class="hint">${escapeHtml(METHOD_LABELS[s.method]||s.method||"-")}</div></td>
        <td class="${s.id===bestId?"scenario-best-cell":""}">${fmtMoney(s.summary.total_used)}</td><td>${fmtMoney(Math.max(0,rem))}</td><td>${st.recipients} คน</td><td>${status}</td>
        <td class="scenario-row-actions"><button class="btn primary small" type="button" data-scenario-detail="${s.id}">ดูรายละเอียด</button>${scenarios.length>1?`<button class="btn danger small" type="button" data-scenario-delete="${s.id}" title="ลบแบบคำนวณนี้ออกจากการเปรียบเทียบ">ลบ</button>`:""}</td></tr>`;
    }).join("");
    const budget=Number(calcSummary.total_budget||scenarios[0].summary.total_budget||0);
    // v1.37.74: ตัดประโยค "เลือกแบบจากผลลัพธ์ด้านล่าง แล้วค่อยเข้าไปปรับเงินจริง" ออก — ซ้ำความหมายกับ
    // p.hint ใต้หัวข้อ "เปรียบเทียบผลลัพธ์ก่อนเลือกแบบ" ที่อยู่เหนือกล่องนี้อยู่แล้ว (ดู #calcScenarioOverview)
    budgetBox.innerHTML=`<div class="scenario-budget-head"><strong>งบประมาณที่มี: ${fmtMoney(budget)} บาท</strong></div>
      <div class="scenario-budget-table-wrap"><table class="data-table scenario-budget-table"><thead><tr><th class="left">วิธี</th><th>ใช้เงิน</th><th>เงินเหลือ</th><th>คนที่ได้รับ</th><th>สถานะ</th><th></th></tr></thead><tbody>${budgetRows}</tbody></table></div>`;
    const emap=new Map(); scenarios.forEach(s=>(s.results||[]).forEach(r=>{if(!emap.has(r.emp_id)) emap.set(r.emp_id,r);}));
    // เรียงตาม "ตำแหน่งเลขที่" ให้ตรงกับลำดับในไฟล์ที่นำเข้า/แท็บ "พนักงาน & คะแนนประเมิน" เสมอ
    // (เดิมเรียงตามคะแนนมาก->น้อย ทำให้ลำดับใน Matrix ไม่ตรงกับที่อื่นในแอป สับสนเวลาเทียบ)
    const matrixSortComparators = {
      position_no: (a,b)=>comparePositionNo(a.position_no,b.position_no),
      full_name: (a,b)=>genericCompare(a.full_name,b.full_name),
      final_score: (a,b)=>genericCompare(Number(a.final_score)||0,Number(b.final_score)||0),
      salary_before: (a,b)=>genericCompare(Number(a.salary_before)||0,Number(b.salary_before)||0),
    };
    const employeesDefaultOrder=Array.from(emap.values()).sort((a,b)=>comparePositionNo(a.position_no,b.position_no)||String(a.full_name||"").localeCompare(String(b.full_name||""),"th"));
    const employees=applyTableSort("scenarioMatrixTable",employeesDefaultOrder,matrixSortComparators);
    const headers=scenarios.map(s=>`<th class="scenario-matrix-scenario"><div>${escapeHtml(scenarioDisplayName(s))}</div><span>${escapeHtml(METHOD_LABELS[s.method]||s.method||"")}</span></th>`).join("");
    const rows=employees.map(emp=>{
      const cells=scenarios.map(s=>{
        const r=(s.results||[]).find(x=>x.emp_id===emp.emp_id); if(!r) return `<td class="scenario-matrix-cell muted">-</td>`;
        return `<td class="scenario-matrix-cell" data-scenario-detail="${s.id}" data-emp-id="${emp.emp_id}" title="กดเพื่อดูรายละเอียด ${escapeHtml(scenarioDisplayName(s))}${isMatrixFullscreen() ? " (ยังอยู่เต็มจอ)" : ""}">
          <div class="scenario-cell-pct">${fmtPct(r.percent_increase,Math.max(2,Number(s.decimalPlaces||2)))}</div>
          <div class="scenario-cell-amount">+${fmtMoney(r.amount_increase)} บาท</div><div class="scenario-cell-after">= ${fmtMoney(r.salary_after)} บาท</div></td>`;
      }).join("");
      return `<tr><td class="scenario-posno">${escapeHtml(emp.position_no||"—")}</td><td class="left scenario-employee"><strong>${escapeHtml(emp.full_name||"")}</strong><div class="hint">คะแนน ${Number(emp.final_score||0).toFixed(2)} · เดิม ${fmtMoney(emp.salary_before)}</div></td>${cells}</tr>`;
    }).join("");
    matrixBox.innerHTML=`<div class="scenario-matrix-head"><strong>Matrix เปรียบเทียบผลลัพธ์รายคน</strong><span class="hint">แต่ละช่อง = % + เงินเพิ่ม + เงินเดือนใหม่ · กดช่องใดก็ได้เพื่อเข้าไปปรับแบบนั้น${isMatrixFullscreen() ? " (ยังอยู่เต็มจอ ไม่ต้องขยายซ้ำ)" : ""} · กดตำแหน่งเลขที่/ชื่อ-สกุล/คะแนน/เงินเดือนเดิม (แยกกดได้ทีละอัน) เพื่อเรียงเอง คลิกคอลัมน์เดิมครบ 3 ครั้งเพื่อกลับไปลำดับเริ่มต้น — ค่าเริ่มต้น: ตำแหน่งเลขที่</span><button type="button" class="btn small matrix-expand-btn" id="matrixExpandBtn"></button></div>
      <div class="scenario-matrix-wrap"><table class="data-table scenario-matrix-table" id="scenarioMatrixTable"><thead><tr><th class="scenario-posno-head" data-sort-key="position_no">ตำแหน่งเลขที่</th><th class="scenario-employee-head"><span data-sort-key="full_name">ชื่อ-สกุล</span> / <span data-sort-key="final_score">คะแนน</span> / <span data-sort-key="salary_before">เงินเดือนเดิม</span></th>${headers}</tr></thead><tbody>${rows}</tbody></table></div>`;
    wireSortableHeaders("scenarioMatrixTable", () => renderScenarioCompare());
    syncMatrixExpandBtn();
    document.querySelectorAll("[data-scenario-detail]").forEach(el=>el.addEventListener("click",()=>{
      // v1.37.69: กดช่องแล้วเข้าหน้ารายละเอียดตัวเต็มเสมอ (รายละเอียดครบกว่ากล่องแก้ไขเดี่ยว ๆ มาก
      // และเหมาะกับพื้นที่เต็มจอ) — ถ้ากำลังเต็มจออยู่ หน้ารายละเอียดจะเป็นเต็มจอต่อให้เอง ไม่หลุดออก
      showScenarioDetail(Number(el.dataset.scenarioDetail));
    }));
    document.querySelectorAll("[data-scenario-delete]").forEach(el=>el.addEventListener("click",(ev)=>{ev.stopPropagation();deleteScenario(Number(el.dataset.scenarioDelete));}));
  }

  function getActiveCalcDecimalPlaces() {
    const s = getActiveScenario();
    const raw = s && Number.isInteger(Number(s.decimalPlaces)) ? Number(s.decimalPlaces) : 2;
    return Math.max(0, Math.min(6, raw));
  }

  /** ปัด "ลง" (ไม่ปัดขึ้น) ที่ตำแหน่งทศนิยมที่กำหนด — คู่กับ _floor_round ใน calc.py ใช้เฉพาะกับ
   * percent_final กันไม่ให้ % ที่โชว์คูณกลับ (salary*pct/100) ได้เงินเกินยอดที่จ่ายจริง เช่น pct จริง
   * 3.9783% ปัดปกติจะได้ 3.98% ซึ่งคูณกลับเกินยอดจริง — ปัดลงเป็น 3.97% แทน ไม่มีทางเกินยอดจริงแน่นอน */
  function floorRoundPct(value, decimalPlaces) {
    const factor = Math.pow(10, decimalPlaces);
    return Math.floor((value + 1e-9) * factor) / factor;
  }

  function fmtPct(v, decimals = getActiveCalcDecimalPlaces()) {
    return (Number(v) || 0).toFixed(decimals) + "%";
  }

  function getAmountImpactDelta(r) {
    // v1.38.13: เดิมเทียบกับ pendingImpactSnapshot ซึ่งเป็นภาพก่อน "การแก้ครั้งล่าสุดครั้งเดียว" เท่านั้น
    // (ตั้งใหม่ทุกครั้งที่เปิดแก้คนถัดไป แล้วเคลียร์เป็น null หลังคำนวณใหม่) ทำให้ตัวเลขเขียว/แดงไม่ต่อเนื่อง:
    // แก้คนที่ 1 แล้วไปแก้คนที่ 2 ต่อ — ตัวเลขของคนที่ 1 จะหายไปทันที (เทียบกับ snapshot ใหม่ที่ถ่ายตอน
    // จะแก้คนที่ 2 ซึ่งค่าของคนที่ 1 ที่แก้ไปแล้วกลายเป็น "ค่าก่อนหน้า" ไปเรียบร้อย) ทั้งที่ยังไม่ได้กลับ
    // เป็นค่าเดิมจริงๆ เลย และกดกลับเป็นค่าเดิมก่อนแก้ก็ยังโชว์ตัวเลขค้างอยู่ถ้าไม่ตรงกับ snapshot รอบล่าสุด
    // — เปลี่ยนมาเทียบกับ r.origAmountIncrease โดยตรงแทน (ค่าตอนคำนวณเสร็จครั้งล่าสุด แช่แข็งไว้ไม่เปลี่ยน
    // จนกว่าจะคำนวณใหม่ทั้งชุด — ดู runCalculate) ทุกแถวจะโชว์ส่วนต่างจาก "ค่าตอนคำนวณเสร็จ" เสมอไม่ว่า
    // จะเพิ่งแก้คนไหนไปก่อนหน้า และกดกลับเป็นค่าเดิมเป๊ะแล้วตัวเลขจะหายไปเองเพราะส่วนต่างเป็น 0 จริง ๆ
    if (r.origAmountIncrease == null) return 0;
    return Math.round((Number(r.amount_increase || 0) - Number(r.origAmountIncrease || 0)) * 100) / 100;
  }

  const calcDetailSortComparators = {
    position_no: (x, y) => comparePositionNo(x.r.position_no, y.r.position_no),
    full_name: (x, y) => genericCompare(x.r.full_name, y.r.full_name),
    dept_name: (x, y) => genericCompare(x.r.dept_name, y.r.dept_name),
    final_score: (x, y) => genericCompare(Number(x.r.final_score) || 0, Number(y.r.final_score) || 0),
    months_worked: (x, y) => genericCompare(x.r.months_worked, y.r.months_worked),
    salary_before: (x, y) => genericCompare(Number(x.r.salary_before) || 0, Number(y.r.salary_before) || 0),
    percent_base: (x, y) => genericCompare(Number(x.r.percent_base) || 0, Number(y.r.percent_base) || 0),
    percent_increase: (x, y) => genericCompare(Number(x.r.percent_increase) || 0, Number(y.r.percent_increase) || 0),
    amount_increase_raw: (x, y) => genericCompare(Number(x.r.amount_increase_raw) || 0, Number(y.r.amount_increase_raw) || 0),
    amount_increase: (x, y) => genericCompare(Number(x.r.amount_increase) || 0, Number(y.r.amount_increase) || 0),
    percent_final: (x, y) => genericCompare(Number(x.r.percent_final) || 0, Number(y.r.percent_final) || 0),
    salary_after: (x, y) => genericCompare(Number(x.r.salary_after) || 0, Number(y.r.salary_after) || 0),
  };

  function renderCalcTable() {
    const tbody = document.getElementById("calcTableBody");
    tbody.innerHTML = "";
    // วิธี "กำหนดเอง" ที่ยังไม่ได้พิมพ์ T เอง ทุกคนเป็น 0% ล้วนๆ คอลัมน์ "% ที่ระบบเสนอ" เลยว่างเปล่า
    // ไม่มีประโยชน์ — ใช้ช่องเดียวกันนี้โชว์ percent_reference (ที่วิธี "สมดุล" จะแนะนำ) เป็นแนวทางแทน
    // เช็คจาก percent_reference ตรงๆ (ไม่ใช้ scenario.method) เพราะพอพิมพ์ T แล้วคำนวณจริง percent_base
    // จะกลับมามีความหมายตามปกติ ส่วน percent_reference จะถูกตั้งเป็น 0 (ดู calc.py: build_calculation)
    // — เช็คแบบนี้ถูกต้องอัตโนมัติทั้ง 2 สถานะโดยไม่ต้องเก็บ flag เพิ่ม
    const isReferenceMode = calcResults.some((row) => row.eligible && row.percent_reference > 0);
    const pctBaseHeader = document.getElementById("pctBaseHeader");
    if (pctBaseHeader) {
      pctBaseHeader.textContent = isReferenceMode ? "% อ้างอิง (สมดุล)" : "% ที่ระบบเสนอ";
      pctBaseHeader.title = isReferenceMode
        ? "วิธี \"กำหนดเอง\" ไม่มีคำแนะนำอัตโนมัติ — นี่คือ % ที่วิธี \"สมดุล\" จะเสนอถ้าเลือกวิธีนั้นแทน ใช้ดูเป็นแนวทางได้"
        : "% ที่ระบบเสนอจากวิธีที่เลือก ก่อนการแก้ด้วยมือ";
    }
    // เรียงแค่ "มุมมองที่แสดง" เท่านั้น — idx ที่ฝังไว้ในปุ่ม/checkbox/cell ที่แก้ไขได้ยังชี้ไปที่ตำแหน่ง
    // จริงใน calcResults เสมอ (originalIndex) ไม่ใช่ลำดับที่เห็นบนจอ ไม่งั้นคลิกแก้ไขจะไปโดนคนละคน
    const view = calcResults.map((r, originalIndex) => ({ r, originalIndex }));
    const sortedView = applyTableSort("calcDetailTable", view, calcDetailSortComparators);
    sortedView.forEach(({ r, originalIndex: idx }, displayPos) => {
      const tr = document.createElement("tr");
      const impactDelta = getAmountImpactDelta(r);
      if (r.manual) tr.classList.add("row-manual");
      if (Math.abs(impactDelta) > 0.005) tr.classList.add(impactDelta > 0 ? "row-impact-up" : "row-impact-down");
      const pctCellClass = r.eligible ? "editable" : "editable disabled-cell";
      const lockTag = r.manual
        ? ` <span class="manual-tag" title="ปรับด้วยมือ - ระบบจะไม่แตะแถวนี้เวลาคำนวณคนที่เหลือใหม่"><svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><rect x='3' y='11' width='18' height='11' rx='2'/><path d='M7 11V7a5 5 0 0 1 10 0v4'/></svg> ปรับมือ</span>
           <button type="button" class="revert-btn" data-idx="${idx}" title="เลิกล็อก ให้ระบบคำนวณแถวนี้อัตโนมัติอีกครั้ง">↺ กลับอัตโนมัติ</button>`
        : "";
      const tenureDisplay = r.months_worked === null || r.months_worked === undefined
        ? "-" : `${Number(r.months_worked).toFixed(1)}`;
      const per10BahtHint = r.pct_per_10_baht
        ? `<div class="pct-hint" title="ทุกๆ ${r.pct_per_10_baht}% ที่ขยับ = เงินเพิ่ม/ลดประมาณ 10 บาท ที่ฐานเงินเดือนนี้">±${r.pct_per_10_baht}%/10฿</div>`
        : "";
      tr.innerHTML = `
        <td class="row-seq" title="ลำดับที่แสดงตอนนี้ (เปลี่ยนตามที่เรียงไว้ ไม่ใช่ตำแหน่งเลขที่)">${displayPos + 1}</td>
        <td><input type="checkbox" class="eligible-checkbox" data-idx="${idx}" ${r.eligible ? "checked" : ""} title="ติ๊ก = ให้สิทธิ์เลื่อนค่าตอบแทน (ปรับกลับจากที่ระบบตัดสินอัตโนมัติได้)"></td>
        <td class="left">${escapeHtml(r.full_name)}</td>
        <td class="left">${escapeHtml(r.dept_name || "")}</td>
        <td>${Number(r.final_score).toFixed(2)}</td>
        <td title="จำนวนเดือนที่ปฏิบัติงานจริงในปีงบประมาณนี้ (เกณฑ์ขั้นต่ำมักอยู่ที่ 8 เดือน)">${tenureDisplay}</td>
        <td>${fmtMoney(r.salary_before)}</td>
        <td class="pct-base" title="${isReferenceMode ? "วิธี \"กำหนดเอง\" ไม่มีคำแนะนำอัตโนมัติ — นี่คือ % ที่วิธี \"สมดุล\" (แนะนำ) จะเสนอ ถ้าเลือกวิธีนั้นแทน ใช้เป็นแนวทางได้ ไม่ได้บังคับต้องใช้ตามนี้" : (r.percent_topup ? `% ตามสูตรก่อนแบ่งเศษที่เหลือ (${fmtPct(r.percent_base)}) + % ที่แบ่งเพิ่มจากวงเงินคงเหลือ (${fmtPct(r.percent_topup)}) = ${fmtPct(r.percent_increase)}` : "% ที่ระบบเสนอจากวิธีที่เลือก ก่อนการแก้ด้วยมือ")}">${isReferenceMode ? `<span class="pct-reference">${fmtPct(r.percent_reference)} <span class="hint">(อ้างอิง)</span></span>` : (r.percent_topup ? `${fmtPct(r.percent_base)} <span class="hint">+${fmtPct(r.percent_topup)}</span>` : fmtPct(r.percent_base))}</td>
        <td class="${pctCellClass}" data-idx="${idx}" data-edit-mode="pct" title="${r.eligible ? "คลิกเพื่อแก้ไขเป็น % (สลับเป็น ฿ ได้ในหน้าต่างที่เปิด — หรือคลิกช่อง 'เงินเพิ่มจริง' เพื่อเปิดตรงเป็น ฿ เลย)" : "ติ๊กช่อง 'เข้าเกณฑ์' ก่อนจึงจะแก้ไขได้"}">
          <span class="pct-value">${fmtPct(r.percent_increase, r.manual ? Math.max(3, getActiveCalcDecimalPlaces()) : getActiveCalcDecimalPlaces())}</span>
          <span class="pct-edit-icon">${r.eligible ? ICON_PENCIL : ICON_LOCK}</span>
          ${per10BahtHint}
        </td>
        <td class="amt-raw" title="จำนวนเงินที่คำนวณตรงจาก % × เงินเดือน ก่อนปัดขึ้นหลักสิบ">${fmtMoneyDecimal(r.amount_increase_raw)}</td>
        <td class="amt-final ${pctCellClass}" data-idx="${idx}" data-edit-mode="amt" title="${r.eligible ? "คลิกเพื่อแก้ไขเป็นจำนวนเงินบาทตรงๆ" : "ติ๊กช่อง 'เข้าเกณฑ์' ก่อนจึงจะแก้ไขได้"}">
          <span class="amt-value">${fmtMoney(r.amount_increase)}</span>
          <span class="pct-edit-icon">${r.eligible ? ICON_PENCIL : ICON_LOCK}</span>
          ${Math.abs(impactDelta) > 0.005 ? `<div class="amount-impact ${impactDelta > 0 ? "up" : "down"}">${impactDelta > 0 ? "▲ +" : "▼ "}${fmtMoney(Math.abs(impactDelta))} บาท</div>` : ""}
        </td>
        <td class="pct-final" title="% ที่คำนวณย้อนกลับจาก &quot;เงินเพิ่มจริง&quot; หลังปัดขึ้นหลักสิบแล้ว — ตรงกับเงินที่จ่ายจริงเป๊ะ เอาไปกรอกเอกสารได้เลย">${pctFinalCellHtml(r)}</td>
        <td class="salary-after">${fmtMoney(r.salary_after)}${carryBadgeHtml(r)}</td>
        <td class="left">${escapeHtml(r.remark || "")}${lockTag}</td>`;
      tbody.appendChild(tr);
    });
    tbody.querySelectorAll("td.editable").forEach((td) => {
      td.addEventListener("click", () => {
        if (td.dataset.editMode === "amt") editAmountCell(td);
        else editPercentCell(td);
      });
    });
    tbody.querySelectorAll(".eligible-checkbox").forEach((cb) => {
      cb.addEventListener("change", () => toggleEligible(Number(cb.dataset.idx), cb.checked));
    });
    tbody.querySelectorAll(".revert-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        revertToAuto(Number(btn.dataset.idx));
      });
    });
    renderCalcSummary();
  }

  function revertToAuto(idx) {
    // ไม่ตั้ง pendingImpactSnapshot เป็นค่าก่อนกลับอัตโนมัติ — ถ้าตั้ง จะเอาค่าที่เพิ่งปรับมือ (เช่น 940)
    // มาเทียบกับค่าที่กลับไปเป็นอัตโนมัติแล้ว (เช่น 910) ทำให้ขึ้นป้าย "▲/▼ ต่างกี่บาท" บนแถวที่เพิ่ง
    // กลับเป็นค่าระบบคิดเองแท้ๆ ทั้งที่ไม่ควรมีส่วนต่างให้โชว์แล้ว (ค่านี้คือค่าที่ระบบคิด ไม่ใช่ค่าที่
    // ผู้ใช้เพิ่งพิมพ์) เคลียร์ snapshot ทิ้งเลยแทน กันป้ายค้างทั้งแถวนี้และแถวอื่นที่เคยมีป้ายค้างอยู่
    pendingImpactSnapshot = null;
    const r = calcResults[idx];
    if (r.origEligible !== undefined) {
      r.eligible = r.origEligible;
      r.remark = r.origRemark || "";
    }
    r.manual = false;
    // คืนค่า baseline เดิมของแถวนี้เท่านั้น — ห้ามคำนวณคนอื่นใหม่โดยอัตโนมัติ
    // เพื่อให้ผลลัพธ์ deterministic และการกดซ้ำไม่ทำให้เงินย้ายไปคนอื่น
    r.percent_base = r.origPercentBase ?? r.percent_base;
    r.percent_topup = r.origPercentTopup ?? r.percent_topup;
    r.percent_increase = r.origPercentIncrease ?? r.percent_increase;
    r.percent_final = r.origPercentFinal ?? r.percent_final;
    r.percent_display = r.origPercentDisplay ?? r.percent_display ?? null;
    r.amount_increase_raw = r.origAmountIncreaseRaw ?? r.amount_increase_raw;
    r.amount_increase = r.origAmountIncrease ?? r.amount_increase;
    r.salary_after = r.origSalaryAfter ?? (r.salary_before + r.amount_increase);
    recomputeSummaryTotals();
    syncActiveScenarioFromGlobals();
    renderCalcImpact(); // ซ่อนแถบ "ผลกระทบจากการปรับล่าสุด" ถ้าเคยค้างโชว์จากการแก้ก่อนหน้า (snapshot เพิ่ง null)
    renderCalcTable();
    toast(`คืนค่า "${r.full_name}" เป็นค่าคำนวณเดิมแล้ว — ไม่มีคนอื่นถูกปรับ`);
  }

  function toggleEligible(idx, checked) {
    pendingImpactSnapshot = { results: JSON.parse(JSON.stringify(calcResults)), summary: JSON.parse(JSON.stringify(calcSummary)) };
    const r = calcResults[idx];
    r.eligible = checked;
    r.manual = true;
    if (!checked) {
      r.percent_increase = 0;
      r.percent_final = 0;
      r.percent_display = null;
      r.percent_base = 0;
      r.percent_topup = 0;
      r.amount_increase_raw = 0;
      r.amount_increase = 0;
      r.salary_after = r.salary_before;
      r.remark = "ปรับด้วยมือ: ไม่ให้เลื่อนค่าตอบแทน";
    } else {
      // คง % ที่ระบบเสนอเดิมไว้เพื่อให้ผู้ใช้เทียบ "ระบบเสนอ" กับ "ค่าที่เลือก" ได้
      r.percent_base = r.origPercentBase ?? r.percent_base ?? 0;
      r.percent_topup = 0;
      r.remark = "ปรับด้วยมือ: ให้เลื่อนค่าตอบแทน (ระบบตรวจอัตโนมัติว่าไม่เข้าเกณฑ์) — กรอก % หรือ ฿ เอง";
    }
    recomputeSummaryTotals();
    syncActiveScenarioFromGlobals();
    renderCalcTable();
  }

  function renderCalcImpact() {
    const old = pendingImpactSnapshot;
    const box = document.getElementById("calcImpact");
    if (!box) return;
    if (!old) { box.classList.add("hidden"); box.innerHTML = ""; return; }
    const before = new Map((old.results || []).map(r => [r.emp_id, r]));
    const changed = calcResults.map(r => {
      const b = before.get(r.emp_id);
      if (!b) return null;
      const amountDelta = Number(r.amount_increase || 0) - Number(b.amount_increase || 0);
      const pctDelta = Number(r.percent_increase || 0) - Number(b.percent_increase || 0);
      if (Math.abs(amountDelta) < 0.005 && Math.abs(pctDelta) < 0.0005) return null;
      return { r, b, amountDelta, pctDelta };
    }).filter(Boolean);
    const totalBefore = Number(old.summary?.total_used || 0);
    const totalAfter = Number(calcSummary.total_used || 0);
    const totalDelta = totalAfter - totalBefore;
    const manual = changed.find(x => x.r.manual && Math.abs(x.amountDelta) > 0.005) || changed[0];
    const manualHtml = manual
      ? `<strong>${escapeHtml(manual.r.full_name)}</strong> เปลี่ยนเงินเพิ่มจาก ${fmtMoney(manual.b.amount_increase)} → <strong>${fmtMoney(manual.r.amount_increase)} บาท</strong> (${manual.amountDelta >= 0 ? "+" : ""}${fmtMoney(manual.amountDelta)} บาท)`
      : `มีการปรับผลการจัดสรร`;
    box.classList.remove("hidden");
    // บีบให้เหลือบรรทัดเดียว (เดิมเป็นการ์ดแยกมีหัวข้อ+กริด 3 ช่อง+บรรทัดท้ายกินที่แนวตั้งเยอะ ดันตาราง
    // ผลลัพธ์ซึ่งสำคัญกว่าลงไปข้างล่าง) เก็บไว้แค่สิ่งที่แถบสรุปด้านบนไม่มี: ใครถูกปรับ+ส่วนต่างจากเดิม,
    // งบก่อนปรับครั้งนี้ (ไว้เทียบ), และย้ำว่าไม่กระทบคนอื่น — ตัวเลขใช้ไป/คงเหลือ/เกินวงเงินดูที่แถบบนสุด
    box.innerHTML = `<svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><circle cx='11' cy='11' r='8'/><path d='m21 21-4.3-4.3'/></svg> ${manualHtml} · ก่อนปรับครั้งนี้ใช้ไป ${fmtMoney(totalBefore)} บาท (${totalDelta >= 0 ? "+" : ""}${fmtMoney(totalDelta)}) · ไม่กระทบคนอื่น`;
  }

  /** v1.39.0: สรุปผลตรวจเกณฑ์เป็นประโยคเดียว ให้คนที่ไม่รู้กฎเห็นทันทีว่า "ใช้ได้" หรือ "ต้องแก้" */
  function buildCalcVerdictHtml(s) {
    if (!calcResults.length) return "";
    const settings = s.settings_used || {};
    const maxPct = Number(settings.max_percent_per_person ?? 6);
    const overPerson = calcResults.filter((r) => r.salary_before &&
      r.amount_increase > Math.ceil((r.salary_before * maxPct / 100) / 10) * 10 + 0.001);
    const problems = [];
    if (s.over_budget) problems.push(`ใช้เงินเกินวงเงิน ${fmtMoney(Math.abs(Number(s.remaining || 0)))} ฿`);
    if (overPerson.length) problems.push(`${overPerson.length} คนได้เกินเพดาน ${maxPct}%: ${overPerson.slice(0, 3).map((r) => escapeHtml(r.full_name)).join(", ")}`);
    if (problems.length) {
      return `<div class="calc-verdict is-bad"><strong>⚠ ยังใช้ไม่ได้ — ต้องแก้ก่อน</strong><span>${problems.join(" · ")}</span></div>`;
    }
    const n = calcResults.filter((r) => r.eligible && r.amount_increase > 0).length;
    return `<div class="calc-verdict"><strong>✓ ผ่านเกณฑ์ทุกข้อ</strong><span>ได้เลื่อน ${n} จาก ${calcResults.length} คน · ไม่เกินวงเงิน ${s.budget_percent ?? ""}% · ไม่มีใครเกิน ${maxPct}%</span></div>`;
  }

  async function fillRemainingBudget() {
    const fy = getActiveFiscalYear();
    if (!fy || !calcResults.length) return;
    const decimalPlaces = getActiveCalcDecimalPlaces();
    const data = await api("/api/calculate/fill-remaining", "POST", {
      fiscal_year: fy, rows: calcResults, decimal_places: decimalPlaces,
      method: document.getElementById("calcMethod").value,
    });
    pendingImpactSnapshot = { results: JSON.parse(JSON.stringify(calcResults)), summary: JSON.parse(JSON.stringify(calcSummary)) };
    const byId = new Map(data.results.map((r) => [r.emp_id, r]));
    let changed = 0;
    calcResults.forEach((r) => {
      const n = byId.get(r.emp_id);
      if (!n || n.amount_increase === r.amount_increase) return;
      changed += 1;
      ["amount_increase", "amount_increase_raw", "salary_after", "percent_topup", "percent_increase",
        "percent_final", "remark"].forEach((k) => { if (k in n) r[k] = n[k]; });
    });
    recomputeSummaryTotals();
    syncActiveScenarioFromGlobals();
    renderCalcTable();
    renderCalcSummary();
    toast(changed ? `แจกวงเงินที่เหลือให้ ${changed} คนแล้ว (กดคำนวณใหม่ถ้าอยากเริ่มต้นใหม่)` : "ไม่มีใครรับเพิ่มได้อีกแล้ว (ทุกคนถึงเพดาน)");
  }

  function renderCalcSummary() {
    const box = document.getElementById("calcSummary");
    const s = calcSummary;
    box.classList.toggle("over-budget", !!s.over_budget);
    const refNote = s.settings_used && s.settings_used.reference_note;
    const refHtml = refNote
      ? `<div class="reference-note-display"><svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z'/><path d='M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z'/></svg> เกณฑ์ปีนี้อ้างอิงจาก: ${escapeHtml(refNote)}</div>`
      : "";
    // v1.37.60: บอกให้เห็นชัดว่ารอบนี้ใช้ "ส่วนต่าง" เท่าไร และมาจากไหน — เดิม auto เลือกให้เงียบ ๆ
    // ทั้งที่เป็นตัวแปรที่กระทบผลลัพธ์มากที่สุด ทำให้ตอบไม่ได้ว่าทำไมส่วนต่างถึงเป็นเท่านั้น
    let floorHtml = "";
    if (s.floor_ratio_used != null) {
      const tie = s.floor_ratio_tie_range;
      const tieNote = (s.floor_ratio_is_auto && tie)
        ? ` — ยังเลือกได้ตั้งแต่ ${tie[0]}% ถึง ${tie[1]}% โดยใช้วงเงินเท่ากันทุกค่า`
        : "";
      floorHtml = `<div class="floor-ratio-note${s.floor_ratio_is_auto ? " is-auto" : ""}">
        ${s.floor_ratio_is_auto ? "<svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><circle cx='12' cy='12' r='3'/><path d='M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z'/></svg> ระบบเลือกส่วนต่างให้อัตโนมัติ" : "<svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z'/></svg> ส่วนต่างที่กำหนดเอง"}:
        <strong>คนต่ำสุดได้ ${s.floor_ratio_used}% ของคนสูงสุด</strong>${escapeHtml(tieNote)}
      </div>`;
    }
    const remaining = Number(s.remaining || 0);
    let remainingHtml;
    if (s.over_budget) {
      // ตอนเกินวงเงิน "ต้องลดอย่างน้อยเท่าไร" คือ abs(remaining) ตรงๆ ไม่ปัดเป็นก้อนสิบ — เพราะการ "ลด"
      // เงินคนที่ปรับไปแล้วทำได้อิสระทีละบาท ไม่ได้ถูกบังคับให้ขยับเป็นก้อนสิบเหมือนตอน "เพิ่ม" ใหม่
      // (roundUp10 บังคับแค่ตอนปัดเงินเพิ่มขึ้น ไม่ได้บังคับตอนลด) ถ้าปัดเป็นก้อนสิบจะบอกเกินจริง เช่น
      // เกินอยู่ 6 บาท จะบอกผิดว่า "ต้องลด 10" ทั้งที่ลดแค่ 6 ก็พอแล้ว
      // v1.37.74: เดิมโชว์ 2 การ์ดแยกที่มีตัวเลขเดียวกัน (แค่กลับเครื่องหมาย) รวมเป็นการ์ดเดียวแทน —
      // ตัวเลขค่าลบ "คงเหลือรวม" กับ "ต้องลดอย่างน้อย" คือค่า abs ของกันและกันเป๊ะ ไม่ต้องโชว์ 2 ที่
      remainingHtml = `
        <div class="summary-item over-budget-item">
          <span class="summary-label">คงเหลือรวม — ⚠ เกินวงเงิน! ต้องลดรายการอื่นลงอย่างน้อย ${fmtMoney(Math.abs(remaining))} ฿</span>
          <span class="summary-value">${fmtMoney(remaining)} ฿</span>
        </div>`;
    } else {
      // เงินเพิ่มทุกคนต้องปัดขึ้นเป็นหลักสิบเสมอ (roundUp10) — แยกให้เห็นว่าคงเหลือเท่าไรที่ยังปันเพิ่ม
      // ให้ใครได้จริงเป็นก้อนสิบเต็มๆ (ให้เกินก้อนสิบที่มีจะเกินวงเงินทันที) กับเท่าไรเป็นแค่เศษ 0-9 บาท
      // ที่ปันแยกให้ใครไม่ได้เลย — ใช้ Math.floor ปัดลงหาก้อนสิบที่ปลอดภัยเสมอ (ไม่ปัดขึ้นจนเกินวงเงิน)
      const usable = Math.floor(remaining / 10) * 10;
      const scrap = Math.round((remaining - usable) * 100) / 100;
      remainingHtml = `
        <div class="summary-item">
          <span class="summary-label">คงเหลือรวม</span>
          <span class="summary-value">${fmtMoney(remaining)} ฿</span>
        </div>
        <div class="summary-item">
          <span class="summary-label">ใช้ได้จริง (เต็ม 10 บาท)</span>
          <span class="summary-value">${fmtMoney(usable)} ฿</span>
        </div>
        <div class="summary-item">
          <span class="summary-label" title="เงินเพิ่มทุกคนต้องปัดขึ้นเป็นหลักสิบเสมอ ส่วนที่ไม่ถึง 10 บาทนี้จึงปันเพิ่มให้ใครไม่ได้จริง (ให้แค่นี้ก็จะถูกปัดขึ้นจนเกินยอดที่มี)">เศษ (ไม่ครบ 10 บาท)</span>
          <span class="summary-value">${fmtMoney(scrap)} ฿</span>
        </div>`;
    }
    const verdictHtml = buildCalcVerdictHtml(s);
    const usableNow = Math.floor(remaining / 10) * 10;
    const fillHtml = (!s.over_budget && usableNow >= 10 && calcResults.length)
      ? `<button type="button" class="btn calc-fill-btn" id="fillRemainingBtn" title="แบ่งวงเงินที่เหลือเป็น % เท่ากันให้คนที่ยังไม่ถึงเพดาน (ไม่แตะคนที่ปรับเอง)">แจกส่วนที่เหลือ ${fmtMoney(usableNow)} ฿ ให้อัตโนมัติ</button>`
      : "";
    box.innerHTML = `
      ${verdictHtml}
      <div class="summary-item">
        <span class="summary-label">ฐานเงินเดือนทั้งหมด</span>
        <span class="summary-value">${fmtMoney(s.total_salary_all)} ฿</span>
      </div>
      <div class="summary-item">
        <span class="summary-label">วงเงินที่เลื่อนได้ (${s.budget_percent ?? "—"}%)</span>
        <span class="summary-value">${fmtMoney(s.total_budget)} ฿</span>
      </div>
      <div class="summary-item">
        <span class="summary-label">ใช้ไปแล้ว</span>
        <span class="summary-value">${fmtMoney(s.total_used)} ฿</span>
      </div>
      ${remainingHtml}
      ${cappedSummaryHtml(s)}
      ${carrySummaryHtml(s)}
      ${fillHtml}
      ${floorHtml}
      ${refHtml}`;
    renderCalcImpact();
  }

  let manualEditState = null;

  function closeManualEditModal() {
    const modal = document.getElementById("manualAmountEditModal");
    if (!modal) return;
    modal.classList.add("hidden");
    document.body.classList.remove("modal-open");
    manualEditState = null;
  }

  function renderManualEditPreview() {
    if (!manualEditState) return;
    const { r, mode } = manualEditState;
    const input = document.getElementById("manualEditInput");
    const preview = document.getElementById("manualEditPreview");
    const warning = document.getElementById("manualEditWarning");
    if (!input || !preview || !warning) return;

    const val = Number(input.value);
    if (!Number.isFinite(val) || val < 0) {
      preview.innerHTML = '<div class="manual-preview-invalid">กรุณากรอกตัวเลขตั้งแต่ 0 ขึ้นไป</div>';
      warning.innerHTML = "";
      return;
    }

    let raw, amount, pct;
    if (mode === "amt") {
      raw = val;
    } else {
      raw = (r.salary_before * val) / 100;
    }
    amount = roundUp10(raw);
    // % ที่แสดง/บันทึกจริง คำนวณย้อนกลับจากจำนวนเงิน "หลังปัดขึ้นหลักสิบ" เสมอ ไม่ว่าจะพิมพ์มาโหมดไหน
    // (เดิมโหมด % เก็บค่าที่พิมพ์ตรงๆ ไม่คำนวณย้อนกลับ ทำให้ % ที่โชว์ไม่ตรงกับเงินจริงที่ปัดขึ้นแล้ว
    // เช่น พิมพ์ % ได้เงิน 1,201 ปัดขึ้นเป็น 1,210 แต่ % ยังโชว์ค่าที่สอดคล้องกับ 1,201 อยู่ ดูขัดกันเอง)
    pct = r.salary_before > 0 ? (amount / r.salary_before) * 100 : 0;

    const delta = amount - Number(r.amount_increase || 0);
    const projectedTotal = Number(calcSummary.total_used || 0) + delta;
    const projectedRemaining = Number(calcSummary.total_budget || 0) - projectedTotal;
    const maxPct = Number((calcSummary.settings_used && calcSummary.settings_used.max_percent_per_person) || 10);
    const overPerson = pct > maxPct + 1e-9;
    const overBudget = projectedRemaining < -0.005;
    const deltaText = delta > 0 ? `▲ +${fmtMoney(delta)} บาท` : delta < 0 ? `▼ ${fmtMoney(delta)} บาท` : "ไม่เปลี่ยนแปลง";
    const deltaClass = delta > 0 ? "up" : delta < 0 ? "down" : "same";

    preview.innerHTML = `
      <div class="manual-preview-grid">
        <div><span>เงินเดือนเดิม</span><strong>${fmtMoney(r.salary_before)} บาท</strong></div>
        <div><span>% ที่ปรับ</span><strong>${pct.toFixed(3)}%</strong></div>
        <div><span>คำนวณได้ก่อนปัด</span><strong>${fmtMoneyDecimal(raw)} บาท</strong></div>
        <div><span>เงินเพิ่มจริงหลังปัด</span><strong>${fmtMoney(amount)} บาท</strong></div>
        <div><span>เงินเพิ่มเดิม</span><strong>${fmtMoney(r.amount_increase)} บาท</strong></div>
        <div><span>ส่วนต่างจากเดิม</span><strong class="${deltaClass}">${deltaText}</strong></div>
        <div><span>งบคงเหลือเดิม</span><strong>${fmtMoney(calcSummary.remaining)} บาท</strong></div>
        <div><span>งบคงเหลือหลังปรับ</span><strong class="${overBudget ? "danger" : "ok"}">${fmtMoney(projectedRemaining)} บาท</strong></div>
      </div>`;

    const warnings = [];
    if (overPerson) warnings.push(`⚠ เกินเพดานรายบุคคล ${maxPct}%`);
    if (overBudget) warnings.push(`⚠ การปรับนี้ทำให้เกินวงเงิน ${fmtMoney(Math.abs(projectedRemaining))} บาท — ต้องลดรายการอื่นลงก่อนยืนยัน`);
    if (delta > 0 && !overBudget) warnings.push(`ℹ ใช้งบเพิ่ม ${fmtMoney(delta)} บาทจากยอดคงเหลือปัจจุบัน`);
    if (delta < 0) warnings.push(`✓ คืนวงเงินกลับ ${fmtMoney(Math.abs(delta))} บาท — คนอื่นยังไม่ถูกปรับ`);
    warning.innerHTML = warnings.map((x, i) => `<div class="${i === 0 && (overPerson || overBudget) ? "manual-warning-danger" : "manual-warning-info"}">${escapeHtml(x)}</div>`).join("");
  }

  function openManualAmountEditModal(idx, initialMode = "pct") {
    const r = calcResults[idx];
    if (!r || !r.eligible) {
      toast('ติ๊กช่อง "เข้าเกณฑ์" ก่อน จึงจะแก้เองได้', true);
      return;
    }
    manualEditState = { idx, r, mode: initialMode };
    const modal = document.getElementById("manualAmountEditModal");
    const input = document.getElementById("manualEditInput");
    document.getElementById("manualEditTitle").textContent = "ปรับเงินเลื่อนรายบุคคล";
    document.getElementById("manualEditSubtitle").textContent = "ปรับเฉพาะคนนี้ก่อนยืนยัน ระบบจะแสดงส่วนต่างและผลต่องบให้เห็นทันที";
    document.getElementById("manualEditEmployeeCard").innerHTML = `
      <div class="manual-edit-name">${escapeHtml(r.full_name)}</div>
      <div class="manual-edit-meta">${escapeHtml(r.dept_name || "ไม่ระบุหน่วยงาน")} · คะแนน ${Number(r.final_score).toFixed(2)} · อายุงาน ${r.months_worked == null ? "-" : Number(r.months_worked).toFixed(1)} เดือน</div>`;
    const pctBtn = document.getElementById("manualEditPctBtn");
    const amtBtn = document.getElementById("manualEditAmtBtn");
    if (initialMode === "amt") {
      // เปิดตรงเข้าโหมด ฿ เลย (เช่น คลิกดินสอที่คอลัมน์ "เงินเพิ่มจริง") ไม่ต้องกดสลับเองอีกที
      input.value = Number(r.amount_increase || 0);
      input.step = "10";
      document.getElementById("manualEditInputLabel").textContent = "จำนวนเงินเพิ่ม (บาท)";
      amtBtn.classList.add("active");
      pctBtn.classList.remove("active");
    } else {
      input.value = Number(r.percent_increase || 0).toFixed(3);
      input.step = "0.001";
      document.getElementById("manualEditInputLabel").textContent = "เปอร์เซ็นต์ที่เลื่อน";
      pctBtn.classList.add("active");
      amtBtn.classList.remove("active");
    }
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
    renderManualEditPreview();
    setTimeout(() => { input.focus(); input.select(); }, 0);
  }

  function applyManualAmountEdit() {
    if (!manualEditState) return;
    const { idx, r, mode } = manualEditState;
    const input = document.getElementById("manualEditInput");
    const val = Number(input.value);
    if (!Number.isFinite(val) || val < 0) {
      toast("กรุณากรอกตัวเลขตั้งแต่ 0 ขึ้นไป", true);
      return;
    }
    pendingImpactSnapshot = {
      results: JSON.parse(JSON.stringify(calcResults)),
      summary: JSON.parse(JSON.stringify(calcSummary)),
    };
    let pct, amount, raw;
    if (mode === "pct") {
      raw = (r.salary_before * val) / 100;
    } else {
      raw = val;
    }
    amount = roundUp10(raw);
    // เหมือนใน renderManualEditPreview — % ที่บันทึกจริงคำนวณย้อนกลับจากเงินหลังปัดขึ้นหลักสิบเสมอ
    // กันกรณี % ที่โชว์ไม่ตรงกับเงินจริงที่ปัดขึ้นแล้ว (ไม่ว่าจะพิมพ์มาโหมด % หรือ ฿ ก็ตาม)
    pct = r.salary_before > 0 ? (amount / r.salary_before) * 100 : 0;
    const maxPct = Number((calcSummary.settings_used && calcSummary.settings_used.max_percent_per_person) || 10);
    if (pct > maxPct + 1e-9) {
      toast(`เกินเพดานรายบุคคล ${maxPct}% — ยังไม่บันทึกค่าที่ปรับ`, true);
      return;
    }
    r.percent_increase = Math.round(pct * 1000) / 1000;
    // percent_final ใช้ปัด "ลง" เสมอ (ไม่ใช่ปัดปกติแบบ percent_increase ข้างบน) กันไม่ให้ % ที่โชว์คูณ
    // กลับ (salary*pct/100) ได้เงินเกินยอดที่จ่ายจริง — เหมือนกับที่แก้ไว้ใน calc.py (_floor_round)
    // ใช้ความละเอียดตามที่ตั้งไว้ (ไม่ใช่ 3 ตำแหน่งตายตัวแบบ percent_increase) ให้ตรงกับ backend
    r.percent_final = floorRoundPct(pct, getActiveCalcDecimalPlaces());
    r.percent_display = null;  // [v1.42.2] แก้เองแล้ว % ที่โชว์ต้องตรงกับเงินที่พิมพ์
    // เก็บ baseline ที่ระบบเสนอไว้ เพื่อให้ตารางบอกได้ว่าผู้ใช้เปลี่ยนจากค่าใดมาเป็นค่าใด
    r.percent_base = r.origPercentBase ?? r.percent_base ?? 0;
    r.percent_topup = 0;
    r.amount_increase_raw = Math.round(raw * 100) / 100;
    r.amount_increase = amount;
    r.salary_after = r.salary_before + amount;
    r.manual = true;
    recomputeSummaryTotals();
    syncActiveScenarioFromGlobals();
    closeManualEditModal();
    renderCalcTable();
    // v1.37.68: ถ้ากำลังแก้จาก Matrix แบบเต็มจอ ต้อง render ตารางเปรียบเทียบใหม่ด้วย ไม่งั้นช่องที่เพิ่ง
    // แก้จะยังโชว์ค่าเดิมค้างอยู่ (renderCalcTable อัปเดตเฉพาะตารางรายละเอียดซึ่งถูกซ่อนอยู่ตอนนี้)
    if (isMatrixFullscreen()) renderScenarioCompare();
    toast(`ปรับ ${r.full_name} แล้ว — ระบบจะไม่ย้ายเงินของคนอื่นอัตโนมัติ`);
  }

  function initManualAmountEditModal() {
    const modal = document.getElementById("manualAmountEditModal");
    if (!modal) return;
    const input = document.getElementById("manualEditInput");
    const pctBtn = document.getElementById("manualEditPctBtn");
    const amtBtn = document.getElementById("manualEditAmtBtn");
    const setMode = (mode) => {
      if (!manualEditState) return;
      const current = Number(input.value);
      if (Number.isFinite(current)) {
        if (manualEditState.mode === "pct" && mode === "amt") {
          input.value = roundUp10((manualEditState.r.salary_before * current) / 100);
        } else if (manualEditState.mode === "amt" && mode === "pct") {
          input.value = manualEditState.r.salary_before > 0 ? Math.round((current / manualEditState.r.salary_before) * 100 * 1000) / 1000 : 0;
        }
      }
      manualEditState.mode = mode;
      pctBtn.classList.toggle("active", mode === "pct");
      amtBtn.classList.toggle("active", mode === "amt");
      input.step = mode === "pct" ? "0.001" : "10";
      document.getElementById("manualEditInputLabel").textContent = mode === "pct" ? "เปอร์เซ็นต์ที่เลื่อน" : "จำนวนเงินเพิ่ม (บาท)";
      renderManualEditPreview();
      input.focus();
      input.select();
    };
    pctBtn.addEventListener("click", () => setMode("pct"));
    amtBtn.addEventListener("click", () => setMode("amt"));
    input.addEventListener("input", renderManualEditPreview);
    document.getElementById("manualEditApplyBtn").addEventListener("click", applyManualAmountEdit);
    document.getElementById("manualEditCancelBtn").addEventListener("click", closeManualEditModal);
    document.getElementById("manualEditCloseBtn").addEventListener("click", closeManualEditModal);
    modal.addEventListener("click", (e) => { if (e.target === modal) closeManualEditModal(); });
    modal.querySelector(".modal-box").addEventListener("click", (e) => e.stopPropagation());
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); applyManualAmountEdit(); }
      if (e.key === "Escape") { e.preventDefault(); closeManualEditModal(); }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && manualEditState) closeManualEditModal();
    });
  }

  function editPercentCell(td) {
    openManualAmountEditModal(Number(td.dataset.idx), "pct");
  }

  function editAmountCell(td) {
    openManualAmountEditModal(Number(td.dataset.idx), "amt");
  }

  function recomputeSummaryTotals() {
    const totalUsed = calcResults.reduce((sum, r) => sum + r.amount_increase, 0);
    calcSummary.total_used = totalUsed;
    calcSummary.remaining = Math.round((calcSummary.total_budget - totalUsed) * 100) / 100;
    calcSummary.over_budget = totalUsed > calcSummary.total_budget;
  }

  async function runCalculate() {
    const fy = getActiveFiscalYear();
    if (!fy) return;
    const method = document.getElementById("calcMethod").value;
    try {
      const decimalPlaces = Number(document.getElementById("calcDecimalPlaces").value);
      const body = { fiscal_year: fy, decimal_places: decimalPlaces, method };
      // v1.37.59: "ส่วนต่าง" ส่งได้ทั้งวิธี "สมดุล" และ "กำหนดเอง" (เว้นว่าง = null = ให้ระบบหาให้เอง)
      if (method === "balanced") {
        const fr = document.getElementById("customFloorRatio").value.trim();
        body.custom_floor_ratio = fr === "" ? null : Number(fr) / 100;
      }
      // v1.37.66: ส่ง override ของ "ขั้นลดหลั่นต่ออันดับ" เมื่อใช้วิธีที่อิงอันดับ (เว้นว่าง = ใช้ค่าจากตั้งค่า)
      if (method === "rank" || (method === "custom" && document.getElementById("customShape").value === "rank")) {
        const rs = document.getElementById("customRankStep").value.trim();
        body.custom_rank_step = rs === "" ? null : Number(rs);
      }
      if (method === "custom") {
        // วิธี "กำหนดเอง" ต้องส่ง shape (รูปแบบการไล่ลด) เสมอ ส่วน T (custom_top_pct) ส่งเป็น null ถ้า
        // ยังไม่ได้พิมพ์ (backend จะตอบกลับมาเป็น 0% ทุกคน + % อ้างอิงแทน ให้ดูเป็นแนวทางก่อนพิมพ์จริง)
        body.custom_shape = document.getElementById("customShape").value;
        const topPctRaw = document.getElementById("customTopPct").value.trim();
        body.custom_top_pct = topPctRaw === "" ? null : Number(topPctRaw);
        // แบ่งวงเงินคงเหลือ (ถ้าเลือก) มีผลเฉพาะตอนกำหนด T แล้วเท่านั้น — ส่ง "none" เฉยๆ ก็ไม่มีผล
        // ถ้า T ยังว่างอยู่ (backend เช็ค custom_top_pct is not None ก่อนใช้ค่านี้อยู่แล้ว)
        body.custom_topup_mode = document.getElementById("customTopupMode").value;
        // v1.37.58: "ส่วนต่าง" ที่ผู้ใช้กำหนดเอง (คนต่ำสุดได้กี่ % ของคนสูงสุด) เว้นว่าง = null =
        // ให้ระบบหาค่าที่ใช้วงเงินเต็มที่สุดให้เองเหมือนเดิม ส่งเป็นสัดส่วน 0-1 ให้ backend
        const floorRaw = document.getElementById("customFloorRatio").value.trim();
        body.custom_floor_ratio = floorRaw === "" ? null : Number(floorRaw) / 100;
      }
      const data = await api("/api/calculate", "POST", body);
      data.summary.budget_percent = data.summary.settings_used ? data.summary.settings_used.total_budget_percent : "";
      data.summary.calc_request = { ...body };  // [v1.45.6] เก็บตัวเลือกที่ใช้คำนวณแบบนี้ไว้ ใส่ในไฟล์ส่งออก
      overflowRows = data.results;
      overflowSummary = data.summary;
      syncCarryOptionSelects(data.summary.overflow_carry ? 1 : data.summary.capped_record ? 2 : 0, data.summary.carry_in_base, data.summary.capped_pct_full);
      if (method === "custom" && body.custom_top_pct === null && data.results.length) {
        // ยังไม่เคยพิมพ์ T เอง — เติมช่อง T ให้อัตโนมัติด้วยค่าที่วิธี "สมดุล" จะแนะนำ (ของคนคะแนนสูงสุด)
        // เป็นจุดเริ่มต้นให้ลองปรับต่อ กดคำนวณซ้ำแล้วจะได้ผลจริงทันที ไม่ต้องเดาเลขจากศูนย์เอง
        const topRef = data.results[0].percent_reference;
        const topInput = document.getElementById("customTopPct");
        if (topRef && !topInput.value) topInput.value = topRef.toFixed(2);
      }
      // เก็บสถานะดั้งเดิมที่ระบบคำนวณอัตโนมัติไว้ต่อคน เผื่อภายหลังปรับมือแล้วอยากกลับไปอัตโนมัติ
      data.results.forEach((r) => {
        // เก็บ baseline จากการคำนวณอัตโนมัติครบชุด เพื่อให้ "กลับอัตโนมัติ"
        // คืนค่าเดิมแบบ deterministic และไม่ต้องคำนวณคนอื่นใหม่
        r.origEligible = r.eligible;
        r.origRemark = r.remark;
        r.origPercentBase = r.percent_base;
        r.origPercentTopup = r.percent_topup || 0;
        r.origPercentIncrease = r.percent_increase;
        r.origPercentFinal = r.percent_final;
        r.origPercentDisplay = r.percent_display ?? null;
        r.origAmountIncreaseRaw = r.amount_increase_raw;
        r.origAmountIncrease = r.amount_increase;
        r.origSalaryAfter = r.salary_after;
      });
      pendingImpactSnapshot = null;
      const customShapeUsed = method === "custom" ? document.getElementById("customShape").value : null;
      if (scenarios.length === 0 || scenariosFiscalYear !== fy) {
        resetScenarios(data.results, data.summary, method, decimalPlaces, customShapeUsed);
        scenariosFiscalYear = fy;
      } else {
        // ปีงบเดิม มีแบบอยู่แล้ว -> กด "คำนวณ" ซ้ำถือว่าอยากลองวิธีอื่นเทียบ เพิ่มเป็นแบบใหม่ ไม่ทับของเดิม
        addFreshScenario(data.results, data.summary, method, decimalPlaces, customShapeUsed);
        const newScenario = getActiveScenario();
        toast(`สร้าง "${scenarioDisplayName(newScenario)}" ด้วยวิธี "${METHOD_LABELS[method] || method}" ให้เทียบกับแบบก่อนหน้าแล้ว`);
      }
      // คำนวณใหม่ = เปิดมุมมองใหม่ กันการเรียงตารางรายละเอียดจากรอบคำนวณก่อนหน้าค้างอยู่
      // (Matrix ถูกเคลียร์อยู่แล้วใน showScenarioOverview() ด้านล่าง ไม่ต้องเคลียร์ซ้ำที่นี่)
      resetTableSort("calcDetailTable", "position_no");
      showScenarioOverview();
      setCalcPostActionsVisible(true);
      updateCustomTopPctHint();
      updateTSweepTable();
      // v1.37.101: เอา auto-collapse ที่เพิ่มไว้ใน v1.37.92 ออก — ผู้ใช้แจ้งว่าเวลาจะลองคำนวณหลาย ๆ
      // แบบติดกัน (ปรับค่า -> คำนวณ -> ปรับค่าอีก -> คำนวณอีก) กล่องนี้หุบทุกครั้งที่คำนวณเสร็จ ต้องมา
      // กดเปิดใหม่ทุกรอบ รำคาญกว่าปล่อยให้กางค้างไว้ — ตอนนี้กล่องจะกาง/หุบตามที่ผู้ใช้กดเองเท่านั้น
      // ไม่มีการหุบอัตโนมัติอีกต่อไป
    } catch (e) {
      toast(e.message, true);
    }
  }

  // ผลที่บันทึกไว้ของปีนี้ใช้เงินเดือน/ยอดสะสมชุดเก่า (เพราะแก้ผลปีก่อนหน้าทีหลัง) -> เตือนให้คำนวณใหม่
  async function refreshStaleNotice() {
    const box = document.getElementById("calcStaleNotice");
    const fy = getActiveFiscalYear(false);
    if (!box) return;
    if (!fy) { box.classList.add("hidden"); return; }
    const { years } = await api(`/api/results/stale?fiscal_year=${fy}`);
    const y = years[0];
    if (!y) { box.classList.add("hidden"); box.innerHTML = ""; return; }
    const shown = y.people.slice(0, 5).map((p) => {
      const parts = [];
      if (Math.abs((p.saved_salary_before || 0) - (p.current_salary_before || 0)) > 0.005)
        parts.push(`เงินเดือนก่อนเลื่อน ${fmtMoney(p.saved_salary_before)} → ${fmtMoney(p.current_salary_before)}`);
      if (p.saved_carry_in != null && p.current_carry_in != null && Math.abs(p.saved_carry_in - p.current_carry_in) > 0.005)
        parts.push(`ยอดสะสมยกมา ${fmtMoney(p.saved_carry_in)} → ${fmtMoney(p.current_carry_in)}`);
      return `<li>${escapeHtml(p.full_name)}: ${parts.join(" · ")}</li>`;
    }).join("");
    const more = y.count > 5 ? `<li>…และอีก ${y.count - 5} คน</li>` : "";
    box.innerHTML = `<b>ผลที่บันทึกไว้ของปี ${fy} ใช้ข้อมูลชุดเก่า (${y.count} คน)</b> — ผลปีก่อนหน้าถูกแก้หลังบันทึกปีนี้ `
      + `กด "คำนวณ" ใหม่แล้วบันทึก/ส่งออกอีกครั้ง ระบบไม่เปลี่ยนตัวเลขที่บันทึกไว้ให้เอง<ul>${shown}${more}</ul>`;
    box.classList.remove("hidden");
  }

  let civilColumnMeta = null;   // {columns, field_options} จาก backend (โหลดครั้งเดียว)
  let civilColumnMapDraft = null; // ค่าที่กำลังแก้ในหน้าต่างเลือกคอลัมน์ (ยังไม่บันทึก)

  async function openColumnMapModal() {
    civilColumnMeta = await api("/api/export/civil-service-columns", "GET");
    civilColumnMapDraft = [...civilColumnMeta.column_map];
    renderColumnMapList();
    document.getElementById("columnMapModal").classList.remove("hidden");
  }

  function renderColumnMapList() {
    const list = document.getElementById("columnMapList");
    list.innerHTML = "";
    civilColumnMeta.columns.forEach((col, idx) => {
      const row = document.createElement("div");
      row.style.cssText = "display:flex;align-items:center;gap:10px;padding:6px 0;border-bottom:1px solid #eee;";
      const label = document.createElement("div");
      label.style.cssText = "flex:0 0 220px;font-weight:600;";
      label.textContent = `${String.fromCharCode(65 + idx)}. ${col.header}${col.group ? " (" + col.group + ")" : ""}`;
      const select = document.createElement("select");
      select.style.flex = "1";
      civilColumnMeta.field_options.forEach((opt) => {
        const o = document.createElement("option");
        o.value = opt.id; o.textContent = opt.label;
        if (civilColumnMapDraft[idx] === opt.id) o.selected = true;
        select.appendChild(o);
      });
      select.addEventListener("change", () => { civilColumnMapDraft[idx] = select.value; });
      row.appendChild(label); row.appendChild(select);
      list.appendChild(row);
    });
  }

  function initColumnMapModal() {
    document.getElementById("calcColumnMapBtn").addEventListener("click", () =>
      openColumnMapModal().catch((e) => toast(e.message, true)));
    document.getElementById("columnMapCloseBtn").addEventListener("click", () =>
      document.getElementById("columnMapModal").classList.add("hidden"));
    document.getElementById("columnMapResetBtn").addEventListener("click", () => {
      civilColumnMapDraft = civilColumnMeta.columns.map((c) => c.default_field);
      renderColumnMapList();
    });
    document.getElementById("columnMapSaveBtn").addEventListener("click", async () => {
      try {
        await api("/api/export/civil-service-columns", "POST", { column_map: civilColumnMapDraft });
        toast("บันทึกการเลือกคอลัมน์แล้ว ใช้กับการส่งออกรูปแบบนี้ครั้งต่อไป");
        document.getElementById("columnMapModal").classList.add("hidden");
      } catch (e) {
        toast(e.message, true);
      }
    });
  }

  async function exportCalcExcel() {
    const fy = getActiveFiscalYear();
    if (!fy) return;
    if (calcSummary.over_budget) {
      toast("ยังบันทึกไม่ได้: ใช้เงินเกินวงเงิน ต้องลดรายการลงก่อน", true);
      return;
    }
    // v1.39.0: บันทึกผลพร้อมส่งออกในปุ่มเดียว — เดิมปุ่ม "บันทึกผลลัพธ์" หายไปจากหน้าเว็บ ทำให้ไม่มีการล็อก
    // เกณฑ์และเงินเดือนหลังเลื่อนไม่ถูกเก็บเป็นฐานของปีถัดไป
    const saved = await api("/api/save-results", "POST", { fiscal_year: fy, rows: calcResults });
    lastSavedSignature = calcResultsSignature();
    refreshStaleNotice().catch(() => {});
    if (saved.stale_later_years && saved.stale_later_years.length) {
      // ไม่แก้ผลปีหลังให้เอง (ตัวเลขที่บันทึกแล้วห้ามเปลี่ยนเงียบ ๆ) — บอกให้ไปคำนวณปีนั้นใหม่
      const yrs = saved.stale_later_years.map((y) => `ปี ${y.fiscal_year} (${y.count} คน)`).join(", ");
      toast(`บันทึกแล้ว แต่ผลที่บันทึกไว้ของ ${yrs} ยังใช้เงินเดือน/ยอดสะสมชุดเก่า — เปลี่ยนไปปีนั้นแล้วกดคำนวณใหม่และบันทึก`, true);
    }
    const order_no = document.getElementById("calcOrderNo").value.trim();
    const order_date = document.getElementById("calcOrderDate").value.trim();
    const org_name = document.getElementById("calcOrgName").value.trim();
    // ส่งออกตาม "ลำดับที่กำลังแสดงอยู่จริงในตาราง" (ตามที่ผู้ใช้เรียงไว้ล่าสุด — ค่าเริ่มต้นคือตำแหน่ง
    // เลขที่ตาม v1.37.19) ไม่ใช่ให้ backend คำนวณลำดับเอาเองแยกต่างหาก กันกรณีไฟล์ที่ได้ไม่ตรงกับที่
    // เห็นบนจอ (เช่น ผู้ใช้ตั้งใจเรียงตามเลขที่ก่อน export แต่ไฟล์ออกมาเรียงตามคะแนนแทน)
    // calcDetailSortComparators เทียบจาก x.r.field (ออกแบบไว้ใช้กับ {r, originalIndex} ที่ renderCalcTable
    // สร้าง) ต้องห่อ/แกะแบบเดียวกันตรงนี้ ไม่งั้น comparator จะอ่าน field ไม่เจอแล้วไม่เรียงอะไรเลย
    const exportView = applyTableSort(
      "calcDetailTable",
      calcResults.map((r) => ({ r })),
      calcDetailSortComparators
    ).map((x) => x.r);
    const res = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        fiscal_year: fy, rows: exportView, order_no, order_date,
        org_name, total_budget: calcSummary.total_budget || 0,
        decimal_places: getActiveCalcDecimalPlaces(),
        calc_options: {   // [v1.45.6] สรุปตัวเลือกที่ใช้ ใต้ตารางชีต "ที่มาของการคำนวณ"
          request: calcSummary.calc_request || null,
          scenario_name: (() => {
            const sc = scenarios.find((x) => x.id === activeScenarioId);
            return sc ? scenarioDisplayName(sc) : "";
          })(),
          total_budget: calcSummary.total_budget || 0, total_used: calcSummary.total_used || 0,
          remaining: calcSummary.remaining || 0, remaining_reason: calcSummary.remaining_reason || "",
          capped_freed_total: calcSummary.capped_freed_total || 0, capped_shared_total: calcSummary.capped_shared_total || 0,
          capped_person_trim_total: calcSummary.capped_person_trim_total || 0,
          carry_added_total: calcSummary.carry_added_total || 0, carry_paid_total: calcSummary.carry_paid_total || 0,
          app_version: document.getElementById("versionBadge")?.textContent || "",
        },
      }),
    });
    if (!res.ok) {
      toast("ส่งออกไฟล์ไม่สำเร็จ", true);
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `salary-raise-${fy}.xlsx`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    toast("บันทึกผลและส่งออกไฟล์ Excel แล้ว");
  }

  // v1.37.75: การ์ดเลือกวิธี — ซิงก์กับ <select id="calcMethod"> ที่ซ่อนไว้ (ยังเป็นแหล่งความจริงเดียว
  // ที่ logic คำนวณทั้งหมดอ่านค่าจาก .value) การ์ดแค่เปลี่ยนค่า select แล้วยิง 'change' ต่อ ไม่ต้องแตะ
  // โค้ดคำนวณที่มีอยู่แล้วเลย
  function syncMethodCards(selectedValue) {
    document.querySelectorAll("#calcMethodCards .method-card").forEach((card) => {
      const isSelected = card.dataset.value === selectedValue;
      card.classList.toggle("selected", isSelected);
      card.setAttribute("aria-checked", String(isSelected));
    });
  }

  function initMethodCards() {
    const select = document.getElementById("calcMethod");
    const group = document.getElementById("calcMethodCards");
    if (!select || !group) return;
    syncMethodCards(select.value);
    group.querySelectorAll(".method-card").forEach((card) => {
      const choose = () => {
        if (select.value === card.dataset.value) return;
        select.value = card.dataset.value;
        select.dispatchEvent(new Event("change"));
        syncMethodCards(select.value);
      };
      card.addEventListener("click", choose);
      card.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); choose(); }
      });
    });
  }

  // v1.37.75: popover สำหรับไอคอน ⓘ แทน title="" เดิม — กด/แตะแสดงใกล้จุดที่กด ปิดเมื่อกดที่อื่นหรือ Esc
  // (แทนที่จะพึ่ง hover ซึ่งใช้ไม่ได้บนมือถือ และเป็นสาเหตุที่คำอธิบายยาว ๆ ไม่เคยถูกเห็นเลย)
  function initInfoIcons() {
    const popover = document.getElementById("infoPopover");
    if (!popover) return;
    const hide = () => popover.classList.add("hidden");
    document.addEventListener("click", (ev) => {
      const icon = ev.target.closest(".info-icon");
      if (!icon) { hide(); return; }
      ev.stopPropagation();
      popover.textContent = icon.dataset.info || "";
      popover.classList.remove("hidden");
      const rect = icon.getBoundingClientRect();
      const top = rect.bottom + 6;
      let left = rect.left;
      const maxLeft = window.innerWidth - 292;
      if (left > maxLeft) left = Math.max(8, maxLeft);
      popover.style.top = `${top}px`;
      popover.style.left = `${left}px`;
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") hide();
      if ((ev.key === "Enter" || ev.key === " ") && document.activeElement?.classList.contains("info-icon")) {
        ev.preventDefault();
        document.activeElement.click();
      }
    });
  }

  // v1.37.75: ตัวอย่างผลลัพธ์สดใต้ช่อง "ส่วนต่าง: คนต่ำสุดได้อย่างน้อย" — เดิมต้องตีความ % เอง
  // เปลี่ยนเป็นเห็นตัวเลขจริงทันทีโดยอิง T ที่พิมพ์ไว้ (หรือบอกว่าจะรอคำนวณให้ถ้ายังไม่พิมพ์ T)
  function updateFloorRatioExample() {
    const example = document.getElementById("customFloorRatioExample");
    if (!example) return;
    const ratioRaw = document.getElementById("customFloorRatio")?.value.trim();
    const topRaw = document.getElementById("customTopPct")?.value.trim();
    const ratio = Number(ratioRaw);
    if (!ratioRaw || Number.isNaN(ratio)) { example.textContent = ""; return; }
    const top = Number(topRaw);
    if (!topRaw || Number.isNaN(top)) {
      example.textContent = `เช่น ถ้าคนสูงสุดได้ 6% → คนต่ำสุดได้อย่างน้อย ${(6 * ratio / 100).toFixed(2)}%`;
      return;
    }
    example.textContent = `คนสูงสุดได้ ${top}% → คนต่ำสุดได้อย่างน้อย ${(top * ratio / 100).toFixed(2)}%`;
  }

  // v1.37.90: ดึง logic แสดง/ซ่อนช่องตั้งค่าเพิ่มเติมออกมาเป็นฟังก์ชันแยก เดิมอยู่ใน callback ของ
  // 'change' event เฉยๆ พอเปลี่ยนมาใช้การ์ดเลือกวิธี (v1.37.75) ตอนโหลดหน้าครั้งแรก select ค่าเริ่มต้น
  // เป็น "rank" อยู่แล้วโดยไม่มี 'change' event ยิงเลย (ไม่มีอะไรเปลี่ยนค่า) กล่อง "ตั้งค่าเพิ่มเติม" +
  // ช่อง "ขั้นลดหลั่นต่ออันดับ" ที่ควรโชว์เพราะ default เป็น "ไล่ตามอันดับ" จึงไม่โผล่ตั้งแต่แรกให้เห็น
  // (ต้องสลับวิธีไปมาก่อนถึงจะเห็น) — ย้ายมาเป็นฟังก์ชันเรียกซ้ำได้ แล้วเรียกทันที 1 ครั้งตอน init ด้วย
  function updateCustomMethodVisibility() {
    const method = document.getElementById("calcMethod").value;
    const isCustom = method === "custom";
    document.getElementById("customTopPctWrap").classList.toggle("hidden", !isCustom);
    document.getElementById("customShapeWrap").classList.toggle("hidden", !isCustom);
    document.getElementById("customTopupModeWrap").classList.toggle("hidden", !isCustom);
    const usesRankStep = method === "rank"
      || (isCustom && document.getElementById("customShape").value === "rank");
    document.getElementById("customRankStepWrap").classList.toggle("hidden", !usesRankStep);
    if (usesRankStep) prefillRankStepFromSettings();
    const usesFloorRatio = isCustom || method === "balanced";
    document.getElementById("customFloorRatioWrap").classList.toggle("hidden", !usesFloorRatio);
    const showSettingsBox = isCustom || usesRankStep || usesFloorRatio;
    document.getElementById("customMethodSettings").classList.toggle("hidden", !showSettingsBox);
    updateCustomTopPctHint();
    updateFloorRatioExample();
    updateTSweepTable();
    syncMethodCards(method);
  }

  function initCalcTab() {
    wireSortableHeaders("calcDetailTable", () => renderCalcTable());
    // แสดง/ซ่อนช่องพิมพ์ T + เลือกรูปแบบ เฉพาะตอนเลือกวิธี "กำหนดเอง" — สองช่องนี้ไม่มีความหมายกับวิธี
    // อื่นเลย (มี T ในตัวอยู่แล้วจากการค้นหาอัตโนมัติ) จึงซ่อนไว้ไม่ให้รกตาปกติ
    document.getElementById("calcMethod").addEventListener("change", updateCustomMethodVisibility);
    initCalcPrefs();  // [v1.45.1] คืนค่าวิธี/ตัวเลือกที่ใช้ล่าสุด ก่อนวาดการ์ดวิธี
    initMethodCards();
    updateCustomMethodVisibility();
    initInfoIcons();
    // v1.37.56: กางตารางเทียบ T ครั้งแรกค่อยยิง request (ไม่คำนวณทิ้งไว้ตอนพับอยู่) และคำนวณใหม่เมื่อ
    // เปลี่ยนรูปแบบไล่ลด/โหมดแบ่งวงเงินคงเหลือ เพราะสองค่านั้นเปลี่ยนผลของทุกแถวในตาราง
    document.getElementById("tSweepBox").addEventListener("toggle", (ev) => {
      if (ev.target.open) updateTSweepTable();
    });
    document.getElementById("customShape").addEventListener("change", updateTSweepTable);
    document.getElementById("customTopupMode").addEventListener("change", updateTSweepTable);
    document.getElementById("customFloorRatio").addEventListener("change", updateTSweepTable);
    document.getElementById("customFloorRatio").addEventListener("input", updateFloorRatioExample);
    // v1.37.70: "ขั้นลดหลั่นต่ออันดับ" ย้ายมาอยู่หน้าคำนวณที่เดียวแล้ว (เอาออกจากหน้าตั้งค่า) จึงต้อง
    // บันทึกลงค่าของปีงบให้ด้วย ไม่งั้นจะกลายเป็นค่าชั่วคราวที่หายทุกครั้งและไม่มีที่เก็บนโยบายรายปีอีกเลย
    document.getElementById("customRankStep").addEventListener("change", saveRankStepToFiscalYear);
    // [v1.42.0] ตัวเลือกยอดสะสม: บันทึกเป็นค่าของปีงบ (ให้ตรงกับหน้าตั้งค่าและถูกล็อกตอนบันทึกผล) แล้วคำนวณใหม่
    ["calcOverflowCarry", "calcCarryInBase", "calcCappedPctFull"].forEach((id) =>
      document.getElementById(id)?.addEventListener("change", saveCarryOptionsAndRecalc));
    // v1.37.48: อัปเดตคำแนะนำ T ทันทีที่พิมพ์ (ไม่ต้องรอกด "คำนวณ") ให้เห็นว่าเลขที่พิมพ์อยู่ตรงกับ
    // ค่าที่ใช้วงเงินเต็มที่สุด (ที่คำนวณไว้จากการกด "คำนวณ" ครั้งล่าสุด) หรือยัง
    document.getElementById("customTopPct").addEventListener("input", updateCustomTopPctHint);
    document.getElementById("customTopPct").addEventListener("input", updateFloorRatioExample);
    document.getElementById("activeScenarioSelect").addEventListener("change", (ev) => {
      // เลือกแบบตรงจากแถบเครื่องมือ (ไม่ต้องเลื่อนลงไปกด "ดูรายละเอียด" ในตารางเปรียบเทียบ) — สลับ
      // ค่าจริง (calcResults/calcSummary) ที่ปุ่มบันทึก/ส่งออกจะใช้ แล้ว re-render ทุกจุดที่อาจกำลังโชว์
      // อยู่ (ตารางรายละเอียดถ้าเปิดค้างอยู่ + ตารางเปรียบเทียบเผื่อย้อนกลับไปดูทีหลัง) ให้ตรงกันเสมอ
      switchScenario(Number(ev.target.value));
      renderScenarioCompare();
    });
    document.getElementById("calcRunBtn").addEventListener("click", withButtonLoading(
      document.getElementById("calcRunBtn"), "กำลังคำนวณ...", runCalculate));
    document.getElementById("calcExportBtn").addEventListener("click", () => exportCalcExcel().catch((e) => toast(e.message, true)));
    initColumnMapModal();
    initManualAmountEditModal();
    document.getElementById("scenarioBackBtn")?.addEventListener("click", () => showScenarioOverview());
  }

  // ================= ปีงบประมาณที่มีอยู่จริง =================
  let knownFiscalYears = [];
  let showAllFiscalYears = false;

  function fiscalYearStatusHtml(item) {
    if (item.has_settings) return '<span class="fy-status ok">✓ ตั้งค่าแล้ว</span>';
    return '<span class="fy-status warn">⚠ ยังไม่ได้ตั้งค่า</span>';
  }

  function renderFyYearPick() {
    const pick = document.getElementById("fySettingsYearPick");
    if (!pick) return;
    const cur = document.getElementById("fySettingsYear").value.trim();
    const known = knownFiscalYears.map((x) => String(x.fiscal_year));
    pick.innerHTML = `<option value="">— เลือกปีงบประมาณ —</option>` +
      knownFiscalYears.map((x) => `<option value="${x.fiscal_year}">ปี ${x.fiscal_year} · ${x.has_settings ? "✓ ตั้งค่าแล้ว" : "⚠ ยังไม่ได้ตั้งค่า"}</option>`).join("") +
      `<option value="new">+ เพิ่มปีงบประมาณใหม่…</option>`;
    const newBox = document.getElementById("fyNewYearBox");
    if (cur && known.includes(cur)) {
      pick.value = cur;
      newBox.classList.add("hidden");
    } else if (cur) {
      pick.value = "new";
      newBox.classList.remove("hidden");
    } else if (activeFiscalYear && known.includes(String(activeFiscalYear))) {
      // เปิดหน้าตั้งค่าครั้งแรก: แสดงปีที่กำลังทำงานอยู่ให้เลย ไม่ต้องเริ่มจากหน้าว่าง
      pick.value = String(activeFiscalYear);
      document.getElementById("fySettingsYear").value = String(activeFiscalYear);
      loadFySettings().catch((e) => toast(e.message, true));
    } else {
      pick.value = "";
    }
  }

  function renderFiscalYearList() {
    renderFyYearPick();
    const list = document.getElementById("fySettingsYearList");
    const moreBtn = document.getElementById("fySettingsSeeMoreBtn");
    if (!list) return;
    const rows = showAllFiscalYears ? knownFiscalYears : knownFiscalYears.slice(0, 5);
    if (!knownFiscalYears.length) {
      list.innerHTML = '<div class="empty-state">ยังไม่มีปีงบประมาณในระบบ — เริ่มได้ด้วยการสร้างปีใหม่ด้านล่าง</div>';
      if (moreBtn) moreBtn.style.display = "none";
      return;
    }
    list.innerHTML = rows.map((item) => {
      const fy = Number(item.fiscal_year);
      const action = item.has_settings
        ? `<button type="button" class="btn" data-fy-action="edit" data-fy="${fy}">ดู / แก้ไข</button>`
        : `<button type="button" class="btn primary" data-fy-action="setup" data-fy="${fy}">ตั้งค่า</button>`;
      const deleteAction = `<button type="button" class="btn danger" data-fy-action="delete" data-fy="${fy}">ลบปี</button>`;
      const sources = [];
      if (item.has_evaluations) sources.push("มีคะแนน");
      if (item.has_results) sources.push("มีผลคำนวณ");
      const sourceText = sources.length ? ` · ${sources.join(" · ")}` : "";
      return `<div class="fy-year-item"><div><div class="fy-year-title">ปีงบประมาณ ${fy}</div><div>${fiscalYearStatusHtml(item)}<span class="hint">${sourceText}</span></div></div><div class="form-actions" style="margin:0;">${action}${deleteAction}</div></div>`;
    }).join("");
    if (moreBtn) {
      moreBtn.style.display = knownFiscalYears.length > 5 ? "inline-block" : "none";
      moreBtn.textContent = showAllFiscalYears ? "แสดงเฉพาะ 5 ปีล่าสุด" : `ดูเพิ่มเติม (${knownFiscalYears.length - 5} ปี)`;
    }
    list.querySelectorAll('[data-fy-action]').forEach((btn) => {
      btn.addEventListener("click", () => {
        const fy = Number(btn.dataset.fy);
        if (btn.dataset.fyAction === "delete") {
          document.getElementById("fySettingsYear").value = fy;
          deleteFyYear().catch((e) => toast(e.message, true));
          return;
        }
        document.getElementById("fySettingsYear").value = fy;
        loadFySettings().catch((e) => toast(e.message, true));
      });
    });
  }

  async function loadKnownFiscalYears() {
    const data = await api("/api/settings/fiscal-years", "GET");
    knownFiscalYears = data.years || [];
    const dl = document.getElementById("fiscalYearOptions");
    if (dl) dl.innerHTML = knownFiscalYears.map((x) => `<option value="${x.fiscal_year}"></option>`).join("");
    const selector = document.getElementById("activeFiscalYearSelect");
    if (selector) {
      selector.innerHTML = `<option value="">— เลือกปีงบประมาณ —</option>` +
        knownFiscalYears.map((x) => `<option value="${x.fiscal_year}">ปี ${x.fiscal_year}</option>`).join("");
      selector.value = activeFiscalYear ? String(activeFiscalYear) : "";
    }
    const labels = knownFiscalYears.length
      ? `ปีที่มีข้อมูลแล้ว: ${knownFiscalYears.map((x) => x.fiscal_year).join(", ")}`
      : "ยังไม่มีข้อมูลปีงบประมาณในระบบ — เลือกปีใหม่ได้จากขั้นตอนนำเข้า";
    const settingsHint = document.getElementById("fySettingsYearHint");
    if (settingsHint) settingsHint.textContent = labels;
    renderFiscalYearList();
  }

  // ================= ตั้งค่า =================
  function renderJobGroupTable(ranges) {
    // v1.38.16: เปลี่ยนจาก <input type="number"> เป็น type="text" ใส่ comma คั่นหลักพัน (เช่น
    // "6,410") ให้อ่านง่ายขึ้น — number input ของเบราว์เซอร์ใส่ comma ในค่าไม่ได้เลย จึงต้องสลับชนิด
    // ช่อง ตอนโฟกัส/พิมพ์แก้ค่าจะโชว์เป็นตัวเลขดิบไม่มี comma (แก้ง่าย เคอร์เซอร์ไม่กระโดด) พอคลิก
    // ออกจากช่อง (blur) ค่อยจัด format ใส่ comma กลับให้อัตโนมัติ — readJobGroupTable() ตัด comma
    // ออกก่อนแปลงเป็นตัวเลขเสมอ ไม่ว่าช่องจะอยู่ในสถานะ format หรือดิบตอนอ่านค่า
    const tbody = document.getElementById("jobGroupTableBody");
    tbody.innerHTML = "";
    const makeAmountInput = (value) => {
      const input = document.createElement("input");
      input.type = "text"; input.inputMode = "numeric";
      input.value = fmtMoney(value);
      input.style.width = "110px";
      input.addEventListener("focus", () => {
        const raw = input.value.replace(/,/g, "");
        input.value = raw;
        input.select();
      });
      input.addEventListener("blur", () => {
        const num = Number(input.value.replace(/,/g, "")) || 0;
        input.value = fmtMoney(num);
      });
      return input;
    };
    ranges.forEach((g) => {
      const tr = document.createElement("tr");
      tr.dataset.id = g.id;
      const minInput = makeAmountInput(g.min);
      const maxInput = makeAmountInput(g.max);
      const tdLabel = document.createElement("td");
      tdLabel.className = "left"; tdLabel.textContent = g.label;
      const tdMin = document.createElement("td"); tdMin.appendChild(minInput);
      const tdMax = document.createElement("td"); tdMax.appendChild(maxInput);
      tr.appendChild(tdLabel); tr.appendChild(tdMin); tr.appendChild(tdMax);
      tbody.appendChild(tr);
    });
    tbody.dataset.rangesJson = JSON.stringify(ranges);
  }

  function readJobGroupTable() {
    const tbody = document.getElementById("jobGroupTableBody");
    const original = JSON.parse(tbody.dataset.rangesJson || "[]");
    return Array.from(tbody.querySelectorAll("tr")).map((tr, idx) => {
      const inputs = tr.querySelectorAll("input");
      return {
        id: original[idx].id, label: original[idx].label,
        min: Number(inputs[0].value.replace(/,/g, "") || 0), max: Number(inputs[1].value.replace(/,/g, "") || 0),
      };
    });
  }

  let fyDirty = false;
  function setFyDirty(v) {
    fyDirty = !!v;
    const bar = document.getElementById("fySaveBar");
    const txt = document.getElementById("fyDirtyText");
    if (bar) bar.classList.toggle("is-dirty", fyDirty);
    if (txt) txt.textContent = fyDirty ? "● มีการแก้ไขที่ยังไม่บันทึก" : "✓ บันทึกแล้ว — ไม่มีการแก้ไขค้าง";
    const revert = document.getElementById("fySettingsRevertBtn");
    if (revert) revert.disabled = !fyDirty;
  }

  function setFyFormValues(eff) {
    document.getElementById("fySetMinTenure").value = eff.min_tenure_months ?? "";
    document.getElementById("fySetMaxPercent").value = eff.max_percent_per_person ?? "";
    document.getElementById("fySetBudgetPercent").value = eff.total_budget_percent ?? "";
    document.getElementById("fySetMinScoreDi").value = eff.min_score_for_di ?? "";
    document.getElementById("fySetTierScore1").value = eff.tier_score_1 ?? "";
    document.getElementById("fySetTierScore2").value = eff.tier_score_2 ?? "";
    document.getElementById("fySetTierScore4").value = eff.tier_score_4 ?? "";
    document.getElementById("fySetReferenceNote").value = eff.reference_note ?? "";
    // [v1.42.0] ยอดสะสม — ค่าว่าง/ไม่เคยตั้ง = 0 (พฤติกรรมเดิม)
    document.getElementById("fySetOverflowCarry").value = carryModeOf(eff.job_group_overflow_carry);
    document.getElementById("fySetCarryInBase").value = Number(eff.carry_in_base) ? "1" : "0";
    document.getElementById("fySetCappedPctFull").value = Number(eff.capped_pct_full) ? "1" : "0";
    syncCarryInBaseVisibility();
    renderJobGroupTable(eff.job_group_salary_ranges || []);
    updateFyTierPreview();
  }

  /** [v1.42.0] ตัวเลือกฐานคำนวณมีความหมายเฉพาะตอนเลือก "เก็บสะสม" — ซ่อนไว้ตอนเลือกแบ่งให้คนอื่น */
  function syncCarryInBaseVisibility() {
    const on = document.getElementById("fySetOverflowCarry")?.value === "1";
    document.getElementById("fySetCarryInBaseWrap")?.classList.toggle("hidden", !on);
    document.getElementById("fySetCappedPctFullWrap")?.classList.toggle("hidden", !on);
    renderOverflowExplain("fySetOverflowExplain", document.getElementById("fySetOverflowCarry")?.value, null);
  }

  function clearFyForm() {
    setFyFormValues({});
    document.getElementById("jobGroupTableBody").innerHTML = "";
    document.getElementById("jobGroupTableBody").dataset.rangesJson = "[]";
  }

  function updateFyTierPreview() {
    const el = document.getElementById("fyTierPreview");
    if (!el) return;
    const n = id => Number(document.getElementById(id)?.value);
    const a = n("fySetTierScore1"), b = n("fySetTierScore2"), c = n("fySetMinScoreDi"), d = n("fySetTierScore4");
    const valid = [a,b,c,d].every(Number.isFinite) && 0 <= d && d < c && c < b && b < a && a <= 100;
    if (!valid) {
      el.innerHTML = `<span style="color:#b42318;"><strong>กรุณาตรวจตัวเลข:</strong> คะแนนขั้นต่ำต้องลดลงตามลำดับ
        ดีเด่น → ดีมาก → ดี → พอใช้ เช่น <strong>95 / 85 / 75 / 65</strong></span>`;
      return;
    }
    const fmt = x => Number.isInteger(x) ? String(x) : x.toFixed(2).replace(/0+$/, '').replace(/\.$/, '');
    el.innerHTML = `<strong>ระบบจะแบ่งคะแนนให้ดังนี้</strong><br>
      ดีเด่น: <strong>≥ ${fmt(a)}</strong><br>
      ⭐ ดีมาก: <strong>≥ ${fmt(b)} และ &lt; ${fmt(a)}</strong><br>
      ดี: <strong>≥ ${fmt(c)} และ &lt; ${fmt(b)}</strong><br>
      ✓ พอใช้: <strong>≥ ${fmt(d)} และ &lt; ${fmt(c)}</strong><br>
      — ต้องปรับปรุง: <strong>&lt; ${fmt(d)}</strong>`;
  }

  function initSettingsTab() {
    const fyInput = document.getElementById("fySettingsYear");
    document.getElementById("fySettingsLoadBtn").addEventListener("click", () => loadFySettings().catch((e) => toast(e.message, true)));
    fyInput.addEventListener("change", () => {
      if (fyInput.value) loadFySettings().catch((e) => toast(e.message, true));
    });
    ["fySetTierScore1", "fySetTierScore2", "fySetMinScoreDi", "fySetTierScore4"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.addEventListener("input", updateFyTierPreview);
    });
    updateFyTierPreview();
    const moreBtn = document.getElementById("fySettingsSeeMoreBtn");
    if (moreBtn) moreBtn.addEventListener("click", () => {
      showAllFiscalYears = !showAllFiscalYears;
      renderFiscalYearList();
    });
    document.getElementById("fySettingsForm").addEventListener("submit", saveFySettings);
    document.getElementById("fySettingsApplyDefaultsBtn").addEventListener("click", applyFyDefaults);
    document.getElementById("fySettingsDeleteBtn").addEventListener("click", deleteFyYear);
    // v1.40.0: เลือกปีทางเดียวจาก dropdown (มี "+ เพิ่มปีงบประมาณใหม่…" ท้ายรายการ)
    const pick = document.getElementById("fySettingsYearPick");
    let pickPrev = "";
    pick.addEventListener("focus", () => { pickPrev = pick.value; });
    pick.addEventListener("change", () => {
      if (fyDirty && !confirm("มีการแก้ไขเกณฑ์ที่ยังไม่บันทึก — เปลี่ยนปีแล้วการแก้ไขจะหาย ต้องการเปลี่ยนหรือไม่?")) {
        pick.value = pickPrev;
        return;
      }
      const newBox = document.getElementById("fyNewYearBox");
      if (pick.value === "new") {
        newBox.classList.remove("hidden");
        fyInput.value = "";
        document.getElementById("fySettingsForm").classList.add("hidden");
        document.getElementById("fySettingsStatus").textContent = "พิมพ์ปี พ.ศ. ที่ต้องการ แล้วกด “เริ่มตั้งค่าปีนี้”";
        setFyDirty(false);
        fyInput.focus();
        return;
      }
      newBox.classList.add("hidden");
      fyInput.value = pick.value;
      loadFySettings().catch((e) => toast(e.message, true));
      pickPrev = pick.value;
    });
    const form = document.getElementById("fySettingsForm");
    form.addEventListener("input", () => setFyDirty(true));
    document.getElementById("fySetOverflowCarry")?.addEventListener("change", syncCarryInBaseVisibility);
    document.getElementById("fySettingsStatus").addEventListener("click", (ev) => {
      if (ev.target.closest("[data-fy-use-defaults]")) applyFyDefaults().catch((e) => toast(e.message, true));
    });
    document.getElementById("fySettingsRevertBtn").addEventListener("click", () => {
      if (!fyDirty) return;
      if (!confirm("ยกเลิกการแก้ไขทั้งหมด แล้วกลับไปใช้ค่าที่บันทึกไว้?")) return;
      loadFySettings().catch((e) => toast(e.message, true));
    });
    // เตือนก่อนออกจากแท็บตั้งค่าถ้ายังไม่บันทึก (ดักทั้งแท็บบนสุดและแถบขั้นตอน เพราะแถบขั้นตอนกดผ่าน .tab-btn)
    document.addEventListener("click", (ev) => {
      const btn = ev.target.closest(".tab-btn");
      if (!btn || !fyDirty) return;
      const active = document.querySelector(".tab-btn.active")?.dataset.tab;
      if (active !== "tab-settings" || btn.dataset.tab === "tab-settings") return;
      if (!confirm("มีการแก้ไขเกณฑ์ที่ยังไม่บันทึก — ออกจากหน้านี้แล้วการแก้ไขจะหาย ต้องการออกหรือไม่?")) {
        ev.stopImmediatePropagation();
        ev.preventDefault();
      } else {
        loadFySettings().catch(() => {});
      }
    }, true);
    // ไม่โหลดปีใดเข้า form อัตโนมัติ — User เลือกปีจากรายการหรือสร้างปีใหม่เอง
  }

  async function loadFySettings() {
    const rawFy = document.getElementById("fySettingsYear").value.trim();
    if (!rawFy) {
      clearFyForm();
      document.getElementById("fySettingsForm").classList.add("hidden");
      document.getElementById("fySettingsStatus").textContent = "เลือกปีงบประมาณที่ต้องการดูหรือแก้เกณฑ์";
      return;
    }
    const fy = Number(rawFy);
    if (!Number.isInteger(fy) || fy < 2500 || fy > 3000) {
      toast("ปีงบประมาณต้องเป็น พ.ศ. 2500-3000", true);
      return;
    }
    const data = await api(`/api/settings/fiscal-year/${fy}`);
    document.getElementById("fySettingsForm").classList.remove("hidden");
    const pickEl = document.getElementById("fySettingsYearPick");
    if (pickEl && [...pickEl.options].some((o) => o.value === String(fy))) {
      pickEl.value = String(fy);
      document.getElementById("fyNewYearBox").classList.add("hidden");
    }
    const statusEl = document.getElementById("fySettingsStatus");
    const snapBox = document.getElementById("fySnapshotBox");

    if (data.has_saved_settings) {
      setFyFormValues(data.effective);
      const refHtml = data.effective.reference_note
        ? `<div class="reference-note-display"><svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z'/><path d='M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z'/></svg> อ้างอิง: ${escapeHtml(data.effective.reference_note)}</div>` : "";
      statusEl.innerHTML = `<strong>✓ ปี ${fy} มีการตั้งค่าที่บันทึกไว้แล้ว</strong> — ค่าด้านล่างคือค่าที่ใช้จริงของปีนี้ ไม่ใช่ค่า Default กลาง${refHtml}`;
    } else {
      clearFyForm();
      // v1.40.0: ปีที่ยังไม่ตั้งค่า ไม่โชว์ฟอร์มว่าง (ซึ่งขึ้นตัวแดงว่าตัวเลขผิด) — ให้เลือกจุดเริ่มก่อน
      document.getElementById("fySettingsForm").classList.add("hidden");
      // v1.39.0: ปีใหม่ไม่ควรเริ่มจากหน้าว่าง — ถ้ามีปีก่อนที่ตั้งค่าไว้ เสนอให้ใช้เกณฑ์เดิมได้ในคลิกเดียว
      let prev = null;
      for (let y = fy - 1; y >= fy - 5; y -= 1) {
        try {
          const d = await api(`/api/settings/fiscal-year/${y}`);
          if (d.has_saved_settings) { prev = { year: y, values: d.effective }; break; }
        } catch (e) { /* ปีนั้นไม่มี ข้ามไป */ }
      }
      if (prev) {
        statusEl.innerHTML = `<div class="new-fy-offer"><strong>🆕 ปี ${fy} ยังไม่ได้ตั้งเกณฑ์ — ใช้เกณฑ์เดิมของปี ${prev.year} ไหม?</strong><br>
          ทำงานขั้นต่ำ ${prev.values.min_tenure_months} เดือน · เพดานรายคน ${prev.values.max_percent_per_person}% · วงเงินรวม ${prev.values.total_budget_percent}% · คะแนนขั้นต่ำ ${prev.values.min_score_for_di}
          <div class="form-actions" style="margin-top:8px;"><button type="button" class="btn primary" id="fyUsePrevBtn">ใช้เกณฑ์ของปี ${prev.year} แล้วบันทึก</button>
          <button type="button" class="btn" data-fy-use-defaults>เริ่มจากค่าเริ่มต้นของระบบ</button>
          <span class="hint">มีประกาศใหม่ค่อยแก้ทีหลังได้</span></div></div>`;
        document.getElementById("fyUsePrevBtn").addEventListener("click", () => {
          setFyFormValues(prev.values);
          document.getElementById("fySettingsForm").requestSubmit();
        });
      } else {
        statusEl.innerHTML = `<div><strong>🆕 ปี ${fy} ยังไม่เคยตั้งค่า</strong><br>ระบบมีค่ามาตรฐานตามระเบียบให้แล้ว ตรวจแล้วกด “บันทึก”
          <div class="form-actions" style="margin-top:8px;"><button type="button" class="btn primary" data-fy-use-defaults>เริ่มจากค่าเริ่มต้นของระบบ</button></div></div>`;
      }
    }

    if (data.audit_log && data.audit_log.length) {
      const rows = data.audit_log.map((log) => `
        <tr><td>${escapeHtml(log.saved_at)}</td><td>${log.min_tenure_months} เดือน</td>
        <td>${log.max_percent_per_person}%</td><td>${log.total_budget_percent}%</td>
        <td>${log.min_score_for_di}</td><td>${log.tier_score_1 ?? "-"} / ${log.tier_score_2 ?? "-"} / ${log.tier_score_4 ?? "-"}</td></tr>`).join("");
      snapBox.innerHTML = `<div class="import-summary" style="margin-top:14px;"><strong>ประวัติการบันทึกผลลัพธ์ของปี ${fy}</strong>
        — ตัวเลขที่บันทึกไปแล้วจะไม่เปลี่ยนตามการแก้ค่าภายหลัง</div>
        <table class="data-table" style="margin-top:8px;"><thead><tr><th>วันที่บันทึก</th><th>ขั้นต่ำ</th><th>เพดาน/คน</th><th>เพดานรวม</th><th>คะแนนดีขั้นต่ำ</th><th>เกณฑ์ดีเด่น/ดีมาก/พอใช้</th></tr></thead>
        <tbody>${rows}</tbody></table>`;
    } else {
      snapBox.innerHTML = `<p class="hint">ปี ${fy} ยังไม่มีประวัติการบันทึกผลลัพธ์</p>`;
    }
    setFyDirty(false);
  }

  async function saveFySettings(ev) {
    ev.preventDefault();
    const rawFy = document.getElementById("fySettingsYear").value.trim();
    if (!rawFy) return toast("กรุณาระบุปีงบประมาณก่อน", true);
    const fy = Number(rawFy);
    if (!Number.isInteger(fy) || fy < 2500 || fy > 3000) return toast("ปีงบประมาณต้องเป็น พ.ศ. 2500-3000", true);
    const ranges = readJobGroupTable();
    if (!ranges.length) return toast("กรุณาใช้ค่ามาตรฐานหรือกรอกตารางอัตราเงินเดือนของปีนี้ก่อนบันทึก", true);
    const requiredIds = ["fySetMinTenure", "fySetMaxPercent", "fySetBudgetPercent", "fySetMinScoreDi", "fySetTierScore1", "fySetTierScore2", "fySetTierScore4"];
    if (requiredIds.some((id) => document.getElementById(id).value === "")) return toast("กรุณากรอกค่าหลักของปีนี้ให้ครบก่อนบันทึก", true);
    const tier1 = Number(document.getElementById("fySetTierScore1").value);
    const tier2 = Number(document.getElementById("fySetTierScore2").value);
    const good = Number(document.getElementById("fySetMinScoreDi").value);
    const tier4 = Number(document.getElementById("fySetTierScore4").value);
    if (!(0 <= tier4 && tier4 < good && good < tier2 && tier2 < tier1 && tier1 <= 100)) {
      return toast("บันทึกไม่ได้: คะแนนขั้นต่ำต้องเรียงจากสูงไปต่ำ เช่น ดีเด่น 95, ดีมาก 85, ดี 75, พอใช้ 65", true);
    }
    const values = {
      min_tenure_months: Number(document.getElementById("fySetMinTenure").value),
      max_percent_per_person: Number(document.getElementById("fySetMaxPercent").value),
      total_budget_percent: Number(document.getElementById("fySetBudgetPercent").value),
      min_score_for_di: Number(document.getElementById("fySetMinScoreDi").value),
      tier_score_1: Number(document.getElementById("fySetTierScore1").value),
      tier_score_2: Number(document.getElementById("fySetTierScore2").value),
      tier_score_4: Number(document.getElementById("fySetTierScore4").value),
      max_topup_percent: "",
      job_group_overflow_carry: Number(document.getElementById("fySetOverflowCarry").value),
      carry_in_base: Number(document.getElementById("fySetCarryInBase").value),
      capped_pct_full: Number(document.getElementById("fySetCappedPctFull").value),
      reference_note: document.getElementById("fySetReferenceNote").value,
      job_group_salary_ranges_json: JSON.stringify(ranges),
    };
    await api("/api/settings/fiscal-year", "POST", { fiscal_year: fy, values });
    toast(`บันทึกการตั้งค่าปี ${fy} ทั้งหมดแล้ว`);
    await loadFySettings();
    await loadJobGroupOptions();
    await loadKnownFiscalYears();
  }

  async function applyFyDefaults() {
    const rawFy = document.getElementById("fySettingsYear").value.trim();
    if (!rawFy) return toast("กรุณาระบุปีงบประมาณก่อน", true);
    const fy = Number(rawFy);
    if (!Number.isInteger(fy) || fy < 2500 || fy > 3000) return toast("ปีงบประมาณต้องเป็น พ.ศ. 2500-3000", true);
    const data = await api(`/api/settings/fiscal-year/${fy}`);
    setFyFormValues(data.defaults);
    document.getElementById("fySettingsForm").classList.remove("hidden");
    setFyDirty(true);
    document.getElementById("fySettingsStatus").innerHTML = `<strong>ใช้ค่าเริ่มต้นของระบบกับปี ${fy} แล้ว</strong><br>ค่ามาตรฐานที่ถูกต้องถูกใส่ให้ครบแล้ว และ <strong>ยังไม่บันทึก</strong> จนกว่าจะกด “บันทึกการตั้งค่าปีนี้ทั้งหมด”`;
  }

  async function deleteFyYear() {
    const rawFy = document.getElementById("fySettingsYear").value.trim();
    if (!rawFy) return toast("กรุณาระบุปีงบประมาณก่อน", true);
    const fy = Number(rawFy);
    if (!Number.isInteger(fy) || fy < 2500 || fy > 3000) return toast("ปีงบประมาณต้องเป็น พ.ศ. 2500-3000", true);
    const exists = knownFiscalYears.some((x) => Number(x.fiscal_year) === fy);
    if (!exists) return toast(`ไม่พบปี ${fy} ในระบบ`, true);
    const ok = confirm(
      `ลบปีงบประมาณ ${fy} ใช่หรือไม่?\n\n` +
      `ระบบจะลบข้อมูลของปีนี้ทั้งหมด ได้แก่ รายชื่อที่ผูกกับปีนี้ คะแนน ผลคำนวณ การตั้งค่าปีนี้ และประวัติการบันทึกผล\n` +
      `ข้อมูลของปีอื่นจะไม่ถูกลบ\n\n` +
      `การลบไม่สามารถย้อนกลับได้`
    );
    if (!ok) return;
    const data = await api(`/api/settings/fiscal-year/${fy}`, "DELETE");
    toast(`ลบปี ${fy} แล้ว — ลบข้อมูลปีนี้ ${data.memberships_deleted || 0} รายการ`);
    document.getElementById("fySettingsYear").value = "";
    clearFyForm();
    setFyDirty(false);
    document.getElementById("fySettingsForm").classList.add("hidden");
    document.getElementById("fySettingsStatus").textContent = `ลบปี ${fy} ออกจากระบบแล้ว`;
    document.getElementById("fySnapshotBox").innerHTML = "";
    await loadKnownFiscalYears();
    if (Number(activeFiscalYear) === fy) {
      setActiveFiscalYear("", { persist: true });
    }
  }

  // ================= นำเข้าจาก Excel (preview -> ยืนยัน mapping -> นำเข้าจริง) =================
  let importPreviewData = null;

  function initImportTab() {
    document.getElementById("importConfirmBtn").addEventListener("click", withButtonLoading(
      document.getElementById("importConfirmBtn"), "กำลังนำเข้า...", runImportConfirm));
    document.getElementById("viewFullImportDataBtn").addEventListener("click", openFullImportDataModal);
    document.getElementById("closeImportFullDataBtn").addEventListener("click", closeFullImportDataModal);
    document.getElementById("importFullDataModal").addEventListener("click", (e) => {
      if (e.target.id === "importFullDataModal") closeFullImportDataModal();
    });
    document.getElementById("importSheetSelect").addEventListener("change", (e) => {
      runImportPreview(e.target.value);
    });
    initDropZone();
  }

  function initDropZone() {
    const zone = document.getElementById("dropZone");
    const fileInput = document.getElementById("importFileInput");

    const showSelectedFile = (file) => {
      zone.classList.add("has-file");
      document.getElementById("dropZoneContent").innerHTML = `
        <div class="drop-zone-icon">✅</div>
        <div class="drop-zone-text"><strong>${escapeHtml(file.name)}</strong></div>
        <div class="drop-zone-sub">${(file.size / 1024).toFixed(0)} KB — กำลังอ่านไฟล์...</div>`;
      // เลือกไฟล์ปุ๊บ อ่านทันทีเลย ไม่ต้องกดปุ่มซ้ำ
      runImportPreview();
    };

    // คลิกที่กล่อง = เปิด file browser ปกติ (input ซ่อนอยู่แต่ยังใช้ mechanism เดิม)
    zone.addEventListener("click", () => fileInput.click());

    fileInput.addEventListener("change", () => {
      if (fileInput.files.length) showSelectedFile(fileInput.files[0]);
    });

    ["dragenter", "dragover"].forEach((evt) => {
      zone.addEventListener(evt, (e) => {
        e.preventDefault();
        e.stopPropagation();
        zone.classList.add("drag-over");
      });
    });
    ["dragleave", "dragend"].forEach((evt) => {
      zone.addEventListener(evt, (e) => {
        e.preventDefault();
        e.stopPropagation();
        zone.classList.remove("drag-over");
      });
    });
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      e.stopPropagation();
      zone.classList.remove("drag-over");
      const files = e.dataTransfer.files;
      if (!files.length) return;
      const file = files[0];
      if (!file.name.toLowerCase().endsWith(".xlsx")) {
        toast("รองรับเฉพาะไฟล์ .xlsx เท่านั้น", true);
        return;
      }
      // ใส่ไฟล์ที่ลากมาเข้า input ตัวจริง ผ่าน DataTransfer เพื่อให้ fileInput.files ใช้งานได้ปกติ
      // เหมือนเลือกผ่านปุ่ม browse (โค้ดส่วนอื่นทั้งหมดอ้างอิง fileInput.files อยู่แล้ว ไม่ต้องแก้ที่อื่น)
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
      showSelectedFile(file);
    });
  }

  async function runImportPreview(sheetName) {
    const fileInput = document.getElementById("importFileInput");
    const resultBox = document.getElementById("importResult");
    const mappingSection = document.getElementById("importMappingSection");
    const zoneSub = document.querySelector("#dropZoneContent .drop-zone-sub");
    if (!fileInput.files.length) {
      toast("กรุณาเลือกไฟล์ Excel ก่อน", true);
      return;
    }
    resultBox.innerHTML = "";
    mappingSection.classList.add("hidden");

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    if (sheetName) formData.append("sheet_name", sheetName);
    try {
      const res = await fetch("/api/import/preview", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) {
        resultBox.innerHTML = `<div class="import-summary has-error">อ่านไฟล์ไม่สำเร็จ: ${escapeHtml(data.detail || "ไม่ทราบสาเหตุ")}</div>`;
        if (zoneSub) zoneSub.textContent = "อ่านไฟล์ไม่สำเร็จ — คลิกหรือวางไฟล์ใหม่เพื่อลองอีกครั้ง";
        return;
      }
      importPreviewData = data;
      renderImportMapping(data);
      mappingSection.classList.remove("hidden");
      const actualRowCount = data.row_count ?? (data.full_preview_rows || []).length;
      const importableCount = (data.preview_rows || []).length ? (data.importable_row_count ?? actualRowCount) : (data.importable_row_count ?? 0);
      const otherCount = data.other_nonblank_row_count ?? Math.max(0, actualRowCount - importableCount);
      if (zoneSub) zoneSub.textContent = `พบข้อมูลจริง ${actualRowCount} แถว จากชีท "${data.sheet_used}" — ไม่รวมแถวว่าง`;
      const fullCountLabel = document.getElementById("fullImportRowCountLabel");
      if (fullCountLabel) fullCountLabel.textContent = `(${actualRowCount} แถว)`;
      const countHint = document.getElementById("importPreviewCountHint");
      if (countHint) countHint.textContent = `ระบบอ่านเป็นรายการพนักงานได้ ${importableCount} รายการ${otherCount ? ` • ข้อมูลอื่น ${otherCount} แถว (ไม่ได้นำเข้า)` : ""}`;
      if (data.warnings.length) {
        resultBox.innerHTML = `<div class="import-summary">${data.warnings.map((w) => `<div class="${w.startsWith("ℹ️") ? "info-line" : "warn-line"}">${escapeHtml(w)}</div>`).join("")}</div>`;
      }
    } catch (e) {
      resultBox.innerHTML = `<div class="import-summary has-error">เกิดข้อผิดพลาด: ${escapeHtml(e.message)}</div>`;
      if (zoneSub) zoneSub.textContent = "เกิดข้อผิดพลาด — คลิกหรือวางไฟล์ใหม่เพื่อลองอีกครั้ง";
    }
  }

  function renderImportMapping(data) {
    const yearInput = document.getElementById("importFiscalYear");
    const eraSelect = document.getElementById("importFiscalYearEra");
    const yearHint = document.getElementById("importFiscalYearHint");
    if (yearInput && eraSelect) {
      const sy = data.sheet_year || {};
      if (sy.source_year && sy.calendar) {
        yearInput.value = String(sy.source_year);
        eraSelect.value = sy.calendar;
        yearHint.textContent = sy.confidence === "explicit"
          ? `อ่านปีจากชื่อชีท "${data.sheet_used}" ได้: ${sy.source_year} (${sy.calendar === "BE" ? "พ.ศ." : "ค.ศ."}) → ใช้ปีงบประมาณ พ.ศ. ${sy.fiscal_year_be}`
          : `พบปี ${sy.source_year} จากชื่อชีท → ตรวจสอบรูปแบบปี ${sy.calendar === "BE" ? "พ.ศ." : "ค.ศ."} ก่อนยืนยันนำเข้า`;
      } else if (sy.confidence === "ambiguous") {
        yearInput.value = "";
        eraSelect.value = "";
        const candidates = (sy.candidates || []).map(x => `${x.source_year} ${x.calendar === "BE" ? "พ.ศ." : "ค.ศ."}`).join(", ");
        yearHint.textContent = `ชื่อชีทมีหลายปี (${candidates}) ระบบจึงไม่เดาให้ — กรุณาระบุปีและ พ.ศ./ค.ศ. เอง`;
      } else {
        // v1.38.17: เดิมถ้าชื่อชีทไม่มีปีเลย ปล่อยช่องว่างไว้เฉยๆ ให้ผู้ใช้พิมพ์เอง — เปลี่ยนเป็นเดา
        // "ปีถัดไปจากปีล่าสุดที่มีข้อมูลอยู่แล้วในระบบ" ให้อัตโนมัติแทน (เดากรณีทั่วไปที่สุด: ไฟล์ใหม่
        // มักเป็นข้อมูลปีถัดไปที่ยังไม่เคยนำเข้า) ถ้าเดาผิดผู้ใช้แก้เลขปีเองในช่องนี้ได้ตามปกติอยู่แล้ว
        // — ถ้าระบบยังไม่มีปีไหนเลย (ใช้งานครั้งแรก) ใช้ปี พ.ศ. ปัจจุบันแทน กันช่องว่างเปล่าไปเลย
        const latestKnownYear = knownFiscalYears.length
          ? Math.max(...knownFiscalYears.map((x) => Number(x.fiscal_year)))
          : null;
        const guessedYear = latestKnownYear ? latestKnownYear + 1 : new Date().getFullYear() + 543;
        yearInput.value = String(guessedYear);
        eraSelect.value = "BE";
        yearHint.textContent = latestKnownYear
          ? `ไม่พบปีในชื่อชีท "${data.sheet_used}" — เดาเป็นปีถัดไปจากปีล่าสุดที่มีข้อมูลอยู่แล้ว (${latestKnownYear}) ให้เป็น พ.ศ. ${guessedYear} หากไม่ถูกต้องแก้เลขปีได้เลย`
          : `ไม่พบปีในชื่อชีท "${data.sheet_used}" — เดาเป็น พ.ศ. ${guessedYear} (ปีปัจจุบัน) หากไม่ถูกต้องแก้เลขปีได้เลย`;
      }
    }

    const replaceHint = document.getElementById("importReplaceHint");
    if (replaceHint) {
      const fyExists = !!data.fiscal_year_exists;
      replaceHint.classList.toggle("hidden", !fyExists);
      replaceHint.textContent = fyExists
        ? `⚠️ ปีงบประมาณ ${data.sheet_year?.fiscal_year_be || ""} มีข้อมูลอยู่แล้ว การนำเข้าครั้งนี้จะ “แทนที่ข้อมูลของปีนี้” ทั้งรายชื่อ/คะแนน/ผลคำนวณเดิมที่ผูกกับปีนี้ โดยไม่ลบข้อมูลของปีอื่น และไม่ลบการตั้งค่าของปีนี้`
        : "";
    }

    const sheetRow = document.getElementById("importSheetRow");
    const sheetSelect = document.getElementById("importSheetSelect");
    if (data.available_sheets && data.available_sheets.length > 1) {
      sheetSelect.innerHTML = data.available_sheets
        .map((s) => `<option value="${escapeHtml(s)}" ${s === data.sheet_used ? "selected" : ""}>${escapeHtml(s)}</option>`)
        .join("");
      sheetRow.classList.remove("hidden");
    } else {
      sheetRow.classList.add("hidden");
    }

    const tbody = document.getElementById("importMappingBody");
    tbody.innerHTML = "";
    const allFields = [...data.core_fields, ...data.optional_fields];
    allFields.forEach((field) => {
      const label = data.field_labels[field] || field;
      const isCore = data.core_fields.includes(field);
      const selectedIdx = data.auto_mapped[field];
      const options = ['<option value="">— ไม่มี / ไม่นำเข้า —</option>']
        .concat(data.headers.map((h) => {
          const sel = h.index === selectedIdx ? "selected" : "";
          return `<option value="${h.index}" ${sel}>คอลัมน์ ${h.index + 1}: ${escapeHtml(h.text)}</option>`;
        }));
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="left">${escapeHtml(label)}${isCore ? ' <strong style="color:#b91c1c">*</strong>' : ""}</td>
        <td><select class="mapping-select" data-field="${field}">${options.join("")}</select></td>`;
      tbody.appendChild(tr);
    });

    const previewHeadRow = document.getElementById("importPreviewHeadRow");
    const previewHeaders = data.preview_headers || data.headers || [];
    previewHeadRow.innerHTML = previewHeaders
      .map((h) => `<th class="left">${escapeHtml(h.text || "(ไม่มีชื่อ)")}</th>`)
      .join("");

    const previewBody = document.getElementById("importPreviewBody");
    previewBody.innerHTML = "";
    (data.preview_rows || []).forEach((row) => {
      const tr = document.createElement("tr");
      tr.innerHTML = row.map((cell) => `<td class="left">${escapeHtml(cell === null || cell === undefined ? "" : cell)}</td>`).join("");
      previewBody.appendChild(tr);
    });
  }

  function openFullImportDataModal() {
    if (!importPreviewData) return;
    const modal = document.getElementById("importFullDataModal");
    const head = document.getElementById("importFullDataHeadRow");
    const body = document.getElementById("importFullDataBody");
    const subtitle = document.getElementById("importFullDataSubtitle");
    const rows = importPreviewData.full_preview_rows || [];
    head.innerHTML = (importPreviewData.headers || []).map((h) =>
      `<th class="left">${escapeHtml(h.text || "(ไม่มีชื่อ)")}</th>`
    ).join("");
    body.innerHTML = rows.map((row) => {
      const tr = document.createElement("tr");
      tr.innerHTML = row.map((cell) => `<td class="left">${escapeHtml(cell === null || cell === undefined ? "" : cell)}</td>`).join("");
      return tr.outerHTML;
    }).join("");
    subtitle.textContent = `ชีท "${importPreviewData.sheet_used}" — แสดงเฉพาะ ${rows.length} แถวที่มีข้อมูลจริง (ไม่แสดงแถวว่างจาก Excel)`;
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
  }

  function closeFullImportDataModal() {
    document.getElementById("importFullDataModal").classList.add("hidden");
    document.body.classList.remove("modal-open");
  }

  async function runImportConfirm() {
    const fileInput = document.getElementById("importFileInput");
    const resultBox = document.getElementById("importResult");
    if (!importPreviewData || !fileInput.files.length) {
      toast("กรุณาอ่านไฟล์ก่อน", true);
      return;
    }
    const columnMap = {};
    document.querySelectorAll("#importMappingBody select").forEach((sel) => {
      if (sel.value !== "") columnMap[sel.dataset.field] = Number(sel.value);
    });
    if (!("full_name" in columnMap)) {
      toast("ต้องเลือกคอลัมน์ \"ชื่อ-สกุล\" อย่างน้อย", true);
      return;
    }

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    formData.append("header_row_index", importPreviewData.header_row_index);
    formData.append("column_map", JSON.stringify(columnMap));
    formData.append("sheet_name", importPreviewData.sheet_used);
    const fyRaw = document.getElementById("importFiscalYear").value.trim();
    const fyEra = document.getElementById("importFiscalYearEra").value;
    if (fyRaw) {
      if (!fyEra) {
        toast("กรุณาระบุว่าปีในไฟล์เป็น พ.ศ. หรือ ค.ศ.", true);
        return;
      }
      const fyNum = Number(fyRaw);
      const valid = fyEra === "BE" ? Number.isInteger(fyNum) && fyNum >= 2400 && fyNum <= 3000
        : Number.isInteger(fyNum) && fyNum >= 1900 && fyNum <= 2200;
      if (!valid) {
        toast(fyEra === "BE" ? "ปี พ.ศ. ต้องอยู่ในช่วง 2400-3000" : "ปี ค.ศ. ต้องอยู่ในช่วง 1900-2200", true);
        return;
      }
      formData.append("fiscal_year", fyRaw);
      formData.append("fiscal_year_era", fyEra);

      const targetFy = fyEra === "BE" ? fyNum : fyNum + 543;
      const alreadyExists = (targetFy === importPreviewData?.sheet_year?.fiscal_year_be
        ? !!importPreviewData?.fiscal_year_exists
        : false) || knownFiscalYears.some((x) => Number(x.fiscal_year) === targetFy);
      // ถ้าเลือกปีเองที่ไม่ใช่ปีจากชื่อชีท ให้ถาม backend ในขั้นนำเข้าแทน แต่กรณีที่รู้แน่จาก preview
      // ให้เตือนก่อนทันทีเพื่อไม่ให้ผู้ใช้กดโดยไม่รู้ว่าจะเป็น Replace
      if (alreadyExists) {
        const ok = confirm(
          `ปีงบประมาณ ${targetFy} มีข้อมูลอยู่แล้ว\n\n` +
          `การนำเข้าไฟล์นี้จะ “แทนที่ข้อมูลของปี ${targetFy}”\n` +
          `• รายชื่อ/สมาชิกของปีเดิมจะถูกแทนที่\n` +
          `• คะแนนและผลคำนวณของปีเดิมจะถูกล้าง\n` +
          `• ข้อมูลของปีอื่นยังอยู่\n` +
          `• ระบบจะสำรองข้อมูลเดิมไว้ให้ก่อน\n` +
          `• การตั้งค่าของปี ${targetFy} จะยังคงอยู่\n\n` +
          `ต้องการดำเนินการต่อหรือไม่?`
        );
        if (!ok) return;
      }
    }

    resultBox.innerHTML = '<div class="import-summary">กำลังนำเข้า...</div>';
    try {
      const policy = await askMismatchPolicy(formData);
      if (policy === null) { resultBox.innerHTML = ""; return; }
      formData.append("carry_policy", policy.carry);
      formData.append("salary_policy", policy.salary);
      const res = await fetch("/api/import/excel", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        resultBox.innerHTML = `<div class="import-summary has-error">นำเข้าไม่สำเร็จ: ${escapeHtml(data.message || data.detail || "ไม่ทราบสาเหตุ")}</div>`;
        return;
      }
      const hasIssues = data.skipped_rows.length > 0 || data.warnings.length > 0;
      const backupHtml = data.backup_file
        ? `<div class="hint">สำรองข้อมูลก่อนแทนที่ไว้ที่ ${escapeHtml(data.backup_file)} (กู้คืนได้ที่แท็บตั้งค่า → ที่เก็บข้อมูล)</div>` : "";
      const skippedHtml = data.skipped_rows.length
        ? `<div class="warn-line">ข้ามไป ${data.skipped_rows.length} คน: ${data.skipped_rows.map((s) => `${escapeHtml(s.full_name)} (${s.reasons.join(", ")})`).join("; ")}</div>`
        : "";
      // ข้อความที่ขึ้นต้นด้วย "ℹ️" คือระบบจัดการให้เรียบร้อยแล้ว (เช่น ขยับเลขซ้ำให้อัตโนมัติ) ไม่ใช่ปัญหา
      // ที่ต้องแก้ก่อนถึงจะใช้ได้ — ใช้สไตล์กลางๆ (info) แยกจาก warn-line สีเหลืองที่สื่อว่า "ต้องดู/ตัดสินใจ"
      // กันดูเหมือนโปรแกรมมีปัญหาทั้งที่จริงๆ นำเข้าสำเร็จแล้วปกติ
      const warnHtml = data.warnings.length
        ? `<ul>${data.warnings.map((w) => `<li class="${w.startsWith("ℹ️") ? "info-line" : "warn-line"}">${escapeHtml(w)}</li>`).join("")}</ul>`
        : "";
      const summaryText = `อ่านจากชีท "${escapeHtml(data.sheet_used)}" —
          ${data.replace_mode ? `แทนที่ข้อมูลเดิมของปี ${data.fiscal_year} แล้ว, ` : ""}
          สร้างพนักงานใหม่ ${data.employees_created} คน, อัปเดตข้อมูลเดิม ${data.employees_updated} คน,
          สร้างหน่วยงานใหม่ ${data.departments_created} หน่วยงาน${data.fiscal_year ? `, นำเข้าคะแนนปี ${data.fiscal_year} (พ.ศ.) ให้ ${data.scores_imported} คน` : ""}${data.settings_initialized ? ` — ตั้งค่าปี ${data.fiscal_year} ด้วยค่ามาตรฐานของระบบให้แล้ว` : ""}${data.departments_created > 0 ? `<br><span class="hint">หน่วยงานใหม่เรียงตามลำดับที่เจอครั้งแรกในไฟล์ (ไม่ใช่ตามตัวอักษร) — ปรับลำดับเพิ่มเติมได้ที่แท็บ "หน่วยงาน"</span>` : ""}`;

      document.getElementById("importFileInput").value = "";
      document.getElementById("dropZone").classList.remove("has-file");
      document.getElementById("dropZoneContent").innerHTML = `
        <div class="drop-zone-icon"><svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z'/><path d='M14 2v6h6'/></svg></div>
        <div class="drop-zone-text"><strong>ลากไฟล์ Excel มาวางที่นี่</strong> หรือคลิกเพื่อเลือกไฟล์</div>
        <div class="drop-zone-sub">รองรับเฉพาะ .xlsx</div>`;
      document.getElementById("importMappingSection").classList.add("hidden");
      importPreviewData = null;
      await loadDepartments();
      await loadDeptOptions();
      await loadEmployees();
      await loadKnownFiscalYears();
      if (data.fiscal_year) setActiveFiscalYear(data.fiscal_year, { persist: true });

      // ไม่ว่าจะมี warning หรือไม่ ก็พาไปหน้าพนักงานให้ทันทีเหมือนกัน — ไม่ค้างอยู่หน้านำเข้าให้ต้องกด
      // ปุ่มไปต่อเองอีกแล้ว รายละเอียด/คำเตือนยังคงเขียนไว้ใน resultBox ที่แท็บนำเข้าเหมือนเดิมด้วย
      // (เผื่อย้อนกลับมาดูซ้ำทีหลัง) — ส่วนที่แท็บพนักงาน ใช้ "จุดสี" เป็นตัวบอกแทนการค้างเนื้อหาเต็ม
      // กดจุดสีแล้ว "กางดูรายละเอียดในหน้าเดิมนี้เลย" ไม่ต้องสลับแท็บไปมาให้เสียเวลา/งง
      const detailHtml = hasIssues ? `${summaryText}${skippedHtml}${warnHtml}` : "";
      resultBox.innerHTML = hasIssues || backupHtml ? `<div class="import-summary">${detailHtml || summaryText}${backupHtml}</div>` : "";
      const hasRealWarning = data.skipped_rows.length > 0 || data.warnings.some((w) => !w.startsWith("ℹ️"));
      const issueNote = hasIssues ? " แต่มีรายการที่ควรตรวจสอบเพิ่มเติม (ดูได้ที่ป้ายด้านล่างนี้)" : "";
      toast(`นำเข้าสำเร็จ${data.fiscal_year ? ` — ปี ${data.fiscal_year} (พ.ศ.) ถูกตั้งเป็นปีงบประมาณปัจจุบันแล้ว` : ""}${data.replace_mode ? ` — แทนที่ข้อมูลเดิมของปีนี้แล้ว (สำรองของเดิมไว้ให้)` : ""}: เพิ่ม ${data.employees_created} คน, อัปเดต ${data.employees_updated} คน${issueNote} — ไปหน้าพนักงานให้แล้ว`);
      setImportNoticeBadge(hasIssues, hasRealWarning, detailHtml);
      document.querySelector('.tab-btn[data-tab="tab-emp"]').click();
    } catch (e) {
      resultBox.innerHTML = `<div class="import-summary has-error">เกิดข้อผิดพลาด: ${escapeHtml(e.message)}</div>`;
    }
  }



  // ---------- [v1.45.5] ยอดสะสมไม่ตรง / [v1.45.7] เงินเดือนไม่ตรง: ถามตอนกดนำเข้า เฉพาะเมื่อไม่ตรงจริง ----------
  /** คืน { carry: "system"|"file", salary: "system"|"file" } หรือ null (ยกเลิก) */
  async function askMismatchPolicy(formData) {
    let carry = [], salary = [];
    try {
      const res = await fetch("/api/import/carry-check", { method: "POST", body: formData });
      if (res.ok) {
        const d = await res.json();
        carry = d.mismatches || [];
        salary = d.salary_mismatches || [];
      }
    } catch (e) { /* ตรวจไม่ได้ -> ใช้ค่าในระบบเป็นค่าปลอดภัย */ }
    if (!carry.length && !salary.length) return { carry: "system", salary: "system" };
    const modal = document.getElementById("carryMismatchModal");
    const rowsHtml = (list) => list.map((m) =>
      `<tr><td>${escapeHtml(m.full_name)}</td><td class="num">${fmtMoney(m.file)}</td><td class="num">${fmtMoney(m.system)}</td></tr>`).join("");
    document.getElementById("salaryMismatchSection").classList.toggle("hidden", !salary.length);
    document.getElementById("salaryMismatchLead").textContent =
      `มี ${salary.length} คนที่ค่าตอบแทนในไฟล์ต่างจากเงินเดือนหลังเลื่อนของปีก่อนที่บันทึกไว้ จะใช้ค่าไหนเป็นเงินเดือนก่อนเลื่อนของปีนี้`;
    document.getElementById("salaryMismatchBody").innerHTML = rowsHtml(salary);
    document.getElementById("carryMismatchSection").classList.toggle("hidden", !carry.length);
    document.getElementById("carryMismatchLead").textContent =
      `มี ${carry.length} คนที่ยอดสะสมยกมาในไฟล์ต่างจากยอดที่ระบบคิดไว้ จะใช้ค่าไหน`;
    document.getElementById("carryMismatchBody").innerHTML = rowsHtml(carry);
    modal.querySelector('input[name="carryChoice"][value="system"]').checked = true;
    modal.querySelector('input[name="salaryChoice"][value="system"]').checked = true;
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
    const ok = document.getElementById("carryMismatchOk");
    const cancel = document.getElementById("carryMismatchCancel");
    ok.focus();
    return new Promise((resolve) => {
      const done = (val) => {
        modal.classList.add("hidden");
        document.body.classList.remove("modal-open");
        ok.removeEventListener("click", onOk); cancel.removeEventListener("click", onCancel);
        document.removeEventListener("keydown", onKey);
        resolve(val);
      };
      const onOk = () => done({
        carry: modal.querySelector('input[name="carryChoice"]:checked').value,
        salary: modal.querySelector('input[name="salaryChoice"]:checked').value,
      });
      const onCancel = () => done(null);
      const onKey = (ev) => { if (ev.key === "Escape") onCancel(); };
      ok.addEventListener("click", onOk); cancel.addEventListener("click", onCancel);
      document.addEventListener("keydown", onKey);
    });
  }

  // ---------- misc ----------
  function escapeHtml(str) {
    return String(str ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function initCalcSidebarToggle() {
    const sidebar = document.getElementById("calcSidebar");
    const btn = document.getElementById("calcSidebarToggleBtn");
    const icon = document.getElementById("calcSidebarToggleIcon");
    if (!sidebar || !btn) return;
    const STORAGE_KEY = "calcSidebarCollapsed";

    const pinBtn = document.getElementById("calcSidebarPinBtn");
    let hideTimer = null;

    // [v1.45.0] ไม่ปักหมุด: ซ่อนเหลือแถบแคบ ๆ เอาเมาส์ชี้ (หรือ Tab เข้า) แล้วเปิดลอยทับเนื้อหาชั่วคราว
    function peek(on) {
      clearTimeout(hideTimer);
      if (!sidebar.classList.contains("collapsed")) return;
      if (on) {
        // วางให้ขอบบนตรงกับแถบเปิด (ไม่โผล่ไปทับแถบแท็บ/ส่วนหัวด้านบน)
        const top = Math.max(8, btn.getBoundingClientRect().top);
        sidebar.style.setProperty("--peek-top", `${top}px`);
        sidebar.classList.add("peek");
      }
      else hideTimer = setTimeout(() => {
        // ยังโฟกัสช่องในแผงอยู่ (เช่นกำลังเลือก dropdown) -> อย่าเพิ่งปิด
        const ae = document.activeElement;
        const editing = sidebar.contains(ae) && ae.matches("input:not([type=checkbox]):not([type=radio]), textarea")
          && !sidebar.matches(":hover");
        if (!editing) sidebar.classList.remove("peek");
      }, 350);
    }

    function apply(collapsed) {
      sidebar.classList.toggle("collapsed", collapsed);
      if (!collapsed) sidebar.classList.remove("peek");
      btn.setAttribute("aria-expanded", String(!collapsed));
      btn.title = collapsed ? "เอาเมาส์ชี้เพื่อเปิดกล่องคำนวณ · คลิกเพื่อปักหมุดค้างไว้" : "ซ่อนกล่องคำนวณ";
      if (icon) icon.textContent = collapsed ? "›" : "‹";
      if (pinBtn) {
        pinBtn.setAttribute("aria-pressed", String(!collapsed));
        pinBtn.classList.toggle("is-pinned", !collapsed);
        pinBtn.title = collapsed ? "ปักหมุดให้แสดงค้างไว้" : "เลิกปักหมุด (ซ่อนไว้ เอาเมาส์ชี้แถบซ้ายเพื่อเปิด)";
      }
    }

    [btn, sidebar].forEach((el) => {
      el.addEventListener("mouseenter", () => peek(true));
      el.addEventListener("mouseleave", () => peek(false));
    });
    sidebar.addEventListener("focusin", () => peek(true));
    // [v1.45.2] หัวกล่อง (มีปุ่มหมุด) sticky อยู่บนสุด — ใส่เงาเมื่อเนื้อหาเลื่อนลอดใต้หัว
    const head = sidebar.querySelector(".calc-sidebar-head");
    sidebar.addEventListener("scroll", () => head?.classList.toggle("is-stuck", sidebar.scrollTop > 4), { passive: true });
    sidebar.addEventListener("focusout", () => peek(false));
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && sidebar.classList.contains("peek")) { sidebar.classList.remove("peek"); btn.focus(); }
    });
    pinBtn?.addEventListener("click", () => {
      collapsed = !sidebar.classList.contains("collapsed");
      apply(collapsed);
      pinBtn.blur();
      try { localStorage.setItem(STORAGE_KEY, collapsed ? "1" : "0"); } catch (e) { /* ignore */ }
    });

    let collapsed = false;
    try { collapsed = localStorage.getItem(STORAGE_KEY) === "1"; } catch (e) { /* ไม่มี localStorage ก็ไม่เป็นไร */ }
    apply(collapsed);

    btn.addEventListener("click", () => {
      collapsed = !sidebar.classList.contains("collapsed");
      apply(collapsed);
      try { localStorage.setItem(STORAGE_KEY, collapsed ? "1" : "0"); } catch (e) { /* ignore */ }
    });
  }


  // ---------- [v1.45.1] จำตัวเลือกการคำนวณที่ใช้ล่าสุด (เก็บในเครื่องนี้) ----------
  // ไม่รวม "ขั้นลดหลั่น" และตัวเลือกยอดสะสม เพราะสองอย่างนั้นเป็นค่าของปีงบ บันทึกในระบบอยู่แล้ว
  const CALC_PREF_KEY = "calcPrefs.v1";
  const CALC_PREF_FIELDS = ["calcMethod", "calcDecimalPlaces", "customTopPct", "customShape",
    "customFloorRatio", "customTopupMode"];
  let calcPrefDefaults = null;

  function readCalcPrefs() {
    try { return JSON.parse(localStorage.getItem(CALC_PREF_KEY) || "{}") || {}; } catch (e) { return {}; }
  }

  function saveCalcPrefs() {
    const prefs = {};
    CALC_PREF_FIELDS.forEach((id) => {
      const el = document.getElementById(id);
      if (el) prefs[id] = el.value;
    });
    try { localStorage.setItem(CALC_PREF_KEY, JSON.stringify(prefs)); } catch (e) { /* ไม่มีที่เก็บก็ไม่เป็นไร */ }
  }

  function applyCalcPrefs(prefs) {
    CALC_PREF_FIELDS.forEach((id) => {
      const el = document.getElementById(id);
      if (!el || !(id in prefs)) return;
      // select: ใช้ค่าเดิมเฉพาะถ้ายังมีตัวเลือกนั้นอยู่ (กันเวอร์ชันใหม่เปลี่ยนชื่อวิธีแล้วค้างค่าแปลก ๆ)
      if (el.tagName === "SELECT" && ![...el.options].some((o) => o.value === prefs[id])) return;
      el.value = prefs[id];
    });
  }

  function initCalcPrefs() {
    calcPrefDefaults = {};
    CALC_PREF_FIELDS.forEach((id) => {
      const el = document.getElementById(id);
      if (el) calcPrefDefaults[id] = el.value;
    });
    applyCalcPrefs(readCalcPrefs());
    CALC_PREF_FIELDS.forEach((id) => {
      const el = document.getElementById(id);
      el?.addEventListener("change", saveCalcPrefs);
      if (el && el.tagName === "INPUT") el.addEventListener("input", saveCalcPrefs);
    });
    document.getElementById("calcPrefsResetBtn")?.addEventListener("click", () => {
      applyCalcPrefs(calcPrefDefaults);
      try { localStorage.removeItem(CALC_PREF_KEY); } catch (e) { /* ignore */ }
      const method = document.getElementById("calcMethod");
      method?.dispatchEvent(new Event("change"));
      syncMethodCards(method?.value);
      ["calcDecimalPlaces", "customShape", "customTopupMode"].forEach((id) =>
        document.getElementById(id)?.dispatchEvent(new Event("change")));
      try { localStorage.removeItem(CALC_PREF_KEY); } catch (e) { /* change ด้านบนบันทึกซ้ำ ลบอีกที */ }
      toast("คืนค่าตัวเลือกการคำนวณเป็นค่าเริ่มต้นแล้ว");
    });
  }

  // ---------- [v1.47.0] อัปเดตโปรแกรมจาก GitHub (ปุ่มข้างเลขเวอร์ชัน) ----------
  // ตรวจเงียบ ๆ ตอนเปิดโปรแกรม: มีเวอร์ชันใหม่ -> ปุ่มสีเขียว "อัปเดตเป็น vX" · ไม่มี -> ปุ่ม "ตรวจอัปเดต"
  // โฟลเดอร์ที่ไม่ใช่ git clone / ไม่มี git -> ซ่อนปุ่ม
  let updateInfo = null;

  async function checkForUpdate(manual = false) {
    const btn = document.getElementById("updateBtn");
    if (!btn) return;
    if (manual) { btn.disabled = true; btn.textContent = "กำลังตรวจ…"; }
    try {
      updateInfo = await api("/api/update/check");
    } catch (e) {
      updateInfo = { available: true, error: e.message };
    }
    btn.disabled = false;
    if (!updateInfo.available) { btn.classList.add("hidden"); return; }
    btn.classList.remove("hidden");
    if (updateInfo.update_available) {
      btn.classList.add("has-update");
      btn.textContent = `อัปเดตเป็น ${updateInfo.latest_version || "เวอร์ชันใหม่"}`;
    } else {
      btn.classList.remove("has-update");
      btn.textContent = "ตรวจอัปเดต";
      if (manual) toast(updateInfo.error ? `ตรวจอัปเดตไม่ได้: ${updateInfo.error}` : "เป็นเวอร์ชันล่าสุดแล้ว", !!updateInfo.error);
    }
  }

  async function applyUpdate() {
    const info = updateInfo || {};
    const changes = (info.changes || []).slice(0, 10).map((c) => `• ${c}`).join("\n");
    const warnLocal = (info.local_changes || []).length
      ? `\n\n⚠ มีไฟล์ที่แก้เองในเครื่อง ${info.local_changes.length} ไฟล์ — อาจอัปเดตไม่ได้` : "";
    if (!confirm(`อัปเดต ${info.current_version || ""} → ${info.latest_version || "เวอร์ชันใหม่"}\n\n${changes}${warnLocal}\n\n`
      + "โปรแกรมจะเปิดใหม่เอง ผลคำนวณที่ยังไม่ได้กด \"บันทึกผล\" จะหายไป · ข้อมูลที่บันทึกแล้วไม่หาย\n\nอัปเดตเลยไหม?")) return;
    const overlay = document.getElementById("updateOverlay");
    const text = document.getElementById("updateOverlayText");
    overlay.classList.remove("hidden");
    text.textContent = "กำลังดาวน์โหลดเวอร์ชันใหม่…";
    let res;
    try {
      res = await api("/api/update/apply", "POST", {});
    } catch (e) {
      overlay.classList.add("hidden");
      return toast("อัปเดตไม่สำเร็จ: " + e.message, true);
    }
    if (!res.restarting) {
      overlay.classList.add("hidden");
      return toast("เป็นเวอร์ชันล่าสุดแล้ว");
    }
    text.textContent = `อัปเดตเป็น ${res.version} แล้ว — กำลังเปิดโปรแกรมใหม่…`;
    // รอให้ตัวใหม่ขึ้น (เลขเวอร์ชันเปลี่ยน) แล้วรีโหลดหน้า
    const started = Date.now();
    const poll = async () => {
      try {
        const v = await fetch("/api/version", { cache: "no-store" }).then((r) => r.json());
        if (v.version === res.version) return location.reload();
      } catch (e) { /* ตัวเก่าปิดไปแล้ว ตัวใหม่ยังไม่ขึ้น */ }
      if (Date.now() - started > 60000) {
        text.textContent = "เปิดโปรแกรมใหม่ไม่ทันเวลา — ปิดหน้านี้แล้วเปิดด้วย run.bat ใหม่";
        return;
      }
      setTimeout(poll, 700);
    };
    setTimeout(poll, 1200);
  }

  document.addEventListener("DOMContentLoaded", () => {
    const btn = document.getElementById("updateBtn");
    if (!btn) return;
    btn.addEventListener("click", () => (updateInfo && updateInfo.update_available ? applyUpdate() : checkForUpdate(true)));
    setTimeout(() => checkForUpdate(false), 1500);
  });

  // ---------- ที่เก็บข้อมูล: หน้าตั้งค่าครั้งแรก + การ์ดในแท็บตั้งค่า (สำรอง/ย้าย/กู้คืน) ----------

  async function postRestore(folder, file) {
    const fd = new FormData();
    fd.append("path", folder);
    fd.append("file", file);
    const res = await fetch("/api/storage/restore", { method: "POST", body: fd });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(j.detail || `กู้คืนไม่สำเร็จ (${res.status})`);
    return j;
  }

  async function pickFolderInto(input) {
    try {
      const r = await api("/api/storage/pick", "POST", { initial: input.value || null });
      if (r.path) input.value = r.path;
    } catch (e) { toast(e.message, true); }
  }

  function showFirstRunSetup(st) {
    const modal = document.getElementById("setupModal");
    const folder = document.getElementById("setupFolder");
    const err = document.getElementById("setupError");
    folder.value = st.default_dir || "";
    if (st.legacy_dir) {
      document.getElementById("setupLegacyChoice").classList.remove("hidden");
      document.getElementById("setupLegacyPath").textContent = st.legacy_dir;
      modal.querySelector('input[name="setupMode"][value="legacy"]').checked = true;
    }
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
    document.getElementById("setupPickBtn").addEventListener("click", () => pickFolderInto(folder));
    folder.addEventListener("focus", () => { modal.querySelector('input[value="folder"]').checked = true; });
    const startBtn = document.getElementById("setupStartBtn");
    startBtn.addEventListener("click", withButtonLoading(startBtn, "กำลังตั้งค่า…", async () => {
      err.classList.add("hidden");
      const mode = modal.querySelector('input[name="setupMode"]:checked').value;
      try {
        if (mode === "legacy") {
          await api("/api/storage/use", "POST", { path: st.legacy_dir });
        } else if (mode === "restore") {
          const f = document.getElementById("setupRestoreFile").files[0];
          if (!f) throw new Error("กรุณาเลือกไฟล์สำรอง (.db)");
          await postRestore(folder.value, f);
        } else {
          await api("/api/storage/use", "POST", { path: folder.value });
        }
        location.reload();
      } catch (e) {
        err.textContent = e.message;
        err.classList.remove("hidden");
      }
    }));
  }

  async function refreshStorageCard() {
    try {
      const st = await api("/api/storage");
      document.getElementById("storagePath").textContent = st.data_dir || st.db_file;
      return st;
    } catch (e) { return null; }
  }

  function initStorageSettings() {
    if (!document.getElementById("storageCard")) return;
    document.querySelector('.tab-btn[data-tab="tab-settings"]')?.addEventListener("click", refreshStorageCard);
    refreshStorageCard();
    document.getElementById("storageBackupBtn").addEventListener("click", () => {
      window.location.href = "/api/storage/backup";   // ดาวน์โหลดไฟล์ .db (เบราว์เซอร์เก็บใน Downloads)
    });
    document.getElementById("fullExportBtn").addEventListener("click", async () => {
      const res = await fetch("/api/export-full");
      if (!res.ok) {
        let msg = "ส่งออกไม่สำเร็จ";
        try { msg = (await res.json()).detail || msg; } catch (e) { /* ไม่ใช่ JSON */ }
        return toast(msg, true);
      }
      const name = (res.headers.get("content-disposition") || "").match(/filename="?([^";]+)"?/);
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = name ? name[1] : "salary-raise-full.xlsx";
      a.click();
      URL.revokeObjectURL(url);
      toast("ส่งออกข้อมูลครบถ้วนแล้ว (ดูในโฟลเดอร์ Downloads)");
    });
    document.getElementById("storageMoveBtn").addEventListener("click", async () => {
      const st = await refreshStorageCard();
      let r;
      try { r = await api("/api/storage/pick", "POST", { initial: st && st.data_dir }); }
      catch (e) { return toast(e.message, true); }
      if (!r.path) return;
      if (!confirm(`ย้ายที่เก็บข้อมูลไปที่\n${r.path}\n\nระบบจะก๊อปข้อมูลไปที่ใหม่ (ของเดิมยังอยู่ ไม่ถูกลบ) แล้วใช้ที่ใหม่ต่อจากนี้`)) return;
      try {
        await api("/api/storage/use", "POST", { path: r.path, move: true });
        toast("ย้ายที่เก็บข้อมูลแล้ว");
        location.reload();
      } catch (e) { toast(e.message, true); }
    });
    const fileInput = document.getElementById("storageRestoreFile");
    document.getElementById("storageRestoreBtn").addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", async () => {
      const f = fileInput.files[0];
      fileInput.value = "";
      if (!f) return;
      const st = await refreshStorageCard();
      if (!confirm(`กู้คืนข้อมูลจากไฟล์ ${f.name} ?\n\nข้อมูลปัจจุบันจะถูกเก็บเป็นไฟล์สำรองในโฟลเดอร์เดียวกันก่อน (ไม่หาย)`)) return;
      try {
        await postRestore(st.data_dir || st.db_file.replace(/[\\/][^\\/]+$/, ""), f);
        toast("กู้คืนข้อมูลแล้ว");
        location.reload();
      } catch (e) { toast(e.message, true); }
    });
  }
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
})();
