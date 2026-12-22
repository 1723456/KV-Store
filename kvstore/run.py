# -*- coding: utf-8 -*-
"""一键启动 / 停止 / 查看三个节点。

    python run.py start    # 停掉残留、清空旧数据，起 N1/N2/N3 三个干净节点
    python run.py stop     # 杀掉三个节点进程
    python run.py status   # 看每个节点活着没、当前哪些链路被切断、是否开了重复消息
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import node as nodemod
import node_controller as ctrl
import net


def start():
    ctrl.reset_all()
    for n in ["N1", "N2", "N3"]:
        ctrl.start_node(n, persist=True)
    print("=" * 50)
    print("三个节点已启动：N1:8001  N2:8002  N3:8003")
    print("客户端示例：python client.py --node N1 --user test_user_001 --op add --goods apple")


def stop():
    for n in ["N1", "N2", "N3"]:
        ctrl.stop_node(n)


def status():
    for n in ["N1", "N2", "N3"]:
        r = net.send_recv(nodemod.HOST, nodemod.NODE_PORTS[n], {"cmd": "ping"}, timeout=1)
        if r and r.get("ok"):
            print("%-3s  ALIVE  port=%d  cut_peers=%s  dup=%s"
                  % (n, nodemod.NODE_PORTS[n], r.get("cut_peers"), r.get("dup")))
        else:
            print("%-3s  DEAD   port=%d" % (n, nodemod.NODE_PORTS[n]))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "start":
        start()
    elif cmd == "stop":
        stop()
    elif cmd == "status":
        status()
    else:
        print("usage: python run.py start|stop|status")
