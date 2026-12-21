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

