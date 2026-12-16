"""联机 PK（netplay）：最小 TCP 同步，用于两台电脑各自跑同一 seed 的 PvP。

设计取舍：
- 不在网络上同步每一步点击（复杂、易延迟）。
- 只同步两件事：
  1. host 把本局 seed 发给 guest，双方创建相同的 PvpMatch。
  2. 任一方结束时，把结果（胜/负/用时）发给对方，双方显示一致的横幅。

依赖：标准库 socket + json。界面层负责调用，不在此处处理 pygame。
"""

from __future__ import annotations

import json
import socket
from dataclasses import dataclass


DEFAULT_PORT = 47651  # 固定端口，课程作业够用
BUFFER_SIZE = 4096


@dataclass
class NetplayMessage:
    """网络消息格式。"""

    type: str   # "seed" / "result" / "bye"
    payload: dict

    def to_json(self) -> str:
        return json.dumps({"type": self.type, "payload": self.payload})

    @classmethod
    def from_json(cls, raw: str) -> "NetplayMessage":
        data = json.loads(raw)
        return cls(type=data["type"], payload=data["payload"])


class NetplayHost:
    """host 端：监听一个端口，接受 guest 连接，发送 seed。"""

    def __init__(self, port: int = DEFAULT_PORT) -> None:
        self.port = port
        self.conn: socket.socket | None = None
        self.addr: tuple[str, int] | None = None

    def wait_for_guest(self, timeout_s: float = 10.0) -> bool:
        """等待 guest 接入；成功返回 True。"""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", self.port))
            s.listen(1)
            s.settimeout(timeout_s)
            try:
                self.conn, self.addr = s.accept()
                return True
            except socket.timeout:
                return False

    def send_seed(self, seed: int) -> None:
        """把本局 seed 发给 guest。"""
        if self.conn is None:
            return
        msg = NetplayMessage("seed", {"seed": seed})
        self.conn.sendall(msg.to_json().encode("utf-8"))

    def send_result(self, winner: str, reason: str, my_seconds: int) -> None:
        """把本局结束结果发给对方。"""
        if self.conn is None:
            return
        msg = NetplayMessage(
            "result",
            {"winner": winner, "reason": reason, "my_seconds": my_seconds},
        )
        self.conn.sendall(msg.to_json().encode("utf-8"))

    def recv_result(self) -> NetplayMessage | None:
        """接收对方发来的结果（非阻塞）。"""
        if self.conn is None:
            return None
        self.conn.setblocking(False)
        try:
            raw = self.conn.recv(BUFFER_SIZE)
            if not raw:
                return None
            return NetplayMessage.from_json(raw.decode("utf-8"))
        except (BlockingIOError, ConnectionResetError):
            return None

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None


class NetplayGuest:
    """guest 端：连接 host，接收 seed。"""

    def __init__(self, host_ip: str, port: int = DEFAULT_PORT) -> None:
        self.host_ip = host_ip
        self.port = port
        self.conn: socket.socket | None = None

    def connect(self, timeout_s: float = 5.0) -> bool:
        """连接 host；成功返回 True。"""
        try:
            self.conn = socket.create_connection(
                (self.host_ip, self.port), timeout=timeout_s
            )
            return True
        except (ConnectionRefusedError, socket.timeout, OSError):
            return False

    def recv_seed(self) -> int | None:
        """接收 host 发来的 seed。"""
        if self.conn is None:
            return None
        try:
            raw = self.conn.recv(BUFFER_SIZE)
            if not raw:
                return None
            msg = NetplayMessage.from_json(raw.decode("utf-8"))
            if msg.type == "seed":
                return int(msg.payload["seed"])
            return None
        except (ConnectionResetError, json.JSONDecodeError):
            return None

    def send_result(self, winner: str, reason: str, my_seconds: int) -> None:
        """把本局结束结果发给 host。"""
        if self.conn is None:
            return
        msg = NetplayMessage(
            "result",
            {"winner": winner, "reason": reason, "my_seconds": my_seconds},
        )
        self.conn.sendall(msg.to_json().encode("utf-8"))

    def recv_result(self) -> NetplayMessage | None:
        """接收 host 发来的结果（非阻塞）。"""
        if self.conn is None:
            return None
        self.conn.setblocking(False)
        try:
            raw = self.conn.recv(BUFFER_SIZE)
            if not raw:
                return None
            return NetplayMessage.from_json(raw.decode("utf-8"))
        except (BlockingIOError, ConnectionResetError):
            return None

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None
