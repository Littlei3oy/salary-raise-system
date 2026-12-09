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

