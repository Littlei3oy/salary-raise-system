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

