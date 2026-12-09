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
