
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
