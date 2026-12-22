# -*- coding: utf-8 -*-
"""客户端 CLI：绑定到某个节点，对某个用户的购物车做 add / remove / show。

    python client.py --node N1 --user test_user_001 --op add --goods milk
    python client.py --node N2 --user test_user_001 --op remove --goods milk
    python client.py --node N1 --user test_user_001 --op show

每次操作打印：发送时间、绑定节点、操作类型、商品名、节点返回的当前商品集合和版本向量。
"""

import argparse
import json
import time
from pathlib import Path

import net
import node as nodemod


def run_op(node, user, op, goods=None):
    """给 node 发一条客户端操作，打印一行摘要，返回节点回包（dict 或 None）。"""
    send_time = time.strftime("%Y-%m-%d %H:%M:%S")
    req = {"cmd": "op", "user": user, "op": op}
    if goods is not None:
        req["goods"] = goods
    resp = net.send_recv(nodemod.HOST, nodemod.NODE_PORTS[node], req, timeout=3)
    if resp and resp.get("ok"):
        items = ", ".join(resp.get("visible", [])) or "(空)"
        print("[%s] 绑定节点=%s 操作=%s 商品=%s -> 当前集合={%s} 版本向量=%s"
              % (send_time, node, op, goods if goods else "-", items, resp.get("version_vector")))
    else:
        print("[%s] 绑定节点=%s 操作=%s 商品=%s -> 失败/节点无响应"
              % (send_time, node, op, goods if goods else "-"))
    return resp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--node", required=True, choices=list(nodemod.NODE_PORTS))
    ap.add_argument("--user", required=True)
    ap.add_argument("--op", required=True, choices=["add", "remove", "show"])
    ap.add_argument("--goods", default=None)
    args = ap.parse_args()
    run_op(args.node, args.user, args.op, args.goods)


if __name__ == "__main__":
    main()
