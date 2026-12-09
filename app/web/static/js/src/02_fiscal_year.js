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

