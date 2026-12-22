# -*- coding: utf-8 -*-
"""C 岗直接调用的控制接口：函数方式和命令行方式都能用。

函数签名（不要改，C 的脚本按这个调）：
    cut_link(a, b)
    fix_link(a, b)
    stop_node(x)
    start_node(x, persist=True)
    enable_dup(flag=True)
    get_state(node)
    reset_all()

CLI 示例：
    python node_controller.py cut N1 N2
    python node_controller.py fix N1 N2
    python node_controller.py stop N3
    python node_controller.py start N3 --no-persist
    python node_controller.py dup on
    python node_controller.py state N1
    python node_controller.py reset
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import net
import node as nodemod

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "data"
LOG_DIR = BASE / "logs"
DEMO_USER = "test_user_001"     # 演示用的固定用户，get_state 默认看它
PY = sys.executable
CREATE_NO_WINDOW = 0x08000000    # Windows 下不弹黑框


def _pid_file(node):
    return DATA_DIR / ("node_%s.pid" % node)


def _send(node, obj, timeout=2):
    """给某个节点发一条控制命令，拿回包；节点没起就返回 None。"""
    return net.send_recv(nodemod.HOST, nodemod.NODE_PORTS[node], obj, timeout=timeout)


def _node_alive(node):
    """节点端口能连上且 pong 回来才算活着。"""
    r = _send(node, {"cmd": "ping"}, timeout=1)
    return bool(r and r.get("ok"))


# ---------------- C 岗接口 ----------------

def cut_link(a, b):
    """切断 a、b 之间的双向同步（模拟网络分区）。"""
    _send(a, {"cmd": "cut_link", "peer": b})
    _send(b, {"cmd": "cut_link", "peer": a})
    print("[controller] cut_link %s <-> %s" % (a, b))


def fix_link(a, b):
    """恢复 a、b 之间的同步，并立刻让两端各推一轮全量状态，加速收敛。"""
    _send(a, {"cmd": "fix_link", "peer": b})
    _send(b, {"cmd": "fix_link", "peer": a})
    _send(a, {"cmd": "push_all"})
    _send(b, {"cmd": "push_all"})
    print("[controller] fix_link %s <-> %s" % (a, b))


def stop_node(x):
    """真正杀掉节点进程（不只是停线程），否则'重启丢内存'就是假的。"""
    pid = None
    pf = _pid_file(x)
    if pf.exists():
        try:
            pid = int(pf.read_text(encoding="utf-8").strip())
        except ValueError:
            pid = None
    killed = False
    if pid:
        try:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                           capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=5)
            killed = True
        except (subprocess.SubprocessError, OSError):
            pass
    # 兜底：按端口找进程再杀一次，防止 pid 文件过期。
    # 用 latin-1 解码避免中文 Windows 的 GBK 输出被当成 utf-8 报错；
    # 端口号、LISTENING、PID 都是 ASCII，照样能匹配到。
    try:
        raw = subprocess.run(["netstat", "-ano"], capture_output=True,
                             creationflags=CREATE_NO_WINDOW, timeout=5).stdout
        out = raw.decode("latin-1") if raw else ""
        port = str(nodemod.NODE_PORTS[x])
        for line in out.splitlines():
            if (":" + port) in line and "LISTENING" in line:
                parts = line.split()
                p = parts[-1]
                if p and p != "0":
                    subprocess.run(["taskkill", "/F", "/PID", p],
                                   capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=5)
                    killed = True
    except (subprocess.SubprocessError, OSError):
        pass
    try:
        pf.unlink()
    except OSError:
        pass
    time.sleep(0.3)
    print("[controller] stop_node %s (pid=%s) killed=%s" % (x, pid, killed))


def start_node(x, persist=True):
    """(重新)启动节点；persist=False 表示清空内存状态启动。"""
    if _node_alive(x):
        stop_node(x)
    flag = "--persist" if persist else "--no-persist"
    cmd = [PY, str(BASE / "node.py"), "--node", x,
           "--port", str(nodemod.NODE_PORTS[x]), flag]
    subprocess.Popen(cmd, cwd=str(BASE), creationflags=CREATE_NO_WINDOW)
    # 等端口起来再返回，避免调用方紧接着发命令扑空
    for _ in range(30):
        if _node_alive(x):
            break
        time.sleep(0.1)
    print("[controller] start_node %s persist=%s alive=%s" % (x, persist, _node_alive(x)))


def enable_dup(flag=True):
    """打开/关闭'同步消息重复发送两次'（Case 5）。"""
    for n in nodemod.NODE_PORTS:
        if _node_alive(n):
            _send(n, {"cmd": "set_dup", "flag": bool(flag)})
    print("[controller] enable_dup=%s" % bool(flag))


def get_state(node):
    """返回该节点当前演示用户的状态：{"items":[...],"tombstone":[...],"version_vector":[...]}。"""
    r = _send(node, {"cmd": "get_state", "user": DEMO_USER}, timeout=2)
    if not r:
        return {"items": [], "tombstone": [], "version_vector": [0, 0, 0]}
    return {"items": r.get("items", []), "tombstone": r.get("tombstone", []),
            "version_vector": r.get("version_vector", [0, 0, 0])}


def reset_all():
    """停掉所有节点、删除所有 json / pid、清空日志，回到干净环境。"""
    for n in nodemod.NODE_PORTS:
        stop_node(n)
    for p in DATA_DIR.glob("*.json"):
        try:
            p.unlink()
        except OSError:
            pass
    for p in DATA_DIR.glob("*.pid"):
        try:
            p.unlink()
        except OSError:
            pass
    for p in LOG_DIR.glob("*.log"):
        try:
            p.unlink()
        except OSError:
            pass
    print("[controller] reset_all done: clean environment")


# ---------------- CLI ----------------

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("cut").add_argument("nodes", nargs=2)
    sub.add_parser("fix").add_argument("nodes", nargs=2)
    sub.add_parser("stop").add_argument("node")
    sp = sub.add_parser("start")
    sp.add_argument("node")
    sp.add_argument("--no-persist", action="store_true")
    dp = sub.add_parser("dup")
    dp.add_argument("flag", nargs="?", default="on", choices=["on", "off"])
    sub.add_parser("state").add_argument("node")
    sub.add_parser("reset")
    args = ap.parse_args()

    if args.cmd == "cut":
        cut_link(*args.nodes)
    elif args.cmd == "fix":
        fix_link(*args.nodes)
    elif args.cmd == "stop":
        stop_node(args.node)
    elif args.cmd == "start":
        start_node(args.node, persist=not args.no_persist)
    elif args.cmd == "dup":
        enable_dup(args.flag == "on")
    elif args.cmd == "state":
        print(json.dumps(get_state(args.node), ensure_ascii=False, indent=2))
    elif args.cmd == "reset":
        reset_all()


if __name__ == "__main__":
    main()
