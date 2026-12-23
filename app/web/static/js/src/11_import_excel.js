  // ================= นำเข้าจาก Excel (preview -> ยืนยัน mapping -> นำเข้าจริง) =================
  let importPreviewData = null;

  function initImportTab() {
    document.getElementById("importConfirmBtn").addEventListener("click", withButtonLoading(
      document.getElementById("importConfirmBtn"), "กำลังนำเข้า...", runImportConfirm));
    document.getElementById("viewFullImportDataBtn").addEventListener("click", openFullImportDataModal);
    document.getElementById("closeImportFullDataBtn").addEventListener("click", closeFullImportDataModal);
    document.getElementById("importFullDataModal").addEventListener("click", (e) => {
      if (e.target.id === "importFullDataModal") closeFullImportDataModal();
    });
    document.getElementById("importSheetSelect").addEventListener("change", (e) => {
      runImportPreview(e.target.value);
    });
    initDropZone();
  }

  function initDropZone() {
    const zone = document.getElementById("dropZone");
    const fileInput = document.getElementById("importFileInput");

    const showSelectedFile = (file) => {
      zone.classList.add("has-file");
      document.getElementById("dropZoneContent").innerHTML = `
        <div class="drop-zone-icon">✅</div>
        <div class="drop-zone-text"><strong>${escapeHtml(file.name)}</strong></div>
        <div class="drop-zone-sub">${(file.size / 1024).toFixed(0)} KB — กำลังอ่านไฟล์...</div>`;
      // เลือกไฟล์ปุ๊บ อ่านทันทีเลย ไม่ต้องกดปุ่มซ้ำ
      runImportPreview();
    };

    // คลิกที่กล่อง = เปิด file browser ปกติ (input ซ่อนอยู่แต่ยังใช้ mechanism เดิม)
    zone.addEventListener("click", () => fileInput.click());

    fileInput.addEventListener("change", () => {
      if (fileInput.files.length) showSelectedFile(fileInput.files[0]);
    });

    ["dragenter", "dragover"].forEach((evt) => {
      zone.addEventListener(evt, (e) => {
        e.preventDefault();
        e.stopPropagation();
        zone.classList.add("drag-over");
      });
    });
    ["dragleave", "dragend"].forEach((evt) => {
      zone.addEventListener(evt, (e) => {
        e.preventDefault();
        e.stopPropagation();
        zone.classList.remove("drag-over");
      });
    });
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      e.stopPropagation();
      zone.classList.remove("drag-over");
      const files = e.dataTransfer.files;
      if (!files.length) return;
      const file = files[0];
      if (!file.name.toLowerCase().endsWith(".xlsx")) {
        toast("รองรับเฉพาะไฟล์ .xlsx เท่านั้น", true);
        return;
      }
      // ใส่ไฟล์ที่ลากมาเข้า input ตัวจริง ผ่าน DataTransfer เพื่อให้ fileInput.files ใช้งานได้ปกติ
      // เหมือนเลือกผ่านปุ่ม browse (โค้ดส่วนอื่นทั้งหมดอ้างอิง fileInput.files อยู่แล้ว ไม่ต้องแก้ที่อื่น)
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
      showSelectedFile(file);
    });
  }

  async function runImportPreview(sheetName) {
    const fileInput = document.getElementById("importFileInput");
    const resultBox = document.getElementById("importResult");
    const mappingSection = document.getElementById("importMappingSection");
    const zoneSub = document.querySelector("#dropZoneContent .drop-zone-sub");
    if (!fileInput.files.length) {
      toast("กรุณาเลือกไฟล์ Excel ก่อน", true);
      return;
    }
    resultBox.innerHTML = "";
    mappingSection.classList.add("hidden");

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    if (sheetName) formData.append("sheet_name", sheetName);
    try {
      const res = await fetch("/api/import/preview", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) {
        resultBox.innerHTML = `<div class="import-summary has-error">อ่านไฟล์ไม่สำเร็จ: ${escapeHtml(data.detail || "ไม่ทราบสาเหตุ")}</div>`;
        if (zoneSub) zoneSub.textContent = "อ่านไฟล์ไม่สำเร็จ — คลิกหรือวางไฟล์ใหม่เพื่อลองอีกครั้ง";
        return;
      }
      importPreviewData = data;
      renderImportMapping(data);
      mappingSection.classList.remove("hidden");
      const actualRowCount = data.row_count ?? (data.full_preview_rows || []).length;
      const importableCount = (data.preview_rows || []).length ? (data.importable_row_count ?? actualRowCount) : (data.importable_row_count ?? 0);
      const otherCount = data.other_nonblank_row_count ?? Math.max(0, actualRowCount - importableCount);
      if (zoneSub) zoneSub.textContent = `พบข้อมูลจริง ${actualRowCount} แถว จากชีท "${data.sheet_used}" — ไม่รวมแถวว่าง`;
      const fullCountLabel = document.getElementById("fullImportRowCountLabel");
      if (fullCountLabel) fullCountLabel.textContent = `(${actualRowCount} แถว)`;
      const countHint = document.getElementById("importPreviewCountHint");
      if (countHint) countHint.textContent = `ระบบอ่านเป็นรายการพนักงานได้ ${importableCount} รายการ${otherCount ? ` • ข้อมูลอื่น ${otherCount} แถว (ไม่ได้นำเข้า)` : ""}`;
      if (data.warnings.length) {
        resultBox.innerHTML = `<div class="import-summary">${data.warnings.map((w) => `<div class="${w.startsWith("ℹ️") ? "info-line" : "warn-line"}">${escapeHtml(w)}</div>`).join("")}</div>`;
      }
    } catch (e) {
      resultBox.innerHTML = `<div class="import-summary has-error">เกิดข้อผิดพลาด: ${escapeHtml(e.message)}</div>`;
      if (zoneSub) zoneSub.textContent = "เกิดข้อผิดพลาด — คลิกหรือวางไฟล์ใหม่เพื่อลองอีกครั้ง";
    }
  }

  function renderImportMapping(data) {
    const yearInput = document.getElementById("importFiscalYear");
    const eraSelect = document.getElementById("importFiscalYearEra");
    const yearHint = document.getElementById("importFiscalYearHint");
    if (yearInput && eraSelect) {
      const sy = data.sheet_year || {};
      if (sy.source_year && sy.calendar) {
        yearInput.value = String(sy.source_year);
        eraSelect.value = sy.calendar;
        yearHint.textContent = sy.confidence === "explicit"
          ? `อ่านปีจากชื่อชีท "${data.sheet_used}" ได้: ${sy.source_year} (${sy.calendar === "BE" ? "พ.ศ." : "ค.ศ."}) → ใช้ปีงบประมาณ พ.ศ. ${sy.fiscal_year_be}`
          : `พบปี ${sy.source_year} จากชื่อชีท → ตรวจสอบรูปแบบปี ${sy.calendar === "BE" ? "พ.ศ." : "ค.ศ."} ก่อนยืนยันนำเข้า`;
      } else if (sy.confidence === "ambiguous") {
        yearInput.value = "";
        eraSelect.value = "";
        const candidates = (sy.candidates || []).map(x => `${x.source_year} ${x.calendar === "BE" ? "พ.ศ." : "ค.ศ."}`).join(", ");
        yearHint.textContent = `ชื่อชีทมีหลายปี (${candidates}) ระบบจึงไม่เดาให้ — กรุณาระบุปีและ พ.ศ./ค.ศ. เอง`;
      } else {
        // v1.38.17: เดิมถ้าชื่อชีทไม่มีปีเลย ปล่อยช่องว่างไว้เฉยๆ ให้ผู้ใช้พิมพ์เอง — เปลี่ยนเป็นเดา
        // "ปีถัดไปจากปีล่าสุดที่มีข้อมูลอยู่แล้วในระบบ" ให้อัตโนมัติแทน (เดากรณีทั่วไปที่สุด: ไฟล์ใหม่
        // มักเป็นข้อมูลปีถัดไปที่ยังไม่เคยนำเข้า) ถ้าเดาผิดผู้ใช้แก้เลขปีเองในช่องนี้ได้ตามปกติอยู่แล้ว
        // — ถ้าระบบยังไม่มีปีไหนเลย (ใช้งานครั้งแรก) ใช้ปี พ.ศ. ปัจจุบันแทน กันช่องว่างเปล่าไปเลย
        const latestKnownYear = knownFiscalYears.length
          ? Math.max(...knownFiscalYears.map((x) => Number(x.fiscal_year)))
          : null;
        const guessedYear = latestKnownYear ? latestKnownYear + 1 : new Date().getFullYear() + 543;
        yearInput.value = String(guessedYear);
        eraSelect.value = "BE";
        yearHint.textContent = latestKnownYear
          ? `ไม่พบปีในชื่อชีท "${data.sheet_used}" — เดาเป็นปีถัดไปจากปีล่าสุดที่มีข้อมูลอยู่แล้ว (${latestKnownYear}) ให้เป็น พ.ศ. ${guessedYear} หากไม่ถูกต้องแก้เลขปีได้เลย`
          : `ไม่พบปีในชื่อชีท "${data.sheet_used}" — เดาเป็น พ.ศ. ${guessedYear} (ปีปัจจุบัน) หากไม่ถูกต้องแก้เลขปีได้เลย`;
      }
    }

    const replaceHint = document.getElementById("importReplaceHint");
    if (replaceHint) {
      const fyExists = !!data.fiscal_year_exists;
      replaceHint.classList.toggle("hidden", !fyExists);
      replaceHint.textContent = fyExists
        ? `⚠️ ปีงบประมาณ ${data.sheet_year?.fiscal_year_be || ""} มีข้อมูลอยู่แล้ว การนำเข้าครั้งนี้จะ “แทนที่ข้อมูลของปีนี้” ทั้งรายชื่อ/คะแนน/ผลคำนวณเดิมที่ผูกกับปีนี้ โดยไม่ลบข้อมูลของปีอื่น และไม่ลบการตั้งค่าของปีนี้`
        : "";
    }

    const sheetRow = document.getElementById("importSheetRow");
    const sheetSelect = document.getElementById("importSheetSelect");
    if (data.available_sheets && data.available_sheets.length > 1) {
      sheetSelect.innerHTML = data.available_sheets
        .map((s) => `<option value="${escapeHtml(s)}" ${s === data.sheet_used ? "selected" : ""}>${escapeHtml(s)}</option>`)
        .join("");
      sheetRow.classList.remove("hidden");
    } else {
      sheetRow.classList.add("hidden");
    }

    const tbody = document.getElementById("importMappingBody");
    tbody.innerHTML = "";
    const allFields = [...data.core_fields, ...data.optional_fields];
    allFields.forEach((field) => {
      const label = data.field_labels[field] || field;
      const isCore = data.core_fields.includes(field);
      const selectedIdx = data.auto_mapped[field];
      const options = ['<option value="">— ไม่มี / ไม่นำเข้า —</option>']
        .concat(data.headers.map((h) => {
          const sel = h.index === selectedIdx ? "selected" : "";
          return `<option value="${h.index}" ${sel}>คอลัมน์ ${h.index + 1}: ${escapeHtml(h.text)}</option>`;
        }));
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="left">${escapeHtml(label)}${isCore ? ' <strong style="color:#b91c1c">*</strong>' : ""}</td>
        <td><select class="mapping-select" data-field="${field}">${options.join("")}</select></td>`;
      tbody.appendChild(tr);
    });

    const previewHeadRow = document.getElementById("importPreviewHeadRow");
    const previewHeaders = data.preview_headers || data.headers || [];
    previewHeadRow.innerHTML = previewHeaders
      .map((h) => `<th class="left">${escapeHtml(h.text || "(ไม่มีชื่อ)")}</th>`)
      .join("");

    const previewBody = document.getElementById("importPreviewBody");
    previewBody.innerHTML = "";
    (data.preview_rows || []).forEach((row) => {
      const tr = document.createElement("tr");
      tr.innerHTML = row.map((cell) => `<td class="left">${escapeHtml(cell === null || cell === undefined ? "" : cell)}</td>`).join("");
      previewBody.appendChild(tr);
    });
  }

  function openFullImportDataModal() {
    if (!importPreviewData) return;
    const modal = document.getElementById("importFullDataModal");
    const head = document.getElementById("importFullDataHeadRow");
    const body = document.getElementById("importFullDataBody");
    const subtitle = document.getElementById("importFullDataSubtitle");
    const rows = importPreviewData.full_preview_rows || [];
    head.innerHTML = (importPreviewData.headers || []).map((h) =>
      `<th class="left">${escapeHtml(h.text || "(ไม่มีชื่อ)")}</th>`
    ).join("");
    body.innerHTML = rows.map((row) => {
      const tr = document.createElement("tr");
      tr.innerHTML = row.map((cell) => `<td class="left">${escapeHtml(cell === null || cell === undefined ? "" : cell)}</td>`).join("");
      return tr.outerHTML;
    }).join("");
    subtitle.textContent = `ชีท "${importPreviewData.sheet_used}" — แสดงเฉพาะ ${rows.length} แถวที่มีข้อมูลจริง (ไม่แสดงแถวว่างจาก Excel)`;
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
  }

  function closeFullImportDataModal() {
    document.getElementById("importFullDataModal").classList.add("hidden");
    document.body.classList.remove("modal-open");
  }

  async function runImportConfirm() {
    const fileInput = document.getElementById("importFileInput");
    const resultBox = document.getElementById("importResult");
    if (!importPreviewData || !fileInput.files.length) {
      toast("กรุณาอ่านไฟล์ก่อน", true);
      return;
    }
    const columnMap = {};
    document.querySelectorAll("#importMappingBody select").forEach((sel) => {
      if (sel.value !== "") columnMap[sel.dataset.field] = Number(sel.value);
    });
    if (!("full_name" in columnMap)) {
      toast("ต้องเลือกคอลัมน์ \"ชื่อ-สกุล\" อย่างน้อย", true);
      return;
    }

    const formData = new FormData();
    formData.append("file", fileInput.files[0]);
    formData.append("header_row_index", importPreviewData.header_row_index);
    formData.append("column_map", JSON.stringify(columnMap));
    formData.append("sheet_name", importPreviewData.sheet_used);
    const fyRaw = document.getElementById("importFiscalYear").value.trim();
    const fyEra = document.getElementById("importFiscalYearEra").value;
    if (fyRaw) {
      if (!fyEra) {
        toast("กรุณาระบุว่าปีในไฟล์เป็น พ.ศ. หรือ ค.ศ.", true);
        return;
      }
      const fyNum = Number(fyRaw);
      const valid = fyEra === "BE" ? Number.isInteger(fyNum) && fyNum >= 2400 && fyNum <= 3000
        : Number.isInteger(fyNum) && fyNum >= 1900 && fyNum <= 2200;
      if (!valid) {
        toast(fyEra === "BE" ? "ปี พ.ศ. ต้องอยู่ในช่วง 2400-3000" : "ปี ค.ศ. ต้องอยู่ในช่วง 1900-2200", true);
        return;
      }
      formData.append("fiscal_year", fyRaw);
      formData.append("fiscal_year_era", fyEra);

      const targetFy = fyEra === "BE" ? fyNum : fyNum + 543;
      const alreadyExists = (targetFy === importPreviewData?.sheet_year?.fiscal_year_be
        ? !!importPreviewData?.fiscal_year_exists
        : false) || knownFiscalYears.some((x) => Number(x.fiscal_year) === targetFy);
      // ถ้าเลือกปีเองที่ไม่ใช่ปีจากชื่อชีท ให้ถาม backend ในขั้นนำเข้าแทน แต่กรณีที่รู้แน่จาก preview
      // ให้เตือนก่อนทันทีเพื่อไม่ให้ผู้ใช้กดโดยไม่รู้ว่าจะเป็น Replace
      if (alreadyExists) {
        const ok = confirm(
          `ปีงบประมาณ ${targetFy} มีข้อมูลอยู่แล้ว\n\n` +
          `การนำเข้าไฟล์นี้จะ “แทนที่ข้อมูลของปี ${targetFy}”\n` +
          `• รายชื่อ/สมาชิกของปีเดิมจะถูกแทนที่\n` +
          `• คะแนนและผลคำนวณของปีเดิมจะถูกล้าง\n` +
          `• ข้อมูลของปีอื่นยังอยู่\n` +
          `• ระบบจะสำรองข้อมูลเดิมไว้ให้ก่อน\n` +
          `• การตั้งค่าของปี ${targetFy} จะยังคงอยู่\n\n` +
          `ต้องการดำเนินการต่อหรือไม่?`
        );
        if (!ok) return;
      }
    }

    resultBox.innerHTML = '<div class="import-summary">กำลังนำเข้า...</div>';
    try {
      const policy = await askMismatchPolicy(formData);
      if (policy === null) { resultBox.innerHTML = ""; return; }
      formData.append("carry_policy", policy.carry);
      formData.append("salary_policy", policy.salary);
      const res = await fetch("/api/import/excel", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        resultBox.innerHTML = `<div class="import-summary has-error">นำเข้าไม่สำเร็จ: ${escapeHtml(data.message || data.detail || "ไม่ทราบสาเหตุ")}</div>`;
        return;
      }
      const hasIssues = data.skipped_rows.length > 0 || data.warnings.length > 0;
      const backupHtml = data.backup_file
        ? `<div class="hint">สำรองข้อมูลก่อนแทนที่ไว้ที่ ${escapeHtml(data.backup_file)} (กู้คืนได้ที่แท็บตั้งค่า → ที่เก็บข้อมูล)</div>` : "";
      const skippedHtml = data.skipped_rows.length
        ? `<div class="warn-line">ข้ามไป ${data.skipped_rows.length} คน: ${data.skipped_rows.map((s) => `${escapeHtml(s.full_name)} (${s.reasons.join(", ")})`).join("; ")}</div>`
        : "";
      // ข้อความที่ขึ้นต้นด้วย "ℹ️" คือระบบจัดการให้เรียบร้อยแล้ว (เช่น ขยับเลขซ้ำให้อัตโนมัติ) ไม่ใช่ปัญหา
      // ที่ต้องแก้ก่อนถึงจะใช้ได้ — ใช้สไตล์กลางๆ (info) แยกจาก warn-line สีเหลืองที่สื่อว่า "ต้องดู/ตัดสินใจ"
      // กันดูเหมือนโปรแกรมมีปัญหาทั้งที่จริงๆ นำเข้าสำเร็จแล้วปกติ
      const warnHtml = data.warnings.length
        ? `<ul>${data.warnings.map((w) => `<li class="${w.startsWith("ℹ️") ? "info-line" : "warn-line"}">${escapeHtml(w)}</li>`).join("")}</ul>`
        : "";
      const summaryText = `อ่านจากชีท "${escapeHtml(data.sheet_used)}" —
          ${data.replace_mode ? `แทนที่ข้อมูลเดิมของปี ${data.fiscal_year} แล้ว, ` : ""}
          สร้างพนักงานใหม่ ${data.employees_created} คน, อัปเดตข้อมูลเดิม ${data.employees_updated} คน,
          สร้างหน่วยงานใหม่ ${data.departments_created} หน่วยงาน${data.fiscal_year ? `, นำเข้าคะแนนปี ${data.fiscal_year} (พ.ศ.) ให้ ${data.scores_imported} คน` : ""}${data.settings_initialized ? ` — ตั้งค่าปี ${data.fiscal_year} ด้วยค่ามาตรฐานของระบบให้แล้ว` : ""}${data.departments_created > 0 ? `<br><span class="hint">หน่วยงานใหม่เรียงตามลำดับที่เจอครั้งแรกในไฟล์ (ไม่ใช่ตามตัวอักษร) — ปรับลำดับเพิ่มเติมได้ที่แท็บ "หน่วยงาน"</span>` : ""}`;

      document.getElementById("importFileInput").value = "";
      document.getElementById("dropZone").classList.remove("has-file");
      document.getElementById("dropZoneContent").innerHTML = `
        <div class="drop-zone-icon"><svg class='ico' viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'><path d='M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z'/><path d='M14 2v6h6'/></svg></div>
        <div class="drop-zone-text"><strong>ลากไฟล์ Excel มาวางที่นี่</strong> หรือคลิกเพื่อเลือกไฟล์</div>
        <div class="drop-zone-sub">รองรับเฉพาะ .xlsx</div>`;
      document.getElementById("importMappingSection").classList.add("hidden");
      importPreviewData = null;
      await loadDepartments();
      await loadDeptOptions();
      await loadEmployees();
      await loadKnownFiscalYears();
      if (data.fiscal_year) setActiveFiscalYear(data.fiscal_year, { persist: true });

      // ไม่ว่าจะมี warning หรือไม่ ก็พาไปหน้าพนักงานให้ทันทีเหมือนกัน — ไม่ค้างอยู่หน้านำเข้าให้ต้องกด
      // ปุ่มไปต่อเองอีกแล้ว รายละเอียด/คำเตือนยังคงเขียนไว้ใน resultBox ที่แท็บนำเข้าเหมือนเดิมด้วย
      // (เผื่อย้อนกลับมาดูซ้ำทีหลัง) — ส่วนที่แท็บพนักงาน ใช้ "จุดสี" เป็นตัวบอกแทนการค้างเนื้อหาเต็ม
      // กดจุดสีแล้ว "กางดูรายละเอียดในหน้าเดิมนี้เลย" ไม่ต้องสลับแท็บไปมาให้เสียเวลา/งง
      const detailHtml = hasIssues ? `${summaryText}${skippedHtml}${warnHtml}` : "";
      resultBox.innerHTML = hasIssues || backupHtml ? `<div class="import-summary">${detailHtml || summaryText}${backupHtml}</div>` : "";
      const hasRealWarning = data.skipped_rows.length > 0 || data.warnings.some((w) => !w.startsWith("ℹ️"));
      const issueNote = hasIssues ? " แต่มีรายการที่ควรตรวจสอบเพิ่มเติม (ดูได้ที่ป้ายด้านล่างนี้)" : "";
      toast(`นำเข้าสำเร็จ${data.fiscal_year ? ` — ปี ${data.fiscal_year} (พ.ศ.) ถูกตั้งเป็นปีงบประมาณปัจจุบันแล้ว` : ""}${data.replace_mode ? ` — แทนที่ข้อมูลเดิมของปีนี้แล้ว (สำรองของเดิมไว้ให้)` : ""}: เพิ่ม ${data.employees_created} คน, อัปเดต ${data.employees_updated} คน${issueNote} — ไปหน้าพนักงานให้แล้ว`);
      setImportNoticeBadge(hasIssues, hasRealWarning, detailHtml);
      document.querySelector('.tab-btn[data-tab="tab-emp"]').click();
    } catch (e) {
      resultBox.innerHTML = `<div class="import-summary has-error">เกิดข้อผิดพลาด: ${escapeHtml(e.message)}</div>`;
    }
  }



  // ---------- [v1.45.5] ยอดสะสมไม่ตรง / [v1.45.7] เงินเดือนไม่ตรง: ถามตอนกดนำเข้า เฉพาะเมื่อไม่ตรงจริง ----------
  /** คืน { carry: "system"|"file", salary: "system"|"file" } หรือ null (ยกเลิก) */
  async function askMismatchPolicy(formData) {
    let carry = [], salary = [];
    try {
      const res = await fetch("/api/import/carry-check", { method: "POST", body: formData });
      if (res.ok) {
        const d = await res.json();
        carry = d.mismatches || [];
        salary = d.salary_mismatches || [];
      }
    } catch (e) { /* ตรวจไม่ได้ -> ใช้ค่าในระบบเป็นค่าปลอดภัย */ }
    if (!carry.length && !salary.length) return { carry: "system", salary: "system" };
    const modal = document.getElementById("carryMismatchModal");
    const rowsHtml = (list) => list.map((m) =>
      `<tr><td>${escapeHtml(m.full_name)}</td><td class="num">${fmtMoney(m.file)}</td><td class="num">${fmtMoney(m.system)}</td></tr>`).join("");
    document.getElementById("salaryMismatchSection").classList.toggle("hidden", !salary.length);
    document.getElementById("salaryMismatchLead").textContent =
      `มี ${salary.length} คนที่ค่าตอบแทนในไฟล์ต่างจากเงินเดือนหลังเลื่อนของปีก่อนที่บันทึกไว้ จะใช้ค่าไหนเป็นเงินเดือนก่อนเลื่อนของปีนี้`;
    document.getElementById("salaryMismatchBody").innerHTML = rowsHtml(salary);
    document.getElementById("carryMismatchSection").classList.toggle("hidden", !carry.length);
    document.getElementById("carryMismatchLead").textContent =
      `มี ${carry.length} คนที่ยอดสะสมยกมาในไฟล์ต่างจากยอดที่ระบบคิดไว้ จะใช้ค่าไหน`;
    document.getElementById("carryMismatchBody").innerHTML = rowsHtml(carry);
    modal.querySelector('input[name="carryChoice"][value="system"]').checked = true;
    modal.querySelector('input[name="salaryChoice"][value="system"]').checked = true;
    modal.classList.remove("hidden");
    document.body.classList.add("modal-open");
    const ok = document.getElementById("carryMismatchOk");
    const cancel = document.getElementById("carryMismatchCancel");
    ok.focus();
    return new Promise((resolve) => {
      const done = (val) => {
        modal.classList.add("hidden");
        document.body.classList.remove("modal-open");
        ok.removeEventListener("click", onOk); cancel.removeEventListener("click", onCancel);
        document.removeEventListener("keydown", onKey);
        resolve(val);
      };
      const onOk = () => done({
        carry: modal.querySelector('input[name="carryChoice"]:checked').value,
        salary: modal.querySelector('input[name="salaryChoice"]:checked').value,
      });
      const onCancel = () => done(null);
      const onKey = (ev) => { if (ev.key === "Escape") onCancel(); };
      ok.addEventListener("click", onOk); cancel.addEventListener("click", onCancel);
      document.addEventListener("keydown", onKey);
    });
  }

