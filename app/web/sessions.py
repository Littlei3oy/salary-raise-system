# -*- coding: utf-8 -*-
"""นับว่ายังมีแท็บของโปรแกรมเปิดอยู่กี่แท็บ (มาตรฐาน local-webapp §7.5)

นับตาม session id ของแต่ละแท็บ ไม่ใช่จำนวน WebSocket (reconnect ไม่นับซ้ำ)
- WebSocket เปิดอยู่ = มีชีวิต
- polling (WebSocket ถูกบล็อก) = มีชีวิตถ้า ping ภายใน ttl
- แท็บปิด (pagehide -> sendBeacon) = ตัดออกทันที ไม่ต้องรอ ttl
"""


class SessionRegistry:
    def __init__(self, ttl: float) -> None:
        self._ws: dict[str, int] = {}
        self._seen: dict[str, float] = {}
        self._ttl = ttl

    def ws_open(self, sid: str) -> None:
        self._ws[sid] = self._ws.get(sid, 0) + 1

    def ws_close(self, sid: str) -> None:
        n = self._ws.get(sid, 1) - 1
        if n <= 0:
            self._ws.pop(sid, None)
        else:
            self._ws[sid] = n

    def touch(self, sid: str, now: float) -> None:
        self._seen[sid] = now

    def close(self, sid: str) -> None:
        self._ws.pop(sid, None)
        self._seen.pop(sid, None)

    def count(self, now: float) -> int:
        alive = set(self._ws) | {s for s, t in self._seen.items() if now - t < self._ttl}
        return len(alive)
