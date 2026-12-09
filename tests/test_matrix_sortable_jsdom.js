const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const BASE = process.argv[2] || "http://127.0.0.1:8810";

async function main() {
  const html = fs.readFileSync(path.join(__dirname, "..", "app/web/static/index.html"), "utf8")
    .replace('<link rel="stylesheet" href="/static/styles.css">', "");
  const dom = new JSDOM(html, { url: BASE + "/", runScripts: "dangerously", resources: "usable", pretendToBeVisual: true });
  const { window } = dom;
  window.fetch = (url, opts) => fetch(new URL(url, BASE), opts);
  window.WebSocket = class { constructor() {} send() {} close() {} };
  window.alert = () => {};
  window.confirm = () => true;
  window.DataTransfer = class { constructor() { this.items = { add: (f) => { this._file = f; } }; } get files() { return this._file ? [this._file] : []; } };
  window.IntersectionObserver = class { constructor() {} observe() {} unobserve() {} disconnect() {} };

  const heartbeatSrc = fs.readFileSync(path.join(__dirname, "..", "app/web/static/js/heartbeat.js"), "utf8");
  const appSrc = fs.readFileSync(path.join(__dirname, "..", "app/web/static/js/app.js"), "utf8");

  await new Promise((resolve) => {
    window.document.addEventListener("DOMContentLoaded", () => setTimeout(resolve, 500));
    const s1 = window.document.createElement("script"); s1.textContent = heartbeatSrc; window.document.body.appendChild(s1);
    const s2 = window.document.createElement("script"); s2.textContent = appSrc; window.document.body.appendChild(s2);
    window.document.dispatchEvent(new window.Event("DOMContentLoaded", { bubbles: true, cancelable: true }));
  });

  const doc = window.document;
  const $ = (sel) => doc.querySelector(sel);
  const click = (el) => el.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));

  click($('[data-tab="tab-calc"]'));
  await new Promise((r) => setTimeout(r, 300));
  const activeYearSel = $("#activeFiscalYearSelect");
  if (activeYearSel && activeYearSel.options.length > 1) {
    activeYearSel.value = activeYearSel.options[1].value;
    activeYearSel.dispatchEvent(new window.Event("change", { bubbles: true }));
    await new Promise((r) => setTimeout(r, 300));
  }
  click($("#calcRunBtn"));
  await new Promise((r) => setTimeout(r, 400));

  const namesInOrder = () => Array.from(doc.querySelectorAll(".scenario-matrix-table tbody tr td:nth-child(2) strong")).map((el) => el.textContent.trim());
  console.log("Matrix ก่อนคลิก (ค่าเริ่มต้น เรียงตามตำแหน่งเลขที่):", namesInOrder());

  const scoreLabel = $('.scenario-matrix-table thead span[data-sort-key="final_score"]');
  console.log('มี span[data-sort-key="final_score"] จริง:', !!scoreLabel);
  if (scoreLabel) {
    click(scoreLabel);
    await new Promise((r) => setTimeout(r, 200));
    console.log("หลังคลิก 'คะแนน' (asc):", namesInOrder(), "| class:", scoreLabel.className);
    click(scoreLabel);
    await new Promise((r) => setTimeout(r, 200));
    console.log("คลิกซ้ำ (desc):", namesInOrder(), "| class:", scoreLabel.className);
    click(scoreLabel);
    await new Promise((r) => setTimeout(r, 200));
    console.log("คลิกครั้งที่ 3 (ควรกลับไปลำดับเริ่มต้น = ตำแหน่งเลขที่):", namesInOrder(), "| class:", scoreLabel.className);
  }

  window.close();
}

main().catch((e) => { console.error("ERR", e); process.exit(1); });
