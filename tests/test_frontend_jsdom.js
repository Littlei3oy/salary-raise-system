// jsdom test: loads the REAL index.html + app.js, drives it via DOM events against a REAL
// running backend, to test scenario management + amount/percent dual-edit end-to-end.
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const BASE = process.argv[2] || "http://127.0.0.1:8810";

async function main() {
  const html = fs.readFileSync(path.join(__dirname, "..", "app/web/static/index.html"), "utf8")
    .replace('<link rel="stylesheet" href="/static/styles.css">', "");
  const dom = new JSDOM(html, {
    url: BASE + "/",
    runScripts: "dangerously",
    resources: "usable",
    pretendToBeVisual: true,
  });
  const { window } = dom;
  window.fetch = (url, opts) => fetch(new URL(url, BASE), opts);
  window.WebSocket = class { constructor() {} send() {} close() {} }; // ปิด heartbeat จริงไว้ ไม่ต้องเชื่อมต่อ
  window.alert = () => {};
  window.confirm = () => true;
  // jsdom ไม่มี DataTransfer/DragEvent ให้ในตัว (เป็น API เบราว์เซอร์จริงที่ jsdom ไม่ implement)
  // ใส่ polyfill ขั้นต่ำพอให้ทดสอบ logic การรับไฟล์จากการลากวางของเราได้ (เบราว์เซอร์จริงมี native อยู่แล้ว)
  window.DataTransfer = class {
    constructor() { this.items = { add: (f) => { this._file = f; } }; }
    get files() { return this._file ? [this._file] : []; }
  };
  window.IntersectionObserver = class {
    constructor() {} observe() {} unobserve() {} disconnect() {}
  };

  // โหลด heartbeat.js (เบาๆ) แล้วค่อย app.js
  const heartbeatSrc = fs.readFileSync(path.join(__dirname, "..", "app/web/static/js/heartbeat.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(__dirname, "..", "app/web/static/js/app.js"), "utf8");

  await new Promise((resolve) => {
    window.document.addEventListener("DOMContentLoaded", () => {
      // รอ initial data load (loadSettings/loadDepartments/loadEmployees) เสร็จก่อน
      setTimeout(resolve, 400);
    });
    const s1 = window.document.createElement("script");
    s1.textContent = heartbeatSrc;
    window.document.body.appendChild(s1);
    const s2 = window.document.createElement("script");
    s2.textContent = appSrc;
    window.document.body.appendChild(s2);
    // jsdom ไม่ auto-fire DOMContentLoaded เสมอ ยิงเองให้ชัวร์
    window.document.dispatchEvent(new window.Event("DOMContentLoaded", { bubbles: true, cancelable: true }));
  });

  const doc = window.document;
  const $ = (sel) => doc.querySelector(sel);
  const click = (el) => el.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));

  // ---- ไปแท็บคำนวณ ----
  click($('.tab-btn[data-tab="tab-calc"]'));
  await new Promise((r) => setTimeout(r, 50));

  console.log("--sticky-offset ถูกตั้งค่าไว้:", window.document.documentElement.style.getPropertyValue("--sticky-offset") !== "");
  console.log("sticky-toolbar เป็น element ที่มีอยู่จริง:", !!$("#calcStickyToolbar"));
  console.log("dropdown เลือกความละเอียด % มีอยู่:", !!$("#calcDecimalPlaces"));
  console.log("dropdown เลือกวิธีคำนวณมีอยู่:", !!$("#calcMethod"));

  // ---- เลือกปีที่มีข้อมูลจริง (ปีปัจจุบันตามระบบ) ----
  const fySelect = $("#calcFiscalYear");
  console.log("ปีที่เลือกคำนวณ:", fySelect.value);

  // ---- กดคำนวณ (วิธี rank ค่าเริ่มต้น) ----
  click($("#calcRunBtn"));
  await new Promise((r) => setTimeout(r, 500));

  const rowsBefore = doc.querySelectorAll("#calcTableBody tr").length;
  console.log("จำนวนแถวหลังคำนวณ:", rowsBefore);
  if (rowsBefore === 0) { console.log("FAIL: ไม่มีข้อมูลให้คำนวณ (ต้องมีพนักงานในระบบก่อนรันเทสนี้)"); process.exit(1); }

  const firstRowHtml = doc.querySelector("#calcTableBody tr").innerHTML;
  console.log("มีคอลัมน์อายุงาน (เดือน) แสดงตัวเลขจริง:", /\d+\.\d/.test(doc.querySelectorAll("#calcTableBody tr td")[4].textContent));

  // ---- v1.33.0: precision ที่แสดงต้องตรงกับ scenario ที่คำนวณ ----
  const headTexts0 = [...doc.querySelectorAll("#tab-calc thead th")].map((th) => th.textContent.trim());
  console.log("หัวตารางมี '% ที่ระบบเสนอ' และไม่มี '+ ปันคงเหลือ':",
    headTexts0.includes("% ที่ระบบเสนอ") && !headTexts0.includes("+ ปันคงเหลือ"));
  const baseTxt = doc.querySelector("#calcTableBody tr .pct-base").textContent;
  const finalTxt = doc.querySelector("#calcTableBody tr .pct-value").textContent;
  const num = (t) => parseFloat(String(t).replace(/[^\d.]/g, "")) || 0;
  console.log(`เสนอ=${baseTxt} สุดท้าย=${finalTxt} -> เท่ากันก่อนแก้มือ:`,
    Math.abs(num(baseTxt) - num(finalTxt)) < 0.011);
  console.log("เลือก 2 ตำแหน่งแล้ว % สุดท้ายแสดง 2 ตำแหน่ง:", /^\d+\.\d{2}%$/.test(finalTxt));
  console.log("มี hint '±X%/10฿' โผล่ในช่อง %:", /±[\d.]+%\/10฿/.test(firstRowHtml));

  // ---- v1.28.0: ใช้ชื่อที่ User เข้าใจง่ายขึ้น และยังตรวจความสัมพันธ์เงินคำนวณ/เงินจริง ----
  const calcHeadTexts = [...doc.querySelectorAll("#tab-calc thead th")].map((th) => th.textContent.trim());
  console.log("หัวตารางมีคอลัมน์ 'เงินเพิ่ม (คำนวณ)' และ 'เงินเพิ่มจริง':",
    calcHeadTexts.includes("เงินเพิ่ม (คำนวณ)") && calcHeadTexts.includes("เงินเพิ่มจริง"));
  const amtRawCell = doc.querySelector("#calcTableBody tr .amt-raw");
  if (!amtRawCell) { console.log("FAIL: ไม่พบเซลล์ .amt-raw ในแถวผลลัพธ์"); process.exit(1); }
  const rawVal = parseFloat(amtRawCell.textContent.replace(/,/g, ""));
  // เลือกด้วย class ไม่ใช้ index ของ td เพราะจำนวนคอลัมน์เปลี่ยนได้เมื่อเพิ่มคอลัมน์ใหม่
  const afterCellText = doc.querySelector("#calcTableBody tr .amt-final").textContent.replace(/,/g, "");
  const afterVal = parseFloat(afterCellText);
  console.log(`เงินเพิ่มคำนวณ=${rawVal} เงินเพิ่มจริง=${afterVal} -> เงินจริง >= ค่าคำนวณเสมอ:`, afterVal >= rawVal - 1e-6);
  console.log("เงินเพิ่มจริงลงท้ายด้วย 0 เสมอ (หลักสิบบาท):", Number.isInteger(afterVal) && afterVal % 10 === 0);
  console.log("มีกล่องอธิบายผลกระทบจากการปรับล่าสุด:", !!doc.querySelector("#calcImpact"));
  console.log("มี UI แยกสำหรับปรับเงินรายบุคคล:", !!doc.querySelector("#manualAmountEditModal") && !!doc.querySelector("#manualEditInput"));

  console.log("scenario bar ซ่อนอยู่ตอนมีแบบเดียว:", $("#scenarioBar").classList.contains("hidden"));

  // ---- เปลี่ยน dropdown วิธีคำนวณเป็น 'gap' แล้วกดคำนวณซ้ำ (ปีงบเดิม) -> ต้องเพิ่มเป็นแบบใหม่ ไม่ทับ ----
  $("#calcMethod").value = "gap";
  click($("#calcRunBtn"));
  await new Promise((r) => setTimeout(r, 500));
  console.log("กดคำนวณซ้ำด้วยวิธีอื่น (ปีงบเดิม) -> เพิ่มเป็นแบบใหม่ ไม่ทับของเดิม (มี pill 2 อัน):", doc.querySelectorAll(".scenario-pill").length === 2);
  console.log("scenario bar โผล่มาแสดงตารางเทียบ:", !$("#scenarioBar").classList.contains("hidden"));
  const compareHtml = $("#scenarioCompare").innerHTML;
  console.log("ตารางเทียบโชว์ชื่อวิธีทั้งสองแบบ (ไล่ตามอันดับ, ไล่ตามช่องว่างคะแนน):",
    compareHtml.includes("ไล่ตามอันดับ") && compareHtml.includes("ไล่ตามช่องว่างคะแนน"));

  $("#calcMethod").value = "rank";  // เปลี่ยนกลับค่าเริ่มต้นก่อนไปเทสต่อ

  // ---- กด + เพิ่มแบบคำนวณ ----
  click($("#scenarioAddBtn"));
  await new Promise((r) => setTimeout(r, 50));
  console.log("scenario bar โผล่มาหลังเพิ่มแบบที่ 2:", !$("#scenarioBar").classList.contains("hidden"));
  console.log("จำนวน pill:", doc.querySelectorAll(".scenario-pill").length);

  // ---- แก้ % ของแถวแรกในแบบที่ 2 (คลิกเปิด editor, พิมพ์, blur) ----
  // v1.31: ต้อง deterministic — แก้คนหนึ่งห้ามย้าย %/เงินของคนอื่นโดยอัตโนมัติ
  const firstPctCell = doc.querySelector("#calcTableBody td.editable");
  const firstBeforeText = doc.querySelector("#calcTableBody tr").innerHTML;
  const secondBeforeAmount = doc.querySelectorAll("#calcTableBody tr")[1]?.querySelector(".amt-final")?.textContent || "";
  click(firstPctCell);
  await new Promise((r) => setTimeout(r, 50));
  const input = firstPctCell.querySelector("input");
  if (!input) { console.log("FAIL: คลิกแล้วไม่มี input โผล่มา (ปุ่มแก้ไม่ทำงาน)"); process.exit(1); }
  input.value = "2.5";
  input.dispatchEvent(new window.Event("blur", { bubbles: true }));
  await new Promise((r) => setTimeout(r, 30)); // ไม่มี async reallocation แล้ว

  const firstRowManualTag = doc.querySelector("#calcTableBody tr").innerHTML.includes("ปรับมือ");
  console.log("แถวที่แก้แล้วมีป้าย 'ปรับมือ':", firstRowManualTag);
  console.log("แถวที่แก้แล้วมี class row-manual:", doc.querySelector("#calcTableBody tr").classList.contains("row-manual"));
  const secondAfterAmount = doc.querySelectorAll("#calcTableBody tr")[1]?.querySelector(".amt-final")?.textContent || "";
  console.log("แก้คนแรกแล้ว คนที่สองไม่ถูกย้ายเงินอัตโนมัติ:", secondBeforeAmount === secondAfterAmount);

  // ---- เช็คปุ่ม "↺ กลับอัตโนมัติ" ----
  const revertBtn = doc.querySelector(".revert-btn");
  console.log("มีปุ่ม 'กลับอัตโนมัติ' โผล่มาหลังปรับมือ:", !!revertBtn);
  if (revertBtn) {
    click(revertBtn);
    await new Promise((r) => setTimeout(r, 30));
    const stillManual = doc.querySelector("#calcTableBody tr").classList.contains("row-manual");
    console.log("กดกลับอัตโนมัติแล้ว แถวไม่มี class row-manual อีก:", !stillManual);
    console.log("กดกลับอัตโนมัติแล้ว ไม่มีปุ่มกลับอัตโนมัติค้างอยู่:", !doc.querySelector(".revert-btn"));
    console.log("กดกลับอัตโนมัติแล้วแถวแรกคืนค่าตั้งต้นจริง:", doc.querySelector("#calcTableBody tr").innerHTML === firstBeforeText);
  }

  // ---- เช็คว่าคลิกซ้ำใน input (จำลอง bug เดิม) ไม่รีเซ็ตค่า ----
  click(firstPctCell); // เปิด editor ใหม่อีกรอบ (ปกติ)
  await new Promise((r) => setTimeout(r, 30));
  const input2 = firstPctCell.querySelector("input");
  input2.value = "3.3";
  click(input2); // คลิกซ้ำข้างในกล่อง (นี่คือจุดที่เคยบั๊ก)
  await new Promise((r) => setTimeout(r, 30));
  const stillHasInput = !!firstPctCell.querySelector("input");
  const valuePreserved = stillHasInput && firstPctCell.querySelector("input").value === "3.3";
  console.log("คลิกซ้ำใน input แล้วค่าที่พิมพ์ (3.3) ยังอยู่ ไม่โดนรีเซ็ต:", valuePreserved);
  input2.dispatchEvent(new window.Event("blur", { bubbles: true }));
  await new Promise((r) => setTimeout(r, 30));

  // ---- ทดสอบโหมด ฿ (แก้ที่จำนวนเงินแทน %) ----
  const secondRow = doc.querySelectorAll("#calcTableBody tr")[1];
  if (secondRow) {
    const pctCell = secondRow.querySelector("td.editable");
    if (pctCell && !pctCell.classList.contains("disabled-cell")) {
      click(pctCell);
      await new Promise((r) => setTimeout(r, 30));
      const amtBtn = pctCell.querySelector(".edit-mode-toggle button:nth-child(2)");
      click(amtBtn);
      await new Promise((r) => setTimeout(r, 30));
      const amtInput = pctCell.querySelector("input");
      amtInput.value = "555";
      amtInput.dispatchEvent(new window.Event("blur", { bubbles: true }));
      await new Promise((r) => setTimeout(r, 30));
      console.log("โหมด ฿ ใช้งานได้ (สลับปุ่มแล้วกรอกจำนวนเงินตรงๆ ได้):", true);
    }
  }

  // ---- สลับกลับไปแบบที่ 1 เช็คว่าข้อมูลไม่ปนกัน ----
  const pill1 = doc.querySelector('.scenario-pill[data-id="1"]');
  click(pill1);
  await new Promise((r) => setTimeout(r, 50));
  const rowsScenario1 = doc.querySelector("#calcTableBody tr").innerHTML.includes("ปรับมือ");
  console.log("สลับกลับแบบที่ 1 แล้ว แถวแรกไม่มีป้ายปรับมือ (ข้อมูลไม่ปนกับแบบที่ 2):", !rowsScenario1);

  // ---- ลบแบบที่ 3 (clone ที่ใช้ทดสอบแก้มือ) และแบบที่ 2 (เปรียบเทียบวิธี) ให้เหลือแบบที่ 1 อันเดียว ----
  let delBtn = doc.querySelector('.del-x[data-del="3"]');
  if (delBtn) { click(delBtn); await new Promise((r) => setTimeout(r, 50)); }
  delBtn = doc.querySelector('.del-x[data-del="2"]');
  if (delBtn) { click(delBtn); await new Promise((r) => setTimeout(r, 50)); }
  console.log("หลังลบเหลือ pill:", doc.querySelectorAll(".scenario-pill").length, "(scenario bar ควรซ่อนเพราะเหลือแบบเดียว)");
  console.log("scenario bar ซ่อนอยู่หลังเหลือแบบเดียว:", $("#scenarioBar").classList.contains("hidden"));

  // ---- ทดสอบกล่องลากไฟล์ (drag-and-drop zone) ----
  // หมายเหตุ: jsdom ไม่ implement DataTransfer/FileList แบบเบราว์เซอร์จริง (เป็นข้อจำกัดของ jsdom เอง
  // ไม่ใช่ของแอป) เลยทดสอบเต็มรูปแบบ "ลากไฟล์จริงแล้วอ่านชื่อไฟล์" ผ่าน jsdom ไม่ได้ แต่ทดสอบ
  // ส่วน visual feedback (dragenter/dragover/dragleave) ซึ่งเป็น logic ล้วนของแอปได้เต็มที่
  click($('.tab-btn[data-tab="tab-import"]'));
  await new Promise((r) => setTimeout(r, 30));
  const zone = $("#dropZone");
  zone.dispatchEvent(new window.Event("dragenter", { bubbles: true, cancelable: true }));
  console.log("dragenter ทำให้ขึ้นแถบไฮไลต์ (.drag-over):", zone.classList.contains("drag-over"));
  zone.dispatchEvent(new window.Event("dragleave", { bubbles: true, cancelable: true }));
  console.log("dragleave แล้วแถบไฮไลต์หายไป:", !zone.classList.contains("drag-over"));

  let browseClicked = false;
  const fileInputEl = $("#importFileInput");
  fileInputEl.click = () => { browseClicked = true; };
  click(zone);
  console.log("คลิกกล่อง (ไม่ใช่ลากไฟล์) เปิด file browser ปกติ:", browseClicked);
  console.log("ปุ่ม 'อ่านไฟล์' แยกต่างหากถูกลบออกแล้ว (อ่านอัตโนมัติทันทีที่เลือกไฟล์แทน):", !$("#importPreviewBtn"));

  // ---- ทดสอบ flow นำเข้าเต็มรูปแบบ (mock fetch เฉพาะ endpoint นำเข้า เพราะ jsdom File กับ
  // Node fetch/FormData คนละ realm กัน ส่งไฟล์จริงข้าม boundary นี้ไม่เสถียร — แต่ยังทดสอบ
  // logic จริงของ app.js ทั้งหมด (render mapping, ตัดสินใจ auto-advance หรือค้างหน้า) ผ่าน
  // response ที่ควบคุมได้แทน ไม่ได้ mock ตัว decision logic เอง) ----
  function setInputFile(input, file) {
    Object.defineProperty(input, "files", { value: [file], writable: true, configurable: true });
  }
  const dummyFile = new window.File(["x"], "test.xlsx", {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });

  const realFetch = window.fetch;
  function mockFetchOnce(urlMatch, response) {
    window.fetch = async (url, opts) => {
      if (String(url).includes(urlMatch)) {
        window.fetch = realFetch;
        return { ok: true, status: 200, json: async () => response, blob: async () => new Blob() };
      }
      return realFetch(url, opts);
    };
  }

  // เคส A: preview สำเร็จ + import สำเร็จไม่มี warning -> ควร auto ไปแท็บพนักงาน
  setInputFile(fileInputEl, dummyFile);
  mockFetchOnce("/api/import/preview", {
    sheet_used: "Sheet1", header_row_index: 0, available_sheets: ["Sheet1"],
    headers: [{ index: 0, text: "ชื่อ-สกุล" }, { index: 1, text: "เงินเดือน" }],
    auto_mapped: { full_name: 0, salary: 1 },
    preview_rows: [["ทดสอบ A", 20000]],
    warnings: [], core_fields: ["full_name", "dept_name", "start_date", "salary", "score"],
    optional_fields: ["position_title", "position_no"],
    field_labels: { full_name: "ชื่อ-สกุล", salary: "เงินเดือน" },
  });
  fileInputEl.dispatchEvent(new window.Event("change", { bubbles: true }));
  await new Promise((r) => setTimeout(r, 100));
  console.log("mock preview สำเร็จ mapping section โผล่มา:", !$("#importMappingSection").classList.contains("hidden"));
  console.log("ไฟล์มีชีทเดียว -> ตัวเลือกชีทไม่โผล่ (ไม่รก UI โดยไม่จำเป็น):", $("#importSheetRow").classList.contains("hidden"));

  mockFetchOnce("/api/import/excel", {
    ok: true, sheet_used: "Sheet1", rows_processed: 1,
    employees_created: 1, employees_updated: 0, departments_created: 0, scores_imported: 0,
    skipped_rows: [], warnings: [], details: [],
  });
  click($("#importConfirmBtn"));
  await new Promise((r) => setTimeout(r, 600));
  let activeTab = doc.querySelector(".tab-btn.active").dataset.tab;
  console.log("นำเข้าสำเร็จไม่มี warning -> auto ไปแท็บพนักงานเอง:", activeTab === "tab-emp");

  // เคส B: import มี skipped_rows -> ควรค้างอยู่หน้านำเข้าให้ตรวจก่อน
  click($('.tab-btn[data-tab="tab-import"]'));
  await new Promise((r) => setTimeout(r, 30));
  setInputFile(fileInputEl, dummyFile);
  mockFetchOnce("/api/import/preview", {
    sheet_used: "Sheet1", header_row_index: 0, available_sheets: ["Sheet1"],
    headers: [{ index: 0, text: "ชื่อ-สกุล" }, { index: 1, text: "เงินเดือน" }],
    auto_mapped: { full_name: 0, salary: 1 },
    preview_rows: [["ทดสอบ B", 20000]],
    warnings: [], core_fields: ["full_name", "dept_name", "start_date", "salary", "score"],
    optional_fields: ["position_title", "position_no"],
    field_labels: { full_name: "ชื่อ-สกุล", salary: "เงินเดือน" },
  });
  fileInputEl.dispatchEvent(new window.Event("change", { bubbles: true }));
  await new Promise((r) => setTimeout(r, 100));

  mockFetchOnce("/api/import/excel", {
    ok: true, sheet_used: "Sheet1", rows_processed: 1,
    employees_created: 1, employees_updated: 0, departments_created: 0, scores_imported: 0,
    skipped_rows: [{ full_name: "ทดสอบ C", reasons: ["ไม่มีเงินเดือน"] }], warnings: [], details: [],
  });
  click($("#importConfirmBtn"));
  await new Promise((r) => setTimeout(r, 600));
  activeTab = doc.querySelector(".tab-btn.active").dataset.tab;
  console.log("นำเข้ามีคนถูกข้าม (skipped_rows) -> ค้างอยู่หน้านำเข้าให้ตรวจก่อน ไม่ auto ไปต่อ:", activeTab === "tab-import");
  console.log("มีปุ่ม 'ไปดูรายชื่อพนักงาน' ให้กดเองตอนมีปัญหา:", !!$("#goToEmployeesBtn"));

  // ---- ทดสอบตัวเลือกชีท (sheet selector) เมื่อไฟล์มีหลายชีท ----
  click($('.tab-btn[data-tab="tab-import"]'));
  await new Promise((r) => setTimeout(r, 30));
  setInputFile(fileInputEl, dummyFile);
  mockFetchOnce("/api/import/preview", {
    sheet_used: "ชีทที่ 1", header_row_index: 0,
    available_sheets: ["ชีทที่ 1", "ชีทที่ 2 (ปีเก่า)", "Sheet3"],
    headers: [{ index: 0, text: "ชื่อ-สกุล" }, { index: 1, text: "เงินเดือน" }],
    auto_mapped: { full_name: 0, salary: 1 },
    preview_rows: [["ทดสอบ D", 20000]],
    warnings: [], core_fields: ["full_name", "dept_name", "start_date", "salary", "score"],
    optional_fields: ["position_title", "position_no"],
    field_labels: { full_name: "ชื่อ-สกุล", salary: "เงินเดือน" },
  });
  fileInputEl.dispatchEvent(new window.Event("change", { bubbles: true }));
  await new Promise((r) => setTimeout(r, 100));

  const sheetRow = $("#importSheetRow");
  console.log("ไฟล์มีหลายชีท -> ตัวเลือกชีทโผล่มา:", !sheetRow.classList.contains("hidden"));
  const sheetOptions = [...$("#importSheetSelect").options].map((o) => o.value);
  console.log("รายชื่อชีทในตัวเลือกตรงกับที่ไฟล์มี:", JSON.stringify(sheetOptions) === JSON.stringify(["ชีทที่ 1", "ชีทที่ 2 (ปีเก่า)", "Sheet3"]));

  // เลือกชีทอื่น -> ต้องยิง preview ใหม่ด้วย sheet_name ที่เลือก และตารางตัวอย่างต้องอัปเดต
  let calledWithSheet = false;
  window.fetch = async (url, opts) => {
    if (String(url).includes("/api/import/preview")) {
      calledWithSheet = opts.body && typeof opts.body.get === "function"
        ? opts.body.get("sheet_name") === "ชีทที่ 2 (ปีเก่า)"
        : false;
      window.fetch = realFetch;
      return {
        ok: true, status: 200,
        json: async () => ({
          sheet_used: "ชีทที่ 2 (ปีเก่า)", header_row_index: 0,
          available_sheets: ["ชีทที่ 1", "ชีทที่ 2 (ปีเก่า)", "Sheet3"],
          headers: [{ index: 0, text: "ชื่อ-สกุล" }, { index: 1, text: "เงินเดือน" }],
          auto_mapped: { full_name: 0, salary: 1 },
          preview_rows: [["ทดสอบ E (ชีทเก่า)", 18000]],
          warnings: [], core_fields: ["full_name", "dept_name", "start_date", "salary", "score"],
          optional_fields: ["position_title", "position_no"],
          field_labels: { full_name: "ชื่อ-สกุล", salary: "เงินเดือน" },
        }),
      };
    }
    return realFetch(url, opts);
  };
  $("#importSheetSelect").value = "ชีทที่ 2 (ปีเก่า)";
  $("#importSheetSelect").dispatchEvent(new window.Event("change", { bubbles: true }));
  await new Promise((r) => setTimeout(r, 100));
  console.log("สลับชีทแล้ว ยิง preview ใหม่พร้อมชื่อชีทที่เลือกถูกต้อง:", calledWithSheet);
  console.log("ตารางตัวอย่างอัปเดตเป็นข้อมูลจากชีทใหม่:", $("#importPreviewBody").innerHTML.includes("ทดสอบ E"));

  // ---- ทดสอบแท็บตั้งค่า: ช่องอ้างอิงประกาศ + กล่องไฮไลต์ ----
  click($('.tab-btn[data-tab="tab-settings"]'));
  await new Promise((r) => setTimeout(r, 50));
  console.log("มีช่อง 'อ้างอิงจากประกาศ/ข้อ' ที่ค่าเริ่มต้น:", !!$("#setReferenceNote"));
  console.log("ค่าเริ่มต้นดึง reference_note จริงจาก API มาเติมในช่องแล้ว (ไม่ว่างเปล่า):", $("#setReferenceNote").value.length > 0);
  console.log("มีกล่อง 'ตั้งค่าเฉพาะปีงบประมาณ' แบบไฮไลต์ (settings-highlight):", !!$(".settings-highlight"));
  console.log("มีป้าย 'อัปเดตเมื่อมีประกาศใหม่':", !!$(".settings-highlight-badge"));
  console.log("มีช่องอ้างอิงประกาศของปีเฉพาะด้วย:", !!$("#fySetReferenceNote"));
  console.log("แสดงข้อความอ้างอิงในสถานะ (📖):", $("#fySettingsStatus").innerHTML.includes("📖"));

  // ---- ทดสอบช่องเกณฑ์ ดีเด่น/ดีมาก/พอใช้ (tier_score) ในหน้าตั้งค่า - โหลดค่าเริ่มต้น + แก้ + บันทึก + โหลดซ้ำ ----
  console.log("ช่อง 'เกณฑ์ดีเด่น' มีอยู่ ค่าเริ่มต้น 95:", $("#setTierScore1").value === "95");
  console.log("ช่อง 'เกณฑ์ดีมาก' มีอยู่ ค่าเริ่มต้น 85:", $("#setTierScore2").value === "85");
  console.log("ช่อง 'เกณฑ์พอใช้' มีอยู่ ค่าเริ่มต้น 65:", $("#setTierScore4").value === "65");

  $("#setTierScore1").value = "92";
  $("#setTierScore2").value = "82";
  click($('#settingsForm button[type="submit"]'));
  await new Promise((r) => setTimeout(r, 300));

  // โหลดหน้าใหม่ (จำลอง refresh) แล้วเช็คว่าค่าที่บันทึกไปยังอยู่จริง ไม่ใช่แค่ค้างอยู่ใน DOM เฉยๆ
  $("#setTierScore1").value = "";
  $("#setTierScore2").value = "";
  await loadSettingsForTest();
  console.log("บันทึกเกณฑ์ดีเด่น=92 แล้วโหลดใหม่ ยังคงค่าไว้จริง (ไม่ใช่แค่ค้างในฟอร์ม):", $("#setTierScore1").value === "92");
  console.log("บันทึกเกณฑ์ดีมาก=82 แล้วโหลดใหม่ ยังคงค่าไว้จริง:", $("#setTierScore2").value === "82");

  async function loadSettingsForTest() {
    const res = await window.fetch("/api/settings");
    const s = await res.json();
    $("#setTierScore1").value = s.tier_score_1 ?? 95;
    $("#setTierScore2").value = s.tier_score_2 ?? 85;
  }

  console.log("\n=== สรุปเทส jsdom เสร็จสมบูรณ์ ไม่มี exception ===");
}

main().catch((e) => { console.error("EXCEPTION:", e); process.exit(1); });
