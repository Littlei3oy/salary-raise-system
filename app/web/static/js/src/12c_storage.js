
  // ---------- ที่เก็บข้อมูล: หน้าตั้งค่าครั้งแรก + การ์ดในแท็บตั้งค่า (สำรอง/ย้าย/กู้คืน) ----------

  async function postRestore(folder, file) {
    const fd = new FormData();
    fd.append("path", folder);
    fd.append("file", file);
    const res = await fetch("/api/storage/restore", { method: "POST", body: fd });
    const j = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(j.detail || `กู้คืนไม่สำเร็จ (${res.status})`);
    return j;
  }

  async function pickFolderInto(input) {
    try {
      const r = await api("/api/storage/pick", "POST", { initial: input.value || null });
      if (r.path) input.value = r.path;
    } catch (e) { toast(e.message, true); }
  }

  function showFirstRunSetup(st) {
    const modal = document.getElementById("setupModal");
    const folder = document.getElementById("setupFolder");
    const err = document.getElementById("setupError");
    folder.value = st.default_dir || "";
    if (st.legacy_dir) {
      document.getElementById("setupLegacyChoice").classList.remove("hidden");
      document.getElementById("setupLegacyPath").textContent = st.legacy_dir;
      modal.querySelector('input[name="setupMode"][value="legacy"]').checked = true;
    }
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
    document.getElementById("setupPickBtn").addEventListener("click", () => pickFolderInto(folder));
    folder.addEventListener("focus", () => { modal.querySelector('input[value="folder"]').checked = true; });
    const startBtn = document.getElementById("setupStartBtn");
    startBtn.addEventListener("click", withButtonLoading(startBtn, "กำลังตั้งค่า…", async () => {
      err.classList.add("hidden");
      const mode = modal.querySelector('input[name="setupMode"]:checked').value;
      try {
        if (mode === "legacy") {
          await api("/api/storage/use", "POST", { path: st.legacy_dir });
        } else if (mode === "restore") {
          const f = document.getElementById("setupRestoreFile").files[0];
          if (!f) throw new Error("กรุณาเลือกไฟล์สำรอง (.db)");
          await postRestore(folder.value, f);
        } else {
          await api("/api/storage/use", "POST", { path: folder.value });
        }
        location.reload();
      } catch (e) {
        err.textContent = e.message;
        err.classList.remove("hidden");
      }
    }));
  }

  async function refreshStorageCard() {
    try {
      const st = await api("/api/storage");
      document.getElementById("storagePath").textContent = st.data_dir || st.db_file;
      return st;
    } catch (e) { return null; }
  }

  function initStorageSettings() {
    if (!document.getElementById("storageCard")) return;
    document.querySelector('.tab-btn[data-tab="tab-settings"]')?.addEventListener("click", refreshStorageCard);
    refreshStorageCard();
    document.getElementById("storageBackupBtn").addEventListener("click", () => {
      window.location.href = "/api/storage/backup";   // ดาวน์โหลดไฟล์ .db (เบราว์เซอร์เก็บใน Downloads)
    });
    document.getElementById("fullExportBtn").addEventListener("click", async () => {
      const res = await fetch("/api/export-full");
      if (!res.ok) {
        let msg = "ส่งออกไม่สำเร็จ";
        try { msg = (await res.json()).detail || msg; } catch (e) { /* ไม่ใช่ JSON */ }
        return toast(msg, true);
      }
      const name = (res.headers.get("content-disposition") || "").match(/filename="?([^";]+)"?/);
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = name ? name[1] : "salary-raise-full.xlsx";
      a.click();
      URL.revokeObjectURL(url);
      toast("ส่งออกข้อมูลครบถ้วนแล้ว (ดูในโฟลเดอร์ Downloads)");
    });
    document.getElementById("storageMoveBtn").addEventListener("click", async () => {
      const st = await refreshStorageCard();
      let r;
      try { r = await api("/api/storage/pick", "POST", { initial: st && st.data_dir }); }
      catch (e) { return toast(e.message, true); }
      if (!r.path) return;
      if (!confirm(`ย้ายที่เก็บข้อมูลไปที่\n${r.path}\n\nระบบจะก๊อปข้อมูลไปที่ใหม่ (ของเดิมยังอยู่ ไม่ถูกลบ) แล้วใช้ที่ใหม่ต่อจากนี้`)) return;
      try {
        await api("/api/storage/use", "POST", { path: r.path, move: true });
        toast("ย้ายที่เก็บข้อมูลแล้ว");
        location.reload();
      } catch (e) { toast(e.message, true); }
    });
    const fileInput = document.getElementById("storageRestoreFile");
    document.getElementById("storageRestoreBtn").addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", async () => {
      const f = fileInput.files[0];
      fileInput.value = "";
      if (!f) return;
      const st = await refreshStorageCard();
      if (!confirm(`กู้คืนข้อมูลจากไฟล์ ${f.name} ?\n\nข้อมูลปัจจุบันจะถูกเก็บเป็นไฟล์สำรองในโฟลเดอร์เดียวกันก่อน (ไม่หาย)`)) return;
      try {
        await postRestore(st.data_dir || st.db_file.replace(/[\\/][^\\/]+$/, ""), f);
        toast("กู้คืนข้อมูลแล้ว");
        location.reload();
      } catch (e) { toast(e.message, true); }
    });
  }
