// heartbeat.js — ใช้ซ้ำได้ทุกโปรเจกต์ที่ตามแพทเทิร์นนี้ ไม่ต้องแก้อะไร
// หน้าที่: บอก server ว่า tab นี้ยังเปิดอยู่ (ผ่าน WebSocket) เพื่อให้ watchdog ฝั่ง main.py
// รู้ว่าเมื่อไหร่ไม่มี tab เปิดอยู่แล้วจะได้ปิดโปรแกรมเองได้
(function () {
  const PING_INTERVAL_MS = 15000;
  const RECONNECT_DELAY_MS = 1000;
  const MAX_RECONNECT_ATTEMPTS = 5;
  const POLL_INTERVAL_MS = 15000;

  let ws = null;
  let pingTimer = null;
  let reconnectAttempts = 0;
  let usingPolling = false;
  let pollFailCount = 0;

  function els() {
    return {
      modal: document.getElementById("serverDownModal"),
      status: document.getElementById("serverDownStatus"),
      btn: document.getElementById("serverDownReloadBtn"),
    };
  }

  function showModal() {
    const { modal } = els();
    if (modal) modal.classList.remove("hidden");
  }

  function hideModal() {
    const { modal, status, btn } = els();
    if (modal) modal.classList.add("hidden");
    if (status) status.textContent = "กำลังพยายามเชื่อมต่อใหม่…";
    if (btn) btn.disabled = false;
  }

  function wsUrl() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    return proto + "//" + location.host + "/ws/heartbeat";
  }

  function connectWebSocket() {
    try {
      ws = new WebSocket(wsUrl());
    } catch (e) {
      startPolling();
      return;
    }

    ws.addEventListener("open", () => {
      reconnectAttempts = 0;
      hideModal();
      clearInterval(pingTimer);
      pingTimer = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          try { ws.send("ping"); } catch (e) { /* ignore */ }
        }
      }, PING_INTERVAL_MS);
    });

    ws.addEventListener("close", () => {
      clearInterval(pingTimer);
      reconnectAttempts += 1;
      if (reconnectAttempts <= MAX_RECONNECT_ATTEMPTS) {
        setTimeout(connectWebSocket, RECONNECT_DELAY_MS);
      } else if (!usingPolling) {
        startPolling();
      }
    });

    ws.addEventListener("error", () => {
      // ปล่อยให้ event 'close' เป็นคนจัดการ reconnect/fallback ต่อ
    });
  }

  function startPolling() {
    if (usingPolling) return;
    usingPolling = true;
    setInterval(async () => {
      try {
        const res = await fetch("/api/heartbeat", { method: "POST" });
        if (!res.ok) throw new Error("bad status " + res.status);
        pollFailCount = 0;
        hideModal();
      } catch (e) {
        pollFailCount += 1;
        if (pollFailCount >= 2) showModal();
      }
    }, POLL_INTERVAL_MS);
  }

  function setupCloseButton() {
    const { btn, status } = els();
    if (!btn) return;
    btn.addEventListener("click", () => {
      window.close();
      // เบราว์เซอร์อนุญาตให้ script ปิด tab ตัวเองได้ก็ต่อเมื่อ tab นั้น "ไม่มี history อื่น" เท่านั้น
      // ถ้าปิดไม่ได้จะไม่มี error ให้ catch ตรงๆ ต้องเดาผลลัพธ์โดยรอดูว่า tab ยังเปิดอยู่หลังเรียกหรือไม่
      setTimeout(() => {
        if (status) status.textContent = "เบราว์เซอร์ไม่อนุญาตให้ปิด tab นี้อัตโนมัติ — กรุณาปิดเองได้เลย";
        if (btn) btn.disabled = true;
      }, 300);
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    setupCloseButton();
    connectWebSocket();
  });
})();
