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


