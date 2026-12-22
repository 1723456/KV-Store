# -*- coding: utf-8 -*-
"""节点主程序：监听端口、处理客户端请求、和其他节点收发同步。

用法：
    python node.py --node N1 --port 8001 --persist
    python node.py --node N2 --port 8002 --no-persist   # 重启清空内存
"""

import argparse
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import crdt
import net
import storage
import vector_clock as vc

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "data"
LOG_DIR = BASE / "logs"

NODE_PORTS = {"N1": 8001, "N2": 8002, "N3": 8003}
HOST = "127.0.0.1"


class Node:
    def __init__(self, name, persist):
        self.name = name
        self.persist = persist
        self.port = NODE_PORTS[name]
        self.peers = [n for n in NODE_PORTS if n != name]
        self.state_file = DATA_DIR / ("node_%s.json" % name)
        self.log_file = LOG_DIR / ("%s.log" % name)
        self.pid_file = DATA_DIR / ("node_%s.pid" % name)

        self.lock = threading.Lock()
        # 关闭持久化时：即使磁盘上有旧 json 也不读，从空内存开始
        self.store = storage.load(self.state_file) if persist else {}

        self.cut_peers = set()     # 被 cut_link 断开的对端，不向其发、也不收其同步
        self.dup = False           # 同步消息是否重复发两次（Case 5）
        self._log_lock = threading.Lock()
        # 后台反熵线程：周期性把本地状态推给未被分区的对端。
        # 作用——fix_link 恢复链路后、或某节点重启为空后，即使没有新的写操作，
        # 也能靠这轮推送自动收敛（最终一致）。分区期间 cut_peers 会拦住发送，
        # 所以不会出现"分区自动重连"。
        self._ae_stop = threading.Event()
        threading.Thread(target=self._anti_entropy, daemon=True).start()

    # ---------- 日志：同时写文件和标准输出，格式和队友对齐 ----------
    def log(self, msg):
        line = "[%s][%s] %s" % (self.name, time.strftime("%Y-%m-%d %H:%M:%S"), msg)
        with self._log_lock:
            try:
                print(line, flush=True)
            except OSError:
                pass
            try:
                with open(self.log_file, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except OSError:
                pass

    def _persist(self):
        if self.persist:
            storage.save(self.state_file, self.store)

    # ---------- 本地写：add / remove ----------
    def local_op(self, user, op, goods):
        with self.lock:
            if user not in self.store:
                self.store[user] = crdt.new_state()
            st = self.store[user]
            if op == "add":
                u = crdt.add(st, goods)
                st["version_vector"] = vc.increment(st["version_vector"], self.name)
                self.log("LOCAL add uuid=%s goods=%s vc=%s" % (u, goods, st["version_vector"]))
            elif op == "remove":
                removed = crdt.remove(st, goods)
                if removed:                 # 只在真删到东西时才推进版本，避免空操作膨胀向量
                    st["version_vector"] = vc.increment(st["version_vector"], self.name)
                self.log("LOCAL remove goods=%s uuids=%s vc=%s" % (goods, removed, st["version_vector"]))
            elif op == "show":
                self.log("LOCAL show user=%s vc=%s" % (user, st["version_vector"]))
            else:
                return {"ok": False, "error": "unknown op"}
            self._persist()
            snapshot = json.loads(json.dumps(st))     # 深拷贝一份，给同步线程用
            visible = sorted(crdt.visible_names(st))
            resp = {"ok": True, "user": user, "op": op,
                    "visible": visible, "version_vector": list(st["version_vector"]),
                    "tombstone": list(st["tombstone"])}
        # 同步放在锁外，异步推给对端，客户端不阻塞、AP 语义
        if op in ("add", "remove"):
            t = threading.Thread(target=self._push_sync, args=(user, snapshot), daemon=True)
            t.start()
        return resp

    def _push_sync(self, user, snapshot, quiet=False):
        """把某个用户的最新状态推给所有未被分区的对端。

        quiet=True 表示这是反熵心跳（定时补推），对端状态没变就不打日志，
        避免每 3 秒刷一屏 "old_vc == incoming_vc" 的无意义 RECV。
        """
        payload = {"cmd": "sync", "from": self.name, "user": user,
                   "state": snapshot, "quiet": quiet}
        for peer in self.peers:
            if peer in self.cut_peers:
                continue
            times = 2 if self.dup else 1
            for _ in range(times):
                net.send_recv(HOST, NODE_PORTS[peer], payload, timeout=1.5)

    def push_all(self, quiet=False):
        """把本节点所有用户的状态各推一次给未被分区的对端（反熵 / fix_link 后立即收敛用）。"""
        with self.lock:
            snap = {u: json.loads(json.dumps(s)) for u, s in self.store.items()}
        for u, s in snap.items():
            self._push_sync(u, s, quiet=quiet)

    def _anti_entropy(self):
        """周期性反熵：每 3 秒推一轮。分区时 cut_peers 拦住，不会自动重连。

        这里用 quiet=True：心跳只在真的带来新数据时才留日志，录屏不会被刷屏。
        """
        while not self._ae_stop.wait(3):
            try:
                self.push_all(quiet=True)
            except Exception:
                pass

    # ---------- 收到对端同步：三态判定 + OR-Set 合并 ----------
    def recv_sync(self, sender, user, incoming, quiet=False):
        with self.lock:
            if sender in self.cut_peers:
                # 显式分区：直接丢弃，不合并、不回推，保证演示期间不会"自动重连"
                self.log("DROP sync from %s (link cut) user=%s" % (sender, user))
                return {"ok": True, "ignored": "partition"}
            if user not in self.store:
                self.store[user] = crdt.new_state()
            local = self.store[user]
            old_vc = list(local["version_vector"])
            inc_vc = list(incoming["version_vector"])
            before = sorted(crdt.visible_names(local))

            rel = vc.compare(old_vc, inc_vc)
            # 心跳补推且本地状态没变：静默返回，不打日志（否则每 3 秒刷一屏）
            if quiet and rel in ("equal", "b_before_a"):
                return {"ok": True, "ignored": "no_change"}
            if rel == "equal":
                after = before                       # 幂等：完全相同直接忽略
            elif rel == "a_before_b":
                self.store[user] = json.loads(json.dumps(incoming))   # 本地更旧，被覆盖
                after = sorted(crdt.visible_names(self.store[user]))
            elif rel == "b_before_a":
                after = before                       # 本地更新，忽略对端
            else:  # concurrent
                self.store[user] = crdt.merge(local, incoming)
                after = sorted(crdt.visible_names(self.store[user]))
            self._persist()

            self.log("RECV sync from %s | old_vc=%s, incoming_vc=%s, before_merge={%s}, after_merge={%s}"
                     % (sender, old_vc, inc_vc, ", ".join(before), ", ".join(after)))
            return {"ok": True}

    # ---------- 控制类命令 ----------
    def ctrl(self, cmd, body):
        with self.lock:
            if cmd == "cut_link":
                self.cut_peers.add(body["peer"])
                self.log("CTRL cut_link peer=%s" % body["peer"])
            elif cmd == "fix_link":
                self.cut_peers.discard(body["peer"])
                self.log("CTRL fix_link peer=%s" % body["peer"])
            elif cmd == "set_dup":
                self.dup = bool(body["flag"])
                self.log("CTRL set_dup=%s" % self.dup)
            elif cmd == "get_state":
                user = body.get("user")
                if user and user in self.store:
                    st = self.store[user]
                    return {"ok": True, "user": user,
                            "items": sorted(crdt.visible_names(st)),
                            "tombstone": list(st["tombstone"]),
                            "version_vector": list(st["version_vector"])}
                return {"ok": True, "items": [], "tombstone": [], "version_vector": [0, 0, 0]}
            elif cmd == "ping":
                return {"ok": True, "node": self.name,
                        "cut_peers": sorted(self.cut_peers), "dup": self.dup}
        return {"ok": True}

    # ---------- 连接分发 ----------
    def handle(self, conn):
        try:
            req = net.recv_line(conn, timeout=2)
            if not req or "cmd" not in req:
                net.send_line(conn, {"ok": False, "error": "bad request"})
                return
            cmd = req["cmd"]
            if cmd == "op":
                resp = self.local_op(req.get("user"), req.get("op"), req.get("goods"))
            elif cmd == "sync":
                resp = self.recv_sync(req.get("from"), req.get("user"),
                                      req.get("state", {}), quiet=bool(req.get("quiet")))
            elif cmd == "push_all":
                # 单独分发：push_all 自己会加锁，不能放在持锁的 ctrl 里调，否则死锁
                self.push_all(quiet=bool(req.get("quiet")))
                resp = {"ok": True}
            else:
                resp = self.ctrl(cmd, req)
            net.send_line(conn, resp)
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def serve(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self.pid_file.write_text(str(os.getpid()), encoding="utf-8")
        if not self.persist:
            # 无持久化启动：把可能残留的旧 json 清掉，保证"重启为空"
            if self.state_file.exists():
                self.state_file.unlink()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((HOST, self.port))
        srv.listen(16)
        self.log("NODE %s up on port %d persist=%s pid=%d" % (self.name, self.port, self.persist, os.getpid()))
        try:
            while True:
                conn, _ = srv.accept()
                threading.Thread(target=self.handle, args=(conn,), daemon=True).start()
        except KeyboardInterrupt:
            pass
        finally:
            srv.close()
            try:
                self.pid_file.unlink()
            except OSError:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--node", required=True, choices=list(NODE_PORTS))
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--persist", dest="persist", action="store_true", default=True)
    ap.add_argument("--no-persist", dest="persist", action="store_false")
    args = ap.parse_args()
    # 端口允许被覆盖，但默认用约定值，保证和队友对齐
    if args.port is not None:
        NODE_PORTS[args.node] = args.port
    Node(args.node, args.persist).serve()


if __name__ == "__main__":
    main()
