# 分布式购物车 KV Store（代码实现）

课程大作业：**在特定业务负载、故障模型和一致性要求下，设计一个 KV Store，并用实验说明取舍。**
本组选题：**购物车服务**——网络分区时仍允许修改购物车；同一用户手机/电脑同时加购，不能简单覆盖掉一端的商品。

技术路线：**版本向量（Version Vector）+ 简化 CRDT（OR-Set）**，做 **AP + 最终一致**，不用 Raft/Paxos。

---

## 0. 三条实现假设（信息不明确处的取舍）

1. **向量分量数**：队友 A 的理论稿用 `[手机, 电脑]` 二元向量讲清因果；本实现按 B 岗硬约束采用三节点 N1/N2/N3，版本向量固定为 3 分量 `[N1, N2, N3]`。理论（happens-before、OR-Set）完全不变，只是副本数从 2 扩到 3。
2. **`get_state(node)` 默认查谁**：状态是按 `user_id` 隔离的，所以 `get_state(node)` 默认返回演示用户 `test_user_001` 的状态（在 `node_controller.py` 顶部 `DEMO_USER` 常量，可改）。
3. **写入成功的含义**：本方案是 AP，客户端 `add/remove` 成功**只代表绑定的那个本地节点已写入**，不等待远端确认；对端靠异步同步 + 后台反熵最终追平。

---

## 1. 环境要求

- Python 3.9+（只用标准库：`socket`、`threading`、`json`、`uuid`、`argparse`、`logging`、`subprocess`、`pathlib`、`time`）。**不要装任何第三方库。**
- Windows + PowerShell。
- 端口 `8001 / 8002 / 8003` 空闲。

---

## 2. 目录结构

```
kvstore/
├── run.py                # 一键启停三个节点
├── node.py               # 节点主程序：监听端口、处理请求、收发同步、反熵线程
├── vector_clock.py       # 版本向量：自增、三态比较、逐分量 max
├── crdt.py               # OR-Set：add / remove / merge / visible_items
├── storage.py            # JSON 原子读写
├── net.py                # 行式 JSON 的 socket 收发
├── node_controller.py    # C 岗控制接口（函数 + CLI 两种调用方式）
├── client.py             # 客户端 CLI
├── demo.py               # 9 个 case 一键演示 + 讲解台词
├── tests/
│   ├── test_vector_clock.py
│   └── test_crdt.py
├── data/                 # 各节点 json / pid（运行时生成）
├── logs/                 # 各节点日志（运行时生成）
├── README.md
├── design.md             # 设计说明
├── defense_qa.md         # 答辩问答
└── pitfalls.md           # 已知坑与排查清单
```

---

## 3. 启动步骤

```powershell
cd kvstore

# 一键起三个干净节点（会先 reset 掉残留进程和旧数据）
python run.py start

# 看节点状态
python run.py status

# 停掉三个节点
python run.py stop
```

启动后：

```
N1  ALIVE  port=8001  cut_peers=[]  dup=False
N2  ALIVE  port=8002  cut_peers=[]  dup=False
N3  ALIVE  port=8003  cut_peers=[]  dup=False
```

> 录视频建议：在三个独立的 PowerShell 窗口里分别跑
> `python node.py --node N1 --port 8001 --persist`、`... N2 ...`、`... N3 ...`，
> 这样三个节点的实时日志能同时上屏。`run.py start` 适合快速验证。

---

## 4. 每条命令的作用

### 4.1 客户端 `client.py`

```bash
python client.py --node N1 --user test_user_001 --op add --goods milk
python client.py --node N2 --user test_user_001 --op remove --goods milk
python client.py --node N1 --user test_user_001 --op show
```

每次打印：**发送时间、绑定节点、操作类型、商品名、节点返回的当前商品集合和版本向量**，例如：

```
[2026-11-23 10:00:00] 绑定节点=N1 操作=add 商品=milk -> 当前集合={milk} 版本向量=[1, 0, 0]
```

### 4.2 控制接口 `node_controller.py`（C 岗直接调）

Python 函数方式（签名固定，不要改）：

```python
import node_controller as ctrl

ctrl.cut_link("N1", "N2")        # 切断 N1、N2 之间双向同步（模拟网络分区）
ctrl.fix_link("N1", "N2")        # 恢复 N1、N2 之间同步
ctrl.stop_node("N3")             # 杀掉 N3 进程（模拟宕机）
ctrl.start_node("N3", persist=True)   # 重启 N3；persist=False 清空内存启动
ctrl.enable_dup(True)            # 打开/关闭"同步消息重复发两次"
ctrl.get_state("N1")             # 返回 N1 当前 {"items":[...],"tombstone":[...],"version_vector":[...]}
ctrl.reset_all()                 # 停掉所有节点、删 json、清日志，回到干净环境
```

等价的 CLI：

```bash
python node_controller.py cut N1 N2
python node_controller.py fix N1 N2
python node_controller.py stop N3
python node_controller.py start N3            # 默认 persist=True
python node_controller.py start N3 --no-persist
python node_controller.py dup on
python node_controller.py state N1
python node_controller.py reset
```

### 4.3 演示 `demo.py`

```bash
python demo.py --list        # 列出 9 个 case
python demo.py --case 2      # 跑单个 case（屏幕内容可直接录像）
python demo.py --case all    # 依次跑完 9 个
```

每个 case 开头会 `reset_all` 回到干净环境，互不影响，可单独跑。

---

## 5. 9 个 case 操作手册

| Case | 场景 | 操作 | 正确最终结果 |
|---|---|---|---|
| 1 | 单副本宕机（无持久化） | `stop N3` → 先切链路 → `start N3 --no-persist` → 隔离下 N3 为空 → `fix` → 写一笔触发同步 | N3 追平，三节点一致 |
| 2 | 网络分区双向修改（核心） | `cut N1 N2`、`cut N1 N3` → N1 加 milk、N2 加 bread → `fix` | 三节点都是 {milk, bread} |
| 3 | 重启 + 持久化 | N1 写 apple → `stop N1` → `start N1`（persist=True） | N1 从 json 读回 apple，不丢 |
| 4 | 重启 + 无持久化 | N1 写 apple → `stop N1` → 隔离下 `start N1 --no-persist` | N1 本地为空，fix 后靠同步追平 |
| 5 | 消息重复 | `dup on` → 写一笔 | 结果与只发一次完全相同，不重复 |
| 6 | 同一节点并发 add | 两个客户端同时连 N1 加 orange / grape | 集合含两者，无丢失 |
| 7 | 跨分区并发删除 | 先同步好 apple → 分区 → N1 remove(apple)、N2 add(apple) → 恢复 | **保留 apple**（观察删除语义） |
| 8 | 消息延迟/乱序（可选） | 同步好 apple → 隔离 N1 → N1 加 banana、N2 加 cherry → 恢复 | 三节点最终 {apple, banana, cherry} |
| 9 | 混合故障 | 分区 → 宕机 N2 → 恢复链路 → N2 无持久化回来 → 写一笔 | 三节点最终收敛 |

> 手动操作时注意：分区后**绝不能等它自己重连**，必须显式 `fix_link`；要展示"重启为空"，需在节点起来**之前**就 `cut_link` 把它和对端隔开（原因见 [pitfalls.md](pitfalls.md)）。

---

## 6. 接口与数据格式（和队友 A/C 对齐）

- 端口：N1=8001、N2=8002、N3=8003。
- 版本向量：`[N1计数, N2计数, N3计数]`，固定 3 分量、固定顺序，不用字典。
- 每个用户的 value 结构：

```json
{
  "version_vector": [1, 0, 0],
  "items": { "uuid-xxx": "milk" },
  "tombstone": []
}
```

- 节点同步协议：TCP + 一行 JSON（`\n` 结尾）。命令字 `cmd` 取 `op / sync / cut_link / fix_link / set_dup / get_state / ping / push_all`。
- 日志格式（逐字对齐，C 截图用）：

```
[N1][2026-11-23 10:00:00] RECV sync from N2 | old_vc=[0, 0, 0], incoming_vc=[0, 1, 0], before_merge={apple}, after_merge={apple, bread}
[N1][2026-11-23 10:00:00] LOCAL add uuid=... goods=milk vc=[1, 0, 0]
```

日志同时写 `logs/N1.log`。

---

## 7. 验收自检

```powershell
python run.py start
python client.py --node N1 --user u --op add --goods apple
python client.py --node N2 --user u --op add --goods banana
# 等 2~3 秒后看三节点状态，应都是 {apple, banana} 且版本向量相同

python -m unittest discover tests      # 应全绿
python demo.py --case 2                # 核心分区演示，屏幕可录像
python run.py stop
```

---

## 8. 常见问题

- **改了代码节点没生效？** `python run.py start` 会先 reset 再重启；如果是手动起的窗口，要关掉重开。
- **`Address already in use`？** 上一次没杀干净，先 `python node_controller.py reset`。
- **分区后数据自己和好了？** 检查是否漏调了 `cut_link`，或 `fix_link` 被提前调用；链路开关是显式的，不会自动恢复。
- **重启后 N3 不是空的？** 对端的反熵线程会在 N3 起来后推数据过来；要展示"空"，必须在 N3 起来**之前**就 `cut_link` 隔离它。详见 [pitfalls.md](pitfalls.md)。
- 更多排坑见 [pitfalls.md](pitfalls.md)，设计细节见 [design.md](design.md)，答辩问答见 [defense_qa.md](defense_qa.md)。
