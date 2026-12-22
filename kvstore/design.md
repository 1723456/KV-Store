# 设计说明（B 岗代码实现）

> 本文对应代码目录 `kvstore/`。理论部分（happens-before、版本向量、OR-Set）由队友 A 完成，本文负责把理论落到代码，并解释每一步为什么这么写。

## 1. 模块职责

| 文件 | 职责 |
|---|---|
| `vector_clock.py` | 版本向量：自增 `increment`、三态比较 `compare`、逐分量取最大 `merge_max`。**纯函数，无副作用**，方便单测。 |
| `crdt.py` | OR-Set：`add`（分配 uuid4）、`remove`（只把见过的 uuid 放进 tombstone）、`merge`（items 并 ∪ tombstone 并 ∪ vc 逐分量 max）、`visible_items`（过滤 tombstone）。 |
| `storage.py` | 每个节点一个 JSON 文件存全部用户状态；**原子写**（临时文件 + `os.replace`）。 |
| `net.py` | 最薄的 socket 封包：一行 JSON + `\n`，`send_recv` 发一条等一条。 |
| `node.py` | 节点主进程：起 TCP 服务、一把 `threading.Lock` 保护状态、处理客户端 op / 对端 sync / 控制命令；起一个后台**反熵线程**每 3 秒推一轮全量状态。 |
| `node_controller.py` | C 岗的控制面：`cut_link / fix_link / stop_node / start_node / enable_dup / get_state / reset_all`，同时提供 CLI。 |
| `client.py` | 客户端 CLI，打印时间/节点/操作/商品/返回集合+VC。 |
| `demo.py` | 9 个 case 的一键演示脚本，每步打印"在做什么 → 预期 → 实际"。 |
| `run.py` | 一键 start / stop / status 三个节点。 |
| `tests/` | 单测：向量三态、merge 三律、tombstone 语义、JSON 往返。 |

## 2. 数据模型

key = `user_id`，value =

```json
{
  "version_vector": [1, 0, 0],
  "items": { "550e8400-...": "milk" },
  "tombstone": []
}
```

- `version_vector` 固定 3 分量 `[N1, N2, N3]`（硬约束，和队友对齐）。
- `items` 是 `{uuid: 商品名}`：每个商品实例一个全局唯一 uuid4。用 uuid 而不是商品名，是为了区分"两端同时加同名商品"和正确处理删除语义。
- `tombstone` 存被删商品的 uuid，**删除不物理移除**。
- 对外可见集合 = `items` 中不在 `tombstone` 里的那些（`crdt.visible_items`）。

## 3. 一次 add 的完整数据流

以 Client1 连 N1、`add milk` 为例（代码在 `node.py:Node.local_op`）：

1. 客户端 `client.py` 连 `127.0.0.1:8001`，发 `{"cmd":"op","user":"u","op":"add","goods":"milk"}`。
2. N1 的连接线程拿到请求，调 `local_op`，**先拿 `self.lock`**（所有读写都在锁内）。
3. 用户不在 `self.store` 里就 `crdt.new_state()` 建一个空状态。
4. `crdt.add` 生成 uuid4 写入 `items`。
5. `vc.increment(vc, "N1")` 把 N1 对应分量 +1（这一步就是"当前副本发生一次写"）。
6. 打日志：`[N1][..] LOCAL add uuid=... goods=milk vc=[1,0,0]`。
7. `storage.save` 原子写盘（如果开了持久化）。
8. 深拷贝一份状态快照，**释放锁**，然后开一个守护线程 `_push_sync` 把该用户状态推给 N2、N3（AP：客户端不阻塞等远端）。
9. 把 `{"visible":["milk"],"version_vector":[1,0,0]}` 回给客户端，客户端打印那一行摘要。

关键点：**写本地成功 ≠ 多副本已保存**，只是本地这一份落了；对端靠异步同步追平。这是 AP 设计的核心取舍。

## 4. 一次同步（sync）的完整流程

N1 把状态推给 N2（`node.py:Node.recv_sync`）：

1. N2 收到 `{"cmd":"sync","from":"N1","user":"u","state":{...}}`。
2. **先检查 `sender in self.cut_peers`**：如果 N1 被 `cut_link` 了，直接 `DROP` 丢弃，不合并、不回推——保证分区期间不会自动重连。
3. 拿锁，取本地状态 `local`，记 `old_vc`、`incoming_vc`、合并前可见集合 `before`。
4. `vc.compare(old_vc, incoming_vc)` 三态判定：
   - `equal` → 完全相同，直接忽略（幂等，重复消息不重复合并）。
   - `a_before_b`（本地更旧）→ 用 incoming 覆盖本地。
   - `b_before_a`（本地更新）→ 忽略对端。
   - `concurrent` → `crdt.merge(local, incoming)` 合并。
5. 算合并后可见集合 `after`，持久化，打日志：
   `RECV sync from N1 | old_vc=..., incoming_vc=..., before_merge={...}, after_merge={...}`。

另外有一个后台**反熵线程**（`_anti_entropy`）每 3 秒调 `push_all`，把本节点所有用户状态推给未被分区的对端。它的作用是：链路恢复后、或某节点重启为空后，**即使没有新的写操作也能自动收敛**——否则 divergent 状态会永远没人推。分区时 `cut_peers` 拦住发送，所以不会"分区自动重连"。

## 5. 版本向量比较：代码逐行解释

`vector_clock.py`：

```python
def compare(a, b):
    a_le_b = all(x <= y for x, y in zip(a, b))   # a 的每个分量都 <= b ?
    b_le_a = all(y <= x for x, y in zip(a, b))   # b 的每个分量都 <= a ?
    if a == b:
        return "equal"          # 完全相同 → 同一条消息再来一次，忽略
    if a_le_b:
        return "a_before_b"     # a 全 <= b 且不等 → a happens-before b，a 旧，被覆盖
    if b_le_a:
        return "b_before_a"     # 反之 b 旧
    return "concurrent"         # 有分量 a 大、也有分量 b 大 → 互不小于 → 并发
```

为什么必须四态而不是两态：如果把 `equal` 并进 `a_le_b`，那么重复消息会被判成"a 旧 → 覆盖"，虽然结果一样但会反复写盘、打日志；更重要的是，如果比较写成 `if a<b 覆盖 else 合并`，**相等的情况会误入并发分支**，触发无意义合并。所以"完全相等"必须单独拎出来。

为什么 `≤` 和 `<` 要分清：`a_le_b` 允许分量相等，只要有一个严格小于就是 `a_before_b`；只有"所有分量都相等"才是 `equal`。这正是 happens-before 的定义——A 的每个事件 B 都见过，且 B 至少多见过一个。

## 6. OR-Set 合并：代码逐行解释

`crdt.py`：

```python
def merge(a, b):
    items = dict(a["items"])
    items.update(b["items"])                 # items 取并集（同名不同 uuid 都保留）
    tomb = list(a["tombstone"])
    for u in b["tombstone"]:                 # tombstone 取并集
        if u not in tomb:
            tomb.append(u)
    vc = merge_max(a["version_vector"], b["version_vector"])  # 版本向量逐分量 max
    return {"version_vector": vc, "items": items, "tombstone": tomb}
```

三条性质（CRDT 收敛的保证）：

- **交换律** `merge(a,b)==merge(b,a)`：`dict.update`、集合并、`max` 都和顺序无关。
- **结合律**：多次合并的结果和括号位置无关。
- **幂等律** `merge(a,a)==a`：并集再并自己不变，`max(x,x)==x`。

所以消息**重复、乱序、丢失后补发**，最终都收敛到同一个状态。

`remove` 的观察删除语义（Case 7 的关键）：

```python
def remove(state, goods):
    to_remove = [u for u, g in state["items"].items() if g == goods]  # 只在本地见过的 uuid 里找
    ...
```

N1 只能删掉它 `items` 里已有的 uuid。分区另一端并发新加的同名 uuid 不在 N1 的 `items` 里，所以删不掉——恢复合并后那个新 apple 就保留下来了。

**tombstone 必须参与合并**：只并 items 不并 tombstone，会导致"我在这边删了，同步过去又被对端的 items 覆盖回来"，删除失效。`test_merge_union_tombstone` 专门测了这条。

## 7. 为什么不用物理时钟

（队友 A 理论稿的结论，落到本实现）

1. **时钟漂移**：手机、电脑本地物理时钟无法完全对齐，存在偏差。
2. **分区场景失效**：断网期间副本拿不到统一全局时间。
3. **物理时间 ≠ 因果**：时间戳更大不代表因果上更晚发生。用物理时间戳做 LWW（最后写入获胜），会错误覆盖、丢失商品。

版本向量基于 happens-before 追踪因果，不依赖全局物理时钟，所以能精确区分"先后因果"和"并发"。

## 8. 为什么不用 Raft / Paxos

购物车业务**接受最终一致性**，并且要求**网络分区时用户仍能离线加购**。Raft/Paxos 是强一致共识协议，分区时多数派 side 才能写、少数派直接拒绝写入——用户断网就加不了购，不符合业务的高可用需求。所以本组选 AP + 最终一致，用版本向量识别并发、OR-Set 自动合并，牺牲强一致换可用性。

## 9. 9 个故障预测与演示 case 的对应

| A 的故障预测 | 对应演示 case | 预期现象 |
|---|---|---|
| 网络分区双向修改 | Case 2 | 恢复后两端新增商品全保留 |
| 副本重启（无持久化） | Case 1 / Case 4 | 本地清空，靠同步追平 |
| 副本重启（JSON 持久化） | Case 3 | 读回 json，数据不丢 |
| 消息重复投递 | Case 5 | 幂等合并，无副作用 |
| 消息乱序到达 | Case 8 | 交换律/结合律保证结果一致 |
| 无分区并发修改 | Case 6 | 判定并发，合并后都保留 |
| 原生 KV CAS 乐观锁（对照组） | 设计文档对比（不实现） | CAS 冲突一侧失败、丢商品，与 CRDT 形成对比 |
| 单副本连续多次更新 | 贯穿各 case | 该副本分量持续自增，对端识别 happens-before 直接覆盖 |
| 部分消息丢失 | Case 8 / Case 9 | 已收到的先合并，后续补发继续合并，最终收敛 |

## 10. 方案对比（对照组）

| 维度 | 原生 KV + LWW 覆盖 | 版本向量 + OR-Set（本方案） |
|---|---|---|
| 网络分区双向修改 | 后到的覆盖，丢商品 | 自动合并，两端商品全保留 |
| 消息重复投递 | 重复覆盖，数据异常 | 幂等合并，无副作用 |
| 节点重启（无持久化） | 丢全部内存购物车 | 丢本地状态，等待对端同步恢复 |
| 并发 add 同名商品 | 后写覆盖，丢商品 | 自动合并，都保留 |
| 一致性 | 弱（靠时间戳，易误判） | 最终一致（因果可追踪） |
| 可用性 | 分区时可能拒绝写 | 分区时仍可写（AP） |
