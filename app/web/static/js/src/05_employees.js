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

