# -*- coding: utf-8 -*-
"""按 case 编号自动演示，边跑边打印讲解台词，屏幕内容可以直接录进视频。

    python demo.py --case 2      # 只跑第 2 个
    python demo.py --case all    # 9 个依次跑
    python demo.py --list        # 列出 9 个 case 的标题

每个 case 开头会 reset_all 回到干净环境，互不影响，可以单独跑。
"""

import argparse
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client
import node_controller as ctrl

U = "test_user_001"     # 演示固定用户


def say(text):
    print("\n" + "=" * 60)
    print("讲解：" + text)
    print("=" * 60)


def step(doing, expect):
    print("\n▶ 这一步：%s" % doing)
    print("  预期：%s" % expect)


def show_all(label):
    print("  —— %s ——" % label)
    for n in ["N1", "N2", "N3"]:
        s = ctrl.get_state(n)
        print("   %s  items={%s}  vc=%s" % (n, ", ".join(s["items"]), s["version_vector"]))


def fresh():
    ctrl.reset_all()
    for n in ["N1", "N2", "N3"]:
        ctrl.start_node(n, persist=True)
    time.sleep(0.8)


# ---------------- 9 个 case ----------------

def case1():
    say("Case 1：单副本宕机（无持久化）。N3 进程被杀掉、重启时不读盘，"
        "验证它重启后是空的，但只要有一次写操作触发同步，它就能追平。")
    fresh()
    client.run_op("N1", U, "add", "apple"); time.sleep(1.2)
    step("stop_node(N3) 杀掉 N3，start_node(N3, persist=False) 空内存重启，"
         "并先把 N3 和其他节点隔离开",
         "N3 没读盘、又收不到同步，应该是空的")
    ctrl.stop_node("N3"); time.sleep(0.5)
    # 先切链路再启动：N3 还没起时，N1/N2 已把 N3 标记为 cut，
    # 等 N3 空内存起来后对端不会推数据，"空"快照才确定
    ctrl.cut_link("N3", "N1"); ctrl.cut_link("N3", "N2")
    ctrl.start_node("N3", persist=False); time.sleep(0.5)
    show_all("N3 刚重启且被隔离（无持久化，应为空）")
    step("fix_link 让 N3 重新连上，并在 N2 写 banana 触发同步", "N3 追平为 {apple, banana}")
    ctrl.fix_link("N3", "N1"); ctrl.fix_link("N3", "N2")
    client.run_op("N2", U, "add", "banana"); time.sleep(1.5)
    show_all("追平之后（三节点应收敛一致）")


def case2():
    say("Case 2：网络分区双向修改（核心演示）。把 N1 和 N2、N3 之间的链路切断，"
        "N1 离线加 milk、N2 加 bread；恢复链路后三节点都应该是 {milk, bread}，"
        "谁也不覆盖谁——这就是版本向量判定并发 + OR-Set 合并的效果。")
    fresh()
    step("cut_link(N1,N2)、cut_link(N1,N3)，N1 被孤立", "N1 与其他节点互相同步不到")
    ctrl.cut_link("N1", "N2"); ctrl.cut_link("N1", "N3"); time.sleep(0.3)
    step("N1 加 milk，N2 加 bread（分区期间两边各写各的）",
         "分区期间 N1 只看到 milk，N2/N3 只看到 bread")
    client.run_op("N1", U, "add", "milk")
    client.run_op("N2", U, "add", "bread"); time.sleep(1.0)
    show_all("分区期间（两边读到不同数据，符合 AP）")
    step("fix_link 恢复所有链路", "并发更新被识别，合并后三节点都是 {milk, bread}")
    ctrl.fix_link("N1", "N2"); ctrl.fix_link("N1", "N3"); time.sleep(1.5)
    show_all("恢复后（应收敛为 {milk, bread}）")


def case3():
    say("Case 3：重启 + 持久化。节点写过的数据落在 data/node_N1.json，"
        "杀掉再以 persist=True 重启，数据不丢。")
    fresh()
    client.run_op("N1", U, "add", "apple"); time.sleep(1.2)
    show_all("写入之后")
    step("stop_node(N1) 再 start_node(N1, persist=True)", "N1 应该从 json 读回 apple")
    ctrl.stop_node("N1"); time.sleep(0.5)
    ctrl.start_node("N1", persist=True); time.sleep(0.8)
    show_all("重启之后（N1 应仍有 apple）")


def case4():
    say("Case 4：重启 + 无持久化。对照 Case 3：同样杀掉 N1，但 persist=False 重启，"
        "本地内存被清空，靠后续同步追平。")
    fresh()
    client.run_op("N1", U, "add", "apple"); time.sleep(1.2)
    show_all("写入之后")
    step("stop_node(N1)，先切链路再 start_node(N1, persist=False) 隔离启动", "N1 本地应为空")
    ctrl.stop_node("N1"); time.sleep(0.5)
    ctrl.cut_link("N1", "N2"); ctrl.cut_link("N1", "N3")
    ctrl.start_node("N1", persist=False); time.sleep(0.5)
    show_all("刚重启且被隔离（N1 应为空）")
    step("fix_link 重新连上，在 N2 上写 banana 触发同步", "N1 靠同步追平，拿到 apple 和 banana")
    ctrl.fix_link("N1", "N2"); ctrl.fix_link("N1", "N3")
    client.run_op("N2", U, "add", "banana"); time.sleep(1.5)
    show_all("追平之后")


def case5():
    say("Case 5：消息重复。打开 enable_dup，每条同步消息会发两次。"
        "由于 merge 幂等，结果和只发一次完全相同，商品不会重复出现。")
    fresh()
    ctrl.enable_dup(True); time.sleep(0.3)
    step("N1 加 milk（同步消息会重复投递两次）", "三节点都只有一份 milk，不会变两份")
    client.run_op("N1", U, "add", "milk"); time.sleep(1.5)
    show_all("重复消息后（每个节点 items 应只有 1 个 milk）")
    ctrl.enable_dup(False)


def case6():
    say("Case 6：同一节点并发 add。两个客户端同时连 N1，一个加 orange 一个加 grape，"
        "验证节点内有锁保护，两个都写进去、不丢。")
    fresh()

    def worker(node, goods):
        client.run_op(node, U, "add", goods)

    step("两个线程同时打 N1：add orange / add grape", "N1 集合应同时含 orange 和 grape")
    t1 = threading.Thread(target=worker, args=("N1", "orange"))
    t2 = threading.Thread(target=worker, args=("N1", "grape"))
    t1.start(); t2.start(); t1.join(); t2.join(); time.sleep(1.2)
    show_all("并发写入之后")


def case7():
    say("Case 7：跨分区并发删除（OR-Set 观察删除语义的关键）。"
        "先让三节点都有 apple；分区后 N1 删除 apple、N2 又加了一个 apple；"
        "恢复后 apple 应该被保留——因为 N1 只删了它见过的那个 uuid，"
        "N2 并发新加的 uuid 没被 N1 观察过，删不掉。")
    fresh()
    client.run_op("N1", U, "add", "apple"); time.sleep(1.2)
    show_all("先让 apple 同步到所有节点")
    step("cut_link 孤立 N1，然后 N1 remove(apple)、N2 add(apple)",
         "恢复后 apple 应保留（不是被删掉）")
    ctrl.cut_link("N1", "N2"); ctrl.cut_link("N1", "N3"); time.sleep(0.3)
    client.run_op("N1", U, "remove", "apple")
    client.run_op("N2", U, "add", "apple"); time.sleep(0.8)
    show_all("分区期间（N1 已删，N2 又加了新 apple）")
    ctrl.fix_link("N1", "N2"); ctrl.fix_link("N1", "N3"); time.sleep(1.5)
    show_all("恢复后（apple 应保留，体现观察删除）")


def case8():
    say("Case 8：消息延迟/乱序（可选）。先让 apple 同步好，再制造一段延迟窗口，"
        "两边各写一个；等延迟消息陆续到齐，按版本向量规则合并，最终一致。")
    fresh()
    client.run_op("N1", U, "add", "apple"); time.sleep(1.2)
    step("切断 N1 与 N2、N3 的链路制造'延迟窗口'（N1 全隔离），N1 加 banana、N2 加 cherry",
         "窗口内两边各自收不到对方的新消息，读到不同数据")
    ctrl.cut_link("N1", "N2"); ctrl.cut_link("N1", "N3"); time.sleep(0.3)
    client.run_op("N1", U, "add", "banana")
    client.run_op("N2", U, "add", "cherry"); time.sleep(0.8)
    show_all("延迟窗口内（两边不一致，正常）")
    step("fix_link 让延迟消息到齐", "不管到达顺序，最终三节点都是 {apple, banana, cherry}")
    ctrl.fix_link("N1", "N2"); ctrl.fix_link("N1", "N3"); time.sleep(1.5)
    show_all("收敛后")


def case9():
    say("Case 9：混合故障。先分区，再宕机一个节点，最后恢复，验证三节点最终仍收敛。")
    fresh()
    step("cut_link 孤立 N1，N1 加 milk、N2 加 bread", "分区期间各写各的")
    ctrl.cut_link("N1", "N2"); ctrl.cut_link("N1", "N3"); time.sleep(0.3)
    client.run_op("N1", U, "add", "milk")
    client.run_op("N2", U, "add", "bread"); time.sleep(1.0)
    show_all("分区之后")
    step("stop_node(N2) 模拟 N2 宕机，再 fix_link 恢复 N1-N3", "N2 不在，N1/N3 各自收敛")
    ctrl.stop_node("N2"); time.sleep(0.5)
    ctrl.fix_link("N1", "N2"); ctrl.fix_link("N1", "N3"); time.sleep(1.0)
    show_all("N2 宕机、链路恢复后")
    step("start_node(N2, persist=False) 让 N2 回来，再在 N1 写一个 orange 触发同步",
         "N2 靠同步追平，三节点最终一致")
    ctrl.start_node("N2", persist=False); time.sleep(0.8)
    client.run_op("N1", U, "add", "orange"); time.sleep(2.0)
    show_all("最终（三节点应收敛一致）")


CASES = {
    1: ("单副本宕机（无持久化）", case1),
    2: ("网络分区双向修改（核心）", case2),
    3: ("重启 + 持久化", case3),
    4: ("重启 + 无持久化", case4),
    5: ("消息重复", case5),
    6: ("同一节点并发 add", case6),
    7: ("跨分区并发删除", case7),
    8: ("消息延迟/乱序（可选）", case8),
    9: ("混合故障", case9),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="2", help="1-9 或 all")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.list:
        for i, (title, _) in CASES.items():
            print("Case %d：%s" % (i, title))
        return
    if args.case == "all":
        for i in CASES:
            CASES[i][1]()
            time.sleep(0.5)
    else:
        i = int(args.case)
        if i in CASES:
            CASES[i][1]()
        else:
            print("case 必须是 1-9 或 all")


if __name__ == "__main__":
    main()
