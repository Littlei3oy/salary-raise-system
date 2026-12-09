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

  click($('[data-tab="tab-emp"]'));
  await new Promise((r) => setTimeout(r, 300));

  const names = () => Array.from(doc.querySelectorAll("#empTableBody tr td:nth-child(2)")).map((td) => td.textContent.trim());
  console.log("ก่อนคลิกเรียง (ควรเรียงตามตำแหน่งเลขที่ 1,2,3 = เอ,บี,ซี):", names());

  const nameHeader = $('#empTable th[data-sort-key="full_name"]');
  console.log("มี th[data-sort-key=full_name] จริง:", !!nameHeader);
  click(nameHeader);
  await new Promise((r) => setTimeout(r, 200));
  console.log("หลังคลิกหัว ชื่อ-สกุล (asc):", names(), "| class:", nameHeader.className);

  click(nameHeader);
  await new Promise((r) => setTimeout(r, 200));
  console.log("คลิกซ้ำ (desc):", names(), "| class:", nameHeader.className);

  const posHeader = $('#empTable th[data-sort-key="position_no"]');
  click(posHeader);
  await new Promise((r) => setTimeout(r, 200));
  console.log("คลิก ตำแหน่งเลขที่ กลับมา (asc):", names());

  window.close();
}

main().catch((e) => { console.error("ERR", e); process.exit(1); });
