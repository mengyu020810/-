#!/usr/bin/env python3
"""Bingo 双人联机对战 —— 零依赖 HTTP 服务端。

规则：
  每人一块 N×N 棋盘，随机排列 1..N²。
  轮流叫号（数字全局只能叫一次）。
  你叫的数字，会点亮【对方】棋盘上的那一格。
  先让对方棋盘连成 M 条线的人获胜。
  每个人只能看到自己的棋盘。
"""

import json
import os
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HOST = "127.0.0.1"
PORT = int(os.environ.get("BINGO_PORT", "8100"))
BASE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(BASE, "index.html")

DEFAULT_N = 4
DEFAULT_TARGET = 2
MIN_N, MAX_N = 3, 7
MIN_T, MAX_T = 1, 6


def perm(n):
    arr = list(range(1, n * n + 1))
    random.shuffle(arr)
    return arr


class Game:
    def __init__(self):
        self.lock = threading.RLock()
        self.n = DEFAULT_N
        self.target = DEFAULT_TARGET
        self.rules = {"row": True, "col": True, "diag": True}
        self.roles = {}                       # pid -> "A" / "B"
        self.last_seen = {}                   # pid -> 最后一次心跳时间
        self.ready = {"A": False, "B": False}
        self.started = False
        self.scores = {"A": 0, "B": 0}
        self.version = 0
        self.win_cells = []
        self._new_round()

    def _deal(self):
        self.boards = {"A": perm(self.n), "B": perm(self.n)}
        self.called = []
        self.win_cells = []

    def _new_round(self):
        self._deal()
        self.turn = "A"
        self.over = False
        self.winner = None
        self.started = False
        self.ready = {"A": False, "B": False}
        self.version += 1

    # ---------- 在场检测 / 离开 ----------
    STALE_SECONDS = 20

    def _touch(self, pid):
        self.last_seen[pid] = time.time()

    def _drop(self, pid):
        """把一个玩家移出房间，并重开一局。"""
        self.roles.pop(pid, None)
        self.last_seen.pop(pid, None)
        if not self.roles:
            self.scores = {"A": 0, "B": 0}
        self._new_round()

    def _cleanup_stale(self):
        now = time.time()
        stale = [p for p, t in list(self.last_seen.items())
                 if p in self.roles and now - t > self.STALE_SECONDS]
        for p in stale:
            self._drop(p)
        return stale

    def leave(self, pid):
        with self.lock:
            if pid in self.roles:
                self._drop(pid)
                self.version += 1
                return {"ok": True, "left": True}
            return {"ok": True, "left": False}

    # ---------- 加入 ----------
    def join(self, pid):
        with self.lock:
            self._cleanup_stale()
            self._touch(pid)
            if pid in self.roles:
                return self.roles[pid]
            taken = set(self.roles.values())
            for r in ("A", "B"):
                if r not in taken:
                    self.roles[pid] = r
                    # 新玩家加入 → 重新发牌，避免沿用上一局的残局
                    self._new_round()
                    return r
            return None

    # ---------- 准备 ----------
    def _both_present(self):
        return set(self.roles.values()) == {"A", "B"}

    def set_ready(self, pid, ready=True):
        with self.lock:
            role = self.roles.get(pid)
            if role is None:
                return {"ok": False, "error": "还没有加入游戏"}
            if not self._both_present():
                return {"ok": False, "error": "等待对手加入"}
            if self.over:
                return {"ok": False, "error": "本局已结束，请点「再来一局」"}
            self.ready[role] = bool(ready)
            if self.ready["A"] and self.ready["B"]:
                self._deal()
                self.started = True
                self.turn = "A"
                self.over = False
                self.winner = None
                self.version += 1
                return {"ok": True, "started": True}
            self.version += 1
            return {"ok": True, "started": False}

    # ---------- 内部计算 ----------
    def _called_nums(self):
        return {c["num"] for c in self.called}

    def _marked_nums(self, role):
        """自己棋盘上被点亮的数字 = 对方叫过的数字。"""
        opp = "B" if role == "A" else "A"
        return {c["num"] for c in self.called if c["by"] == opp}

    def _line_indexes(self):
        n = self.n
        lines = []
        if self.rules["row"]:
            for r in range(n):
                lines.append([r * n + c for c in range(n)])
        if self.rules["col"]:
            for c in range(n):
                lines.append([r * n + c for r in range(n)])
        if self.rules["diag"]:
            lines.append([i * n + i for i in range(n)])
            lines.append([i * n + (n - 1 - i) for i in range(n)])
        return lines

    def _completed(self, role):
        marked = self._marked_nums(role)
        board = self.boards[role]
        count = 0
        cells = set()
        for line in self._line_indexes():
            if all(board[i] in marked for i in line):
                count += 1
                cells.update(line)
        return count, sorted(cells)

    # ---------- 叫号 ----------
    def call(self, pid, num):
        with self.lock:
            role = self.roles.get(pid)
            if role is None:
                return {"ok": False, "error": "还没有加入游戏"}
            if self.over:
                return {"ok": False, "error": "本局已经结束"}
            if not self.started:
                return {"ok": False, "error": "双方都准备后才能开始"}
            if self.turn != role:
                return {"ok": False, "error": "现在不是你的回合"}
            if not isinstance(num, int) or not (1 <= num <= self.n * self.n):
                return {"ok": False, "error": f"请输入 1~{self.n * self.n} 的数字"}
            if num in self._called_nums():
                return {"ok": False, "error": f"数字 {num} 已经被叫过了"}

            defender = "B" if role == "A" else "A"
            self.called.append({"num": num, "by": role})

            count, cells = self._completed(defender)
            if count >= self.target:
                self.over = True
                self.winner = role
                self.scores[role] += 1
                self.win_cells = cells
            else:
                self.turn = defender
            self.version += 1
            return {"ok": True}

    # ---------- 设置 / 重开 ----------
    def config(self, pid, n, target):
        with self.lock:
            if pid not in self.roles:
                return {"ok": False, "error": "还没有加入游戏"}
            if not (MIN_N <= n <= MAX_N):
                return {"ok": False, "error": f"规格只能在 {MIN_N}~{MAX_N} 之间"}
            if not (MIN_T <= target <= MAX_T):
                return {"ok": False, "error": f"获胜线数只能在 {MIN_T}~{MAX_T} 之间"}
            self.n = n
            self.target = target
            self._new_round()
            return {"ok": True}

    def restart(self, pid):
        with self.lock:
            if pid not in self.roles:
                return {"ok": False, "error": "还没有加入游戏"}
            self._new_round()
            return {"ok": True}

    # ---------- 状态（按人裁剪） ----------
    def state(self, pid):
        with self.lock:
            self._cleanup_stale()
            self._touch(pid)
            role = self.roles.get(pid)
            if role is None:
                return {
                    "role": None,
                    "full": len(self.roles) >= 2,
                    "players": len(self.roles),
                    "version": self.version,
                }
            opp = "B" if role == "A" else "A"
            marked = self._marked_nums(role)
            board = self.boards[role]
            done, cells = self._completed(role)
            out = {
                "role": role,
                "opponent": opp,
                "n": self.n,
                "target": self.target,
                "board": board,
                "marked": [x in marked for x in board],
                "done_lines": done,
                "turn": self.turn,
                "over": self.over,
                "winner": self.winner,
                "called": [c["num"] for c in self.called],
                "scores": self.scores,
                "opponentJoined": opp in self.roles.values(),
                "started": self.started,
                "ready": self.ready,
                "myReady": self.ready.get(role, False),
                "oppReady": self.ready.get(opp, False),
                "bothPresent": self._both_present(),
                "version": self.version,
            }
            # 只有输的一方需要知道是哪几格连成了线（那是自己的棋盘）
            if self.over and self.winner != role:
                out["winCells"] = cells
            return out


GAME = Game()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            try:
                with open(INDEX, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            except FileNotFoundError:
                self._send(500, "index.html not found", "text/plain; charset=utf-8")
        elif path == "/state":
            qs = parse_qs(urlparse(self.path).query)
            pid = (qs.get("pid") or [""])[0]
            self._send(200, json.dumps(GAME.state(pid), ensure_ascii=False))
        elif path == "/health":
            self._send(200, json.dumps({"ok": True, "players": len(GAME.roles)}))
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            payload = {}

        path = urlparse(self.path).path
        pid = payload.get("pid") or ""

        if path == "/join":
            role = GAME.join(pid)
            self._send(200, json.dumps({"role": role, "full": role is None}, ensure_ascii=False))
        elif path == "/leave":
            result = GAME.leave(pid)
            self._send(200, json.dumps(result, ensure_ascii=False))
        elif path == "/action":
            typ = payload.get("type")
            if typ == "call":
                result = GAME.call(pid, payload.get("num"))
            elif typ == "ready":
                result = GAME.set_ready(pid, payload.get("ready", True))
            elif typ == "restart":
                result = GAME.restart(pid)
            elif typ == "config":
                try:
                    n = int(payload.get("n"))
                    target = int(payload.get("target"))
                except (TypeError, ValueError):
                    result = {"ok": False, "error": "参数不合法"}
                else:
                    result = GAME.config(pid, n, target)
            else:
                result = {"ok": False, "error": "未知操作"}
            self._send(200, json.dumps(result, ensure_ascii=False))
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")

    def log_message(self, fmt, *args):
        pass


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    print(f"Bingo server on http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
