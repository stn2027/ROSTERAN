"""A small Hikvision terminal for tests: real HTTP, digest auth, paging and account lockout.

Run by hand to try the app without a device:  python tests/hik_simulator.py 0.0.0.0 8085
Login: operator / Uji12345. Any PUT or DELETE is recorded in ``writes`` (must stay empty).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WIB = timezone(timedelta(hours=7))
REALM, NONCE = "IP Camera(UJI)", "a1b2c3d4e5f6"


def md5(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()


class Simulator:
    def __init__(self, host: str = "127.0.0.1", port: int = 0, username: str = "operator", password: str = "Uji12345",
                 max_page: int = 30, reject_large_page: bool = False, people: int = 12, days: int = 40,
                 now: datetime | None = None):
        self.username, self.password = username, password
        self.max_page, self.reject_large_page = max_page, reject_large_page
        self.failed_logins = 0
        self.max_failed = 5
        self.requests: list[tuple[str, str]] = []
        self.writes: list[tuple[str, str]] = []
        self.now = (now or datetime.now(WIB)).astimezone(WIB).replace(microsecond=0)
        self.users = [
            {"employeeNo": str(1001 + i), "name": f"Karyawan {i + 1}", "userType": "normal", "localUIRight": i == 0,
             "Valid": {"enable": True}, "numOfCard": i % 2, "numOfFP": 1, "numOfFace": 1}
            for i in range(people)
        ]
        self.events: list[dict] = []
        for back in range(days, -1, -1):
            day = self.now.replace(hour=0, minute=0, second=0) - timedelta(days=back)
            for i, u in enumerate(self.users):
                self.add(day + timedelta(hours=7, minutes=40 + i, seconds=i), 75, u["employeeNo"], attendanceStatus="checkIn")
                self.add(day + timedelta(hours=17, minutes=5 + i), 38, u["employeeNo"], attendanceStatus="checkOut")
            self.add(day + timedelta(hours=9), 76, "")  # unknown face
            self.add(day + timedelta(hours=9, minutes=1), 21, "")  # door unlocked
        self.server = ThreadingHTTPServer((host, port), self._handler())
        self.port = self.server.server_address[1]

    def add(self, t: datetime, minor: int, employee: str, **extra) -> None:
        if t > self.now:
            return
        self.events.append({"major": 5, "minor": minor, "time": t.isoformat(), "employeeNoString": employee,
                            "name": "", "cardNo": "", "doorNo": 1, "currentVerifyMode": "faceOrFpOrCardOrPw",
                            "serialNo": len(self.events) + 1, **extra})

    def start(self) -> "Simulator":
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    __enter__ = start

    def __exit__(self, *exc) -> None:
        self.stop()

    # -------------------------------------------------------------- answers

    def page(self, rows: list, cond: dict, list_key: str) -> dict:
        pos = cond["searchResultPosition"]
        chunk = rows[pos:pos + min(cond["maxResults"], self.max_page)]
        status = "NO MATCH" if not rows else "MORE" if pos + len(chunk) < len(rows) else "OK"
        out = {"searchID": cond["searchID"], "responseStatusStrg": status, "numOfMatches": len(chunk),
               "totalMatches": len(rows)}
        if chunk:
            out[list_key] = chunk
        return out

    def answer(self, path: str, body: dict | None):
        if path == "/ISAPI/System/deviceInfo":
            return ('<?xml version="1.0" encoding="UTF-8"?><DeviceInfo version="2.0" xmlns="http://www.isapi.org/ver20/XMLSchema">'
                    "<deviceName>Terminal Uji</deviceName><model>DS-K1T-UJI</model><serialNumber>DS-K1T-UJI00000001</serialNumber>"
                    "<macAddress>02:00:00:00:00:aa</macAddress><firmwareVersion>V0.0.1</firmwareVersion>"
                    "<firmwareReleasedDate>build 000000</firmwareReleasedDate><deviceType>ACS</deviceType></DeviceInfo>")
        if path == "/ISAPI/System/time":
            return (f'<?xml version="1.0"?><Time xmlns="http://www.isapi.org/ver20/XMLSchema"><timeMode>NTP</timeMode>'
                    f"<localTime>{datetime.now(WIB).replace(microsecond=0).isoformat()}</localTime><timeZone>CST-7:00:00</timeZone></Time>")
        if path == "/ISAPI/AccessControl/UserInfo/Count":
            return {"UserInfoCount": {"userNumber": len(self.users)}}
        if path == "/ISAPI/AccessControl/UserInfo/Search":
            return {"UserInfoSearch": self.page(self.users, body["UserInfoSearchCond"], "UserInfo")}
        if path == "/ISAPI/AccessControl/AcsEventTotalNum":
            return {"AcsEventTotalNum": {"totalNum": len(self.events)}}
        if path == "/ISAPI/AccessControl/AcsEvent":
            cond = body["AcsEventCond"]
            if self.reject_large_page and cond["maxResults"] > 10:
                return None
            lo, hi = datetime.fromisoformat(cond["startTime"]), datetime.fromisoformat(cond["endTime"])
            rows = [e for e in self.events if e["major"] == cond["major"] and lo <= datetime.fromisoformat(e["time"]) <= hi]
            return {"AcsEvent": self.page(rows, cond, "InfoList")}
        return None

    def _handler(sim):  # noqa: N805
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            wbufsize = -1  # one packet per answer, no delayed-ACK stall

            def log_message(self, *a):
                pass

            def _send(self, code: int, data, headers: dict | None = None):
                raw = (data if isinstance(data, str) else json.dumps(data)).encode()
                self.send_response(code)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Type", "application/xml" if isinstance(data, str) else "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _login_ok(self) -> bool:
                p = dict(re.findall(r'(\w+)="?([^",]+)"?', self.headers["Authorization"]))
                ha1 = md5(f"{sim.username}:{REALM}:{sim.password}")
                ha2 = md5(f"{self.command}:{p['uri']}")
                good = md5(f"{ha1}:{NONCE}:{p['nc']}:{p['cnonce']}:{p['qop']}:{ha2}")
                return p["uri"] == self.path and p["username"] == sim.username and p["response"] == good

            def _handle(self):
                path = self.path.split("?")[0]
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                sim.requests.append((self.command, path))
                if self.command in ("PUT", "DELETE"):
                    sim.writes.append((self.command, path))
                challenge = {"WWW-Authenticate": f'Digest qop="auth", realm="{REALM}", nonce="{NONCE}", algorithm=MD5'}
                if "Authorization" not in self.headers:
                    return self._send(401, "<userCheck><statusValue>401</statusValue></userCheck>", challenge)
                if sim.failed_logins >= sim.max_failed or not self._login_ok():
                    sim.failed_logins += 1
                    left = max(sim.max_failed - sim.failed_logins, 0)
                    status = "unlock" if left else "locked"
                    return self._send(401, f"<userCheck><statusValue>401</statusValue><lockStatus>{status}</lockStatus>"
                                           f"<unlockTime>{0 if left else 1800}</unlockTime><retryLoginTime>{left}</retryLoginTime></userCheck>", challenge)
                sim.failed_logins = 0
                out = sim.answer(path, json.loads(raw) if raw else None)
                if out is None:
                    return self._send(400, {"statusCode": 6, "statusString": "Invalid Content", "subStatusCode": "badParameters"})
                self._send(200, out)

            do_GET = do_POST = do_PUT = do_DELETE = _handle

        return Handler


if __name__ == "__main__":
    s = Simulator(host=sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1", port=int(sys.argv[2]) if len(sys.argv) > 2 else 8085)
    print(f"Simulator Hikvision di port {s.port}", flush=True)
    s.server.serve_forever()
