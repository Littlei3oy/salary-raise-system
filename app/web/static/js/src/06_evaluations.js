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

