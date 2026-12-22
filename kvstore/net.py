# -*- coding: utf-8 -*-
"""底层 socket 收发：统一用"一行 JSON + \\n"的协议，简单好讲。

这里只做最薄的一层封包/解包，链路开关（分区）逻辑放在 node 里判断，
不在这里偷偷重连 —— 分区期间必须显式 fix_link 才能恢复。
"""

import json
import socket


def recv_line(sock, bufsize=4096, timeout=2):
    """从 sock 读一行（到 \\n 为止），返回解析后的 dict；失败返回 None。"""
    sock.settimeout(timeout)
    buf = b""
    while b"\n" not in buf:
        try:
            chunk = sock.recv(bufsize)
        except (socket.timeout, OSError):
            return None
        if not chunk:
            break
        buf += chunk
    if b"\n" not in buf:
        return None
    line = buf.split(b"\n", 1)[0]
    try:
        return json.loads(line.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def send_line(sock, obj):
    """把 obj 序列化成一行 JSON 发出去。"""
    data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    sock.sendall(data)


def send_recv(host, port, obj, timeout=2):
    """连上去发一条、等一条回包，然后关掉连接。返回回包 dict 或 None。"""
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            send_line(s, obj)
            return recv_line(s, timeout=timeout)
    except OSError:
        return None
