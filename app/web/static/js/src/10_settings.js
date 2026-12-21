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

