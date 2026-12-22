# -*- coding: utf-8 -*-
"""简化 CRDT：OR-Set（Observed-Remove Set，观察移除集合）。

状态结构（和 A 的对接规范对齐，只是向量扩成 3 分量）：
    {
      "version_vector": [N1, N2, N3],
      "items":          {uuid: 商品名},
      "tombstone":      [被删除商品的 uuid, ...]
    }

为什么用 uuid 而不是商品名：
  1. 两端同时 add 同名商品，是两个不同实例，要能并存；
  2. 删除只能删"本节点已经观察到的 uuid"，并发新增的 uuid 没被见过，
     不能被别人的 remove 删掉 —— 这是 Case 7（跨分区并发删除保留 apple）的关键。
"""

import uuid as _uuid


def new_state():
    return {"version_vector": [0, 0, 0], "items": {}, "tombstone": []}


def add(state, goods):
    """新增商品：分配全局唯一 uuid，写入 items，返回这个 uuid。"""
    u = str(_uuid.uuid4())
    state["items"][u] = goods
    return u


def remove(state, goods):
    """删除商品：只把 items 里已经观察到、且名字匹配的 uuid 移进 tombstone。

    不物理删除 items 里的键（也可以删，这里保留键只加 tombstone，便于合并时
    并集仍然能看到它），可见性由 visible_items 过滤。
    注意：并发另一端刚 add 的同名 uuid 不在本地 items 里，所以不会被误删。
    """
    to_remove = [u for u, g in state["items"].items() if g == goods]
    for u in to_remove:
        if u not in state["tombstone"]:
            state["tombstone"].append(u)
    return to_remove


def visible_items(state):
    """对外可见的商品集合 = items 中没进 tombstone 的那些。"""
    return {u: g for u, g in state["items"].items() if u not in state["tombstone"]}


def visible_names(state):
    """visible 的商品名集合（去重展示用）。"""
    return set(g for g in visible_items(state).values())


def merge(a, b):
    """合并两个状态：items 取并集、tombstone 取并集、版本向量逐分量 max。

    这个函数天然满足交换律、结合律、幂等律：
      交换律 —— dict.update / 集合并集 / max 都和顺序无关；
      结合律 —— 同上；
      幂等律 —— 并集再并自己不变，max(x,x)=x。
    所以消息重复、乱序都不会改变最终结果。
    """
    items = dict(a["items"])
    items.update(b["items"])
    tomb = list(a["tombstone"])
    for u in b["tombstone"]:
        if u not in tomb:
            tomb.append(u)
    from vector_clock import merge_max
    vc = merge_max(a["version_vector"], b["version_vector"])
    return {"version_vector": vc, "items": items, "tombstone": tomb}
