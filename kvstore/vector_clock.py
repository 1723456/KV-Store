# -*- coding: utf-8 -*-
"""版本向量（Version Vector）。

硬约束：向量固定 3 个分量，顺序为 [N1计数, N2计数, N3计数]，
不要用字典，避免节点顺序乱掉后比较结果出错。
"""

NODE_ORDER = ["N1", "N2", "N3"]          # 节点编号 -> 向量下标
NODE_INDEX = {"N1": 0, "N2": 1, "N3": 2}
VEC_SIZE = 3


def new_vec():
    """全新的版本向量，三个分量都为 0。"""
    return [0, 0, 0]


def increment(vc, node):
    """节点 node 发生一次本地写，把它对应分量 +1，返回新向量（不修改入参）。"""
    out = list(vc)
    out[NODE_INDEX[node]] += 1
    return out


def compare(a, b):
    """三态比较（必须严格区分四种子情况，不能写成二态）。

    返回值：
      'equal'       —— 完全相同（同一条同步消息再来一次，应直接忽略）
      'a_before_b'  —— a 所有分量 <= b 且至少一个 < ，即 a happens-before b，a 是旧版本
      'b_before_a'  —— 反之，b 是旧版本
      'concurrent'  —— 互不小于（有分量 a 大、也有分量 b 大），判定为并发
    """
    a_le_b = all(x <= y for x, y in zip(a, b))
    b_le_a = all(y <= x for x, y in zip(a, b))
    if a == b:
        return "equal"
    if a_le_b:
        return "a_before_b"
    if b_le_a:
        return "b_before_a"
    return "concurrent"


def merge_max(a, b):
    """逐分量取最大值，合并后版本向量至少不比任何一端旧。"""
    return [max(x, y) for x, y in zip(a, b)]
