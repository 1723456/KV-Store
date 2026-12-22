# 实验录制与操作流程（四窗口手动版）

> 布局：**左上＝主控窗口（敲命令）／左下＝N1(8001)／右上＝N2(8002)／右下＝N3(8003)**
> 全程手动敲命令，三个节点实时日志同时上屏，适合录像和答辩。
> 每条命令都给了「应得到的正确回复」，对不上就停下来查最后一节。

---

## 0. 先解决你刚才的报错

### 0.1 为什么会报 `can't open file 'C:\Users\HP\node.py'`

你当时在 `C:\Users\HP` 下执行 `python node.py`。`node.py` 并不在用户目录，而在项目目录里，所以 Python 找不到。

**四个窗口，每一个**打开后第一件事都是切目录。复制粘贴这两行（cmd 和 PowerShell 都能用）：

```bat
d:
cd "d:\Trae CN\工作\Trae work\bbb\kvstore"
```

> `d:` 先切到 D 盘，`cd` 再进目录。只写 `cd` 不写 `d:` 的话，cmd 不会跨盘切换，这也是常见翻车点。
> 路径里有空格和中文，**双引号必须保留**。

### 0.2 验证目录切对了

```bat
dir node.py
```

应看到类似：

```
2026/11/23  18:20             6,842 node.py
```

看到这一行就说明位置对了。如果报「找不到文件」，说明 `cd` 没成功，重做 0.1。

### 0.3 给窗口起名字（便于录像辨认）

**PowerShell 窗口**：

```powershell
$Host.UI.RawUI.WindowTitle = "主控"
```

**cmd 窗口**：

```bat
title N1-8001
```

三个节点窗口分别设成 `N1-8001`、`N2-8002`、`N3-8003`，主控窗口设成 `主控`。

---

## 1. 四窗口初始化（录之前做完，不录）

### 1.1 左上（主控）：先清场

```bat
d:
cd "d:\Trae CN\工作\Trae work\bbb\kvstore"
python node_controller.py reset
python run.py status
```

**正确回复**：

```
[controller] stop_node N1 (pid=None) killed=False
[controller] stop_node N2 (pid=None) killed=False
[controller] stop_node N3 (pid=None) killed=False
[controller] reset_all done: clean environment
N1   DEAD   port=8001
N2   DEAD   port=8002
N3   DEAD   port=8003
```

> `pid=None killed=False` 正常——本来没有节点在跑，没东西可杀。**判定依据是三行 DEAD**。

### 1.1.1 先确认你的窗口是 cmd 还是 PowerShell

看提示符：

| 提示符样子 | 是什么 | 文档里的写法 |
|---|---|---|
| `D:\Trae CN\...\kvstore>` | **cmd** | 标 `bat` 的都直接能用 |
| `PS D:\Trae CN\...\kvstore>` | **PowerShell** | 标 `bat` 的也能用；标 `powershell` 的只能用在这里 |

**只有三处是 PowerShell 专属**：`Start-Job`（8.1 并发写）、`Start-Sleep`（等待）、`$变量` 赋值。
看到报错 `'Start-Job' 不是内部或外部命令`，就说明你在 cmd 里——换用文档给的 cmd 版本即可。

### 1.2 左下：启动 N1

```bat
d:
cd "d:\Trae CN\工作\Trae work\bbb\kvstore"
python node.py --node N1 --port 8001 --persist
```

**正确回复**（进程会停在这里不返回，这是正常的）：

```
[N1][2026-11-23 19:30:02] NODE N1 up on port 8001 persist=True pid=15320
```

### 1.3 右上：启动 N2

```bat
d:
cd "d:\Trae CN\工作\Trae work\bbb\kvstore"
python node.py --node N2 --port 8002 --persist
```

**正确回复**：

```
[N2][2026-11-23 19:30:05] NODE N2 up on port 8002 persist=True pid=17844
```

### 1.4 右下：启动 N3

```bat
d:
cd "d:\Trae CN\工作\Trae work\bbb\kvstore"
python node.py --node N3 --port 8003 --persist
```

**正确回复**：

```
[N3][2026-11-23 19:30:08] NODE N3 up on port 8003 persist=True pid=19012
```

### 1.5 左上（主控）：确认三节点活着

```bat
python run.py status
```

**正确回复**：

```
N1   ALIVE  port=8001  cut_peers=[]  dup=False
N2   ALIVE  port=8002  cut_peers=[]  dup=False
N3   ALIVE  port=8003  cut_peers=[]  dup=False
```

三个 `ALIVE`、`cut_peers=[]`、`dup=False`，就可以按 `Win + G` 或录屏软件开始录了。

> **重要：手动模式绝对不要用 `python run.py start`。**
> 它会把三个节点起成**隐藏进程**，你的三个窗口就成了摆设、日志不上屏，而且抢端口会报错。手动模式只用 `node_controller.py reset` 清场。

---

## 2. 段落一：开场与架构（约 40 秒）

**镜头**：四窗口全景。

**操作**：不敲命令，鼠标指向三个节点窗口。

**台词**：
> "我们做的是购物车 KV Store。左边这一列是主控窗口，用来发命令；下面三个窗口是三个副本节点 N1、N2、N3，端口 8001 到 8003，单机上三个独立进程模拟分布式。版本向量固定三个分量，分别对应这三个节点。下面按故障模型一项一项演示。"

**判定**：三个节点窗口各有一行 `NODE Nx up on port 80xx`。

---

## 3. 段落二：正常读写与收敛（约 60 秒）

### 3.1 手机连 N1 加 apple

**左上（主控）**：

```bat
python client.py --node N1 --user test_user_001 --op add --goods apple
```

**正确回复**：

```
[2026-11-23 19:31:10] 绑定节点=N1 操作=add 商品=apple -> 当前集合={apple} 版本向量=[1, 0, 0]
```

**同时看左下（N1 窗口）会多出**：

```
[N1][2026-11-23 19:31:10] LOCAL add uuid=8f2c... goods=apple vc=[1, 0, 0]
```

### 3.2 电脑连 N2 加 banana

```bat
python client.py --node N2 --user test_user_001 --op add --goods banana
```

**正确回复**：

```
[2026-11-23 19:31:12] 绑定节点=N2 操作=add 商品=banana -> 当前集合={apple, banana} 版本向量=[1, 1, 0]
```

> 注意返回里已经有 apple 了——是 N1 异步推过来的，不是 N2 自己加的。这一点要讲出来。

**同时看右上（N2 窗口）**：

```
[N2][2026-11-23 19:31:10] RECV sync from N1 | old_vc=[0, 0, 0], incoming_vc=[1, 0, 0], before_merge={}, after_merge={apple}
[N2][2026-11-23 19:31:12] LOCAL add uuid=3a9d... goods=banana vc=[1, 1, 0]
```

### 3.3 等 2 秒看三节点一致

```bat
python -c "import time; time.sleep(2)"
python node_controller.py state N1
python node_controller.py state N2
python node_controller.py state N3
```

> **等 2 秒的写法**：这里用 `python -c "import time; time.sleep(2)"`，cmd 和 PowerShell 都能用。
> 不要用 `timeout /t 2 >nul`——它是 cmd 命令，在 PowerShell 里会报 `Input redirection is not supported`，还会生成一个叫 `nul` 的文件。
> 想用原生写法也可以：PowerShell 用 `Start-Sleep -Seconds 2`，cmd 用 `ping -n 3 127.0.0.1 >nul`。

**正确回复**（三份都一样，实际每项单独一行）：

```
{
  "items": [ "apple", "banana" ],
  "tombstone": [],
  "version_vector": [ 1, 1, 0 ]
}
```

**台词**：
> "两个客户端连的是不同节点，2 秒内三个节点都收敛到 apple 和 banana，版本向量都是 [1,1,0]。这是验收标准里'3 秒内一致'那一条。"

---

## 4. 段落三：持久化对照（约 100 秒）

> 全流程**最容易翻车**的一段。顺序错了就演示不出来。

### 4.1 先写入再杀掉 N1

**左上（主控）**：

```bat
python client.py --node N1 --user test_user_001 --op add --goods milk
python -c "import time; time.sleep(2)"
python node_controller.py stop N1
```

**正确回复**：

```
[2026-11-23 19:32:30] 绑定节点=N1 操作=add 商品=milk -> 当前集合={apple, banana, milk} 版本向量=[2, 1, 0]
[controller] stop_node N1 (pid=15320) killed=True
```

**同时看左下**：N1 窗口突然停住、回到命令提示符（进程被强杀了）。

### 4.2 有持久化重启（Case 3）

```bat
python node_controller.py start N1
python -c "import time; time.sleep(1)"
python node_controller.py state N1
```

**正确回复**：

```
[controller] start_node N1 persist=True alive=True
{
  "items": [ "apple", "banana", "milk" ],
  "tombstone": [],
  "version_vector": [ 2, 1, 0 ]
}
```

> 但注意：`start_node` 起的是**隐藏进程**，左下那个窗口此刻是空的。要在窗口里看到日志，得在左下窗口手动重跑命令（见 4.4 的做法）。这一段如果不要求日志上屏，用 controller 起也可以。

**台词**：
> "N1 进程被强杀了，内存全没了。但它开了持久化，重启会读 data/node_N1.json，milk 还在。"

### 4.3 无持久化重启（Case 4）—— 关键：先切链路，再启动

```bat
python node_controller.py stop N1
python node_controller.py cut N1 N2
python node_controller.py cut N1 N3
python node_controller.py start N1 --no-persist
python -c "import time; time.sleep(1)"
python node_controller.py state N1
```

**正确回复**：

```
[controller] stop_node N1 (pid=29980) killed=True
[controller] cut_link N1 <-> N2
[controller] cut_link N1 <-> N3
[controller] start_node N1 persist=False alive=True
{
  "items": [],
  "tombstone": [],
  "version_vector": [ 0, 0, 0 ]
}
```

**必须是空**。如果这里出现了 apple/banana/milk，说明你漏了那两行 `cut`，重来。

**为什么必须先 cut**：节点一起来，对端每 3 秒反熵推一次，1 秒内就追平了，"重启为空"根本拍不到。先切断，对端就不会推。

**台词**：
> "这回用 --no-persist，它不读 json，内存是空的。为了不让别的节点马上同步过来，我先把链路切了——你看现在是空的。"

### 4.4 恢复链路，靠同步追平

```bat
python node_controller.py fix N1 N2
python node_controller.py fix N1 N3
python -c "import time; time.sleep(2)"
python node_controller.py state N1
```

**正确回复**：

```
[controller] fix_link N1 <-> N2
[controller] fix_link N1 <-> N3
{
  "items": [ "apple", "banana", "milk" ],
  "tombstone": [],
  "version_vector": [ 2, 1, 0 ]
}
```

**台词**：
> "链路一恢复，两秒内 N1 又追平了，三个商品都回来。"

---

## 5. 段落四：网络分区双向修改（核心，约 150 秒）

### 5.1 清场并重启三节点

> 顺序很关键：**先 reset → 再重起三个节点 → 确认 ALIVE → 最后才写数据。**
> 三个节点窗口在跑 `node.py` 时**不能敲任何命令**，所有操作命令一律在**左上主控窗口**执行。

**第 1 步（左上主控）** 清场：

```bat
python node_controller.py reset
```

**第 2 步（左下 / 右上 / 右下）** 各按一次 `↑` 再回车，重跑自己的节点命令：

```bat
python node.py --node N1 --port 8001 --persist
```

（N2 窗口用 `--node N2 --port 8002`，N3 窗口用 `--node N3 --port 8003`）
每个窗口都应出现 `NODE Nx up on port 80xx`，然后**停在原地**。如果回到了 `D:\...\kvstore>` 提示符，说明进程已经退出，没起来。

**第 3 步（左上主控）** 确认（这一步不能省）：

```bat
python run.py status
```

```
N1   ALIVE  port=8001  cut_peers=[]  dup=False
N2   ALIVE  port=8002  cut_peers=[]  dup=False
N3   ALIVE  port=8003  cut_peers=[]  dup=False
```

**三个 ALIVE 才继续；有 DEAD 就回第 2 步重起，不要往下做。**

### 5.2 切断 N1 的两条链路

```bat
python node_controller.py cut N1 N2
python node_controller.py cut N1 N3
```

**正确回复**：

```
[controller] cut_link N1 <-> N2
[controller] cut_link N1 <-> N3
```

**同时看左下（N1 窗口）**：

```
[N1][2026-11-23 19:35:02] CTRL cut_link peer=N2
[N1][2026-11-23 19:35:02] CTRL cut_link peer=N3
```

**台词**：
> "把 N1 和另外两个节点之间的链路双向切断，模拟 N1 断网。这是显式开关，不会自己重连。"

### 5.3 分区期间两边各写各的

```bat
python client.py --node N1 --user test_user_001 --op add --goods milk
python client.py --node N2 --user test_user_001 --op add --goods bread
python -c "import time; time.sleep(1)"
python node_controller.py state N1
python node_controller.py state N2
```

**正确回复**：

```
[..] 绑定节点=N1 操作=add 商品=milk -> 当前集合={milk} 版本向量=[1, 0, 0]
[..] 绑定节点=N2 操作=add 商品=bread -> 当前集合={bread} 版本向量=[0, 1, 0]
{ "items": [ "milk" ],  "tombstone": [], "version_vector": [ 1, 0, 0 ] }
{ "items": [ "bread" ], "tombstone": [], "version_vector": [ 0, 1, 0 ] }
```

**判定**：N1 只有 milk、N2 只有 bread，两边不一样。**这就是分区成功的证据。**

> **为什么 N1 窗口看不到 `DROP sync from ...` 日志？**
> 因为 `cut N1 N2` 是**双向切断**：N1 那边不发也不收，N2 那边同样被标记为断开、**根本不会往 N1 发**。
> 发送端 `_push_sync` 里 `if peer in self.cut_peers: continue` 就已经拦掉了，消息到不了 N1，所以不会留下 DROP。
> **没有 DROP = 链路断得更干净**，不是出问题。DROP 只在单侧切断、或切割瞬间恰好有消息在路上（毫秒级竞态）时才会出现。

**台词（停 2 秒让观众看清）**：
> "分区期间 N1 只看到 milk，N2 只看到 bread，两边读到不同数据，这就是 AP：先保证能写。版本向量一个 [1,0,0] 一个 [0,1,0]，互不小于，说明是并发。"

### 5.4 单侧切断，演示"收到也主动丢弃"（本题必做）

> 本流程按"含加分项"录制：先只切 N1 一侧，N2 照常发，就能拍到 `DROP` 日志。

```bat
python -c "import net, node; net.send_recv(node.HOST, 8001, {'cmd': 'cut_link', 'peer': 'N2'})"
python client.py --node N2 --user test_user_001 --op add --goods bread
python -c "import time; time.sleep(2)"
```

**正确回复**：N2 的 add 正常返回，N2 分量变成 2：

```
[..] 绑定节点=N2 操作=add 商品=bread -> 当前集合={bread} 版本向量=[0, 2, 0]
```

**同时看左下（N1 窗口）**：

```
[N1][2026-11-23 19:35:40] DROP sync from N2 (link cut) user=test_user_001
```

**判定**：N2 不知道链路断了，照常发；N1 收到了，但一看发送方在 `cut_peers` 里，主动丢弃、不合并。这条日志就是"接收端也会丢"的证据。

**台词**：
> "这次只切 N1 这一侧。N2 不知道断了，照常发；N1 收到以后一看发送方是分区节点，直接丢掉，所以 N1 这边出现一行 DROP，数据也没并进来。"

> 这一笔让 N2 又写了一次 bread，所以 N2 分量是 2，下面合并结果就是 `[1, 2, 0]`。**这是预期值，不是错误。**

### 5.5 恢复链路，看合并

```bat
python node_controller.py fix N1 N2
python node_controller.py fix N1 N3
python -c "import time; time.sleep(2)"
python node_controller.py state N1
python node_controller.py state N2
python node_controller.py state N3
```

**正确回复**（三份相同）：

```
{
  "items": [ "bread", "milk" ],
  "tombstone": [],
  "version_vector": [ 1, 2, 0 ]
}
```

> `[1,2,0]` 读法：N1 本地写 1 次（milk）、N2 本地写 2 次（bread ×2，其中一次是 5.4 的 DROP 演示）、N3 写 0 次。
> **三个节点完全一致 + 集合相同 = 收敛成功**，这就是判定标准，不用纠结具体数字。
> `items` 是按商品名去重后的展示：N2 那两个 bread 其实是两个不同 uuid 的实例，屏幕上只显示一个。

**同时看左下（N1）关键日志**（只挑 `before_merge` ≠ `after_merge` 的那一行）：

```
[N1][2026-11-23 19:36:02] RECV sync from N2 | old_vc=[1, 0, 0], incoming_vc=[0, 2, 0], before_merge={milk}, after_merge={bread, milk}
```

> 判读方法：前后集合不一样 → 真的发生合并，这行要讲；`old_vc` 与 `incoming_vc` 完全相等、前后也一样 → 只是心跳重推、被 `equal` 忽略，跳过。

**台词**：
> "链路恢复后把各自状态推过去。版本向量判并发，走 OR-Set 合并取并集，milk 和 bread 都保留，谁也没覆盖谁。看这行：合并前只有 milk，合并后是 bread 和 milk。N2 那个分量是 2，因为它自己写了两次 bread。"

---

## 6. 段落五：跨分区并发删除（Case 7，约 90 秒）

### 6.1 清场重启，先让三节点都有 apple

> 顺序：**reset → 重起三个节点 → status 确认 ALIVE → 再写 apple。**
> 所有命令都在**左上主控窗口**敲；三个节点窗口只负责跑 `node.py`、让日志上屏。

**第 1 步（左上主控）** 清场：

```bat
python node_controller.py reset
```

**第 2 步（左下 / 右上 / 右下）** 各按 `↑` 再回车，重跑各自的 `node.py`：

```bat
python node.py --node N1 --port 8001 --persist
```

（N2 用 `--node N2 --port 8002`，N3 用 `--node N3 --port 8003`）
每个窗口应出现 `NODE Nx up on port 80xx` 并停在原地；回到提示符说明没起来。

**第 3 步（左上主控）** 确认：

```bat
python run.py status
```

必须三行 ALIVE 才继续。

**第 4 步（左上主控）** 写入并检查：

```bat
python client.py --node N1 --user test_user_001 --op add --goods apple
python -c "import time; time.sleep(2)"
python node_controller.py state N3
```

**正确回复**：

```
{ "items": [ "apple" ], "tombstone": [], "version_vector": [ 1, 0, 0 ] }
```

N3 也有 apple（且 `tombstone` 为空），说明同步好了。

> **常见误判**：如果 `client` 报"失败/节点无响应"，或 `state` 返回 `items: []`、`version_vector: [0,0,0]`，
> **不要以为节点是空的**——先回第 3 步跑 `python run.py status`。多半是 reset 之后忘了重起节点，
> 或者启动命令跑在了错误的目录下。`state` 对没有响应的节点会返回这个全 0 默认值。

### 6.2 分区，一边删、一边加

```bat
python node_controller.py cut N1 N2
python node_controller.py cut N1 N3
python client.py --node N1 --user test_user_001 --op remove --goods apple
python client.py --node N2 --user test_user_001 --op add --goods apple
python -c "import time; time.sleep(1)"
python node_controller.py state N1
python node_controller.py state N2
```

**正确回复**：

```
[..] 绑定节点=N1 操作=remove 商品=apple -> 当前集合={(空)} 版本向量=[2, 0, 0]
[..] 绑定节点=N2 操作=add 商品=apple -> 当前集合={apple} 版本向量=[1, 1, 0]
{ "items": [],      "tombstone": [ "8f2c..." ], "version_vector": [ 2, 0, 0 ] }
{ "items": [ "apple" ], "tombstone": [],        "version_vector": [ 1, 1, 0 ] }
```

**判定**：N1 空了且 `tombstone` 里有一个 uuid；N2 还有一个 apple。

**台词**：
> "N1 把这边的 apple 删了，N2 在分区另一边又加了一个同名 apple。关键：N2 新加的 apple 有它自己的 uuid，N1 从来没见过这个 uuid，所以删不到它。"

### 6.3 恢复，apple 必须保留

```bat
python node_controller.py fix N1 N2
python node_controller.py fix N1 N3
python -c "import time; time.sleep(2)"
python node_controller.py state N1
```

**正确回复**：

```
{
  "items": [ "apple" ],
  "tombstone": [ "8f2c..." ],
  "version_vector": [ 2, 1, 0 ]
}
```

**判定**：`items` 里 **apple 还在**，同时 `tombstone` 里也有一个 uuid —— 删的是旧实例，新实例保留。

**台词**：
> "恢复后 apple 还在。这就是 OR-Set 的观察删除：只能删自己看到过的实例。如果按商品名全局删，就会把并发新增的也删掉，那就是丢数据。"

---

## 7. 段落六：消息重复的幂等性（Case 5，约 60 秒）

### 7.1 打开重复发送

```bat
python node_controller.py reset
```

三个节点窗口 ↑ 回车重跑，然后：

```bat
python node_controller.py dup on
python client.py --node N1 --user test_user_001 --op add --goods milk
```

**正确回复**：

```
[controller] enable_dup=True
[..] 绑定节点=N1 操作=add 商品=milk -> 当前集合={milk} 版本向量=[1, 0, 0]
```

### 7.2 看右上（N2 窗口）两条一模一样的合并日志

**无需敲命令，直接看屏幕**，N2 窗口会出现：

```
[N2][2026-11-23 19:40:11] RECV sync from N1 | old_vc=[0, 0, 0], incoming_vc=[1, 0, 0], before_merge={}, after_merge={milk}
[N2][2026-11-23 19:40:11] RECV sync from N1 | old_vc=[1, 0, 0], incoming_vc=[1, 0, 0], before_merge={milk}, after_merge={milk}
```

第一条 `old_vc=[0,0,0]` 合并出 milk；第二条 `old_vc` 已经等于 `incoming_vc`，判 `equal`，直接忽略。

### 7.3 验证没有重复计数

```bat
python -c "import time; time.sleep(2)"
python node_controller.py state N1
python node_controller.py state N2
python node_controller.py dup off
```

**正确回复**：

```
{ "items": [ "milk" ], "tombstone": [], "version_vector": [ 1, 0, 0 ] }
{ "items": [ "milk" ], "tombstone": [], "version_vector": [ 1, 0, 0 ] }
[controller] enable_dup=False
```

**判定**：只有 1 个 milk（不是两份），`vc` 仍是 `[1,0,0]`（没重复计数）。

**台词**：
> "每条同步发两次。你看 N2 这两行日志一模一样，第二次判定版本向量完全相等就直接忽略了。商品没有变成两份，版本向量也没多算。这就是幂等。"

---

## 8. 段落七：同一节点并发写入（Case 6，约 60 秒）

### 8.1 用后台任务同时打 N1

> 这一步要"同时"发两个请求。先看清你的窗口类型：
> 提示符是 `D:\...\kvstore>`（不带 `PS`）= **cmd**，用下面第一段；提示符是 `PS D:\...>` = PowerShell，用第二段。

**第 1 步（左上主控）** 清场：

```bat
python node_controller.py reset
```

**第 2 步** 三个节点窗口各按 `↑` 回车重起，**第 3 步** 确认：

```bat
python run.py status
```

> 三个 ALIVE 才继续。

**第 4 步（左上主控）——cmd 窗口**，一次性粘贴：

```bat
start /b python client.py --node N1 --user test_user_001 --op add --goods orange
start /b python client.py --node N1 --user test_user_001 --op add --goods grape
python -c "import time; time.sleep(2)"
```

`start /b` 会立刻返回，两个客户端几乎同时打到 N1。

**如果是 PowerShell 窗口**，改用：

```powershell
Start-Job { python client.py --node N1 --user test_user_001 --op add --goods orange }
Start-Job { python client.py --node N1 --user test_user_001 --op add --goods grape }
Get-Job | Wait-Job | Receive-Job
```

**正确回复**（两行，顺序可能颠倒）：

```
[..] 绑定节点=N1 操作=add 商品=orange -> 当前集合={orange} 版本向量=[1, 0, 0]
[..] 绑定节点=N1 操作=add 商品=grape -> 当前集合={grape, orange} 版本向量=[2, 0, 0]
```

> 后台输出偶尔刷不出来没关系，**以 8.2 的 `state N1` 为准**：两个商品都在、`vc=[2, 0, 0]` 就说明并发写成功。

### 8.2 确认两个商品都在

```bat
python -c "import time; time.sleep(2)"
python node_controller.py state N1
```

**正确回复**：

```
{
  "items": [ "grape", "orange" ],
  "tombstone": [],
  "version_vector": [ 2, 0, 0 ]
}
```

**台词**：
> "两个请求同时打到 N1，N1 内部有一把锁，读写都在锁里完成，所以不会互相覆盖。两个商品都在，N1 分量从 1 涨到 2。"

---

## 9. 段落八：消息延迟 / 乱序（Case 8，约 60 秒）

### 9.1 准备并同步一个 apple

```bat
python node_controller.py reset
```

三个窗口 ↑ 回车重跑，然后：

```bat
python client.py --node N1 --user test_user_001 --op add --goods apple
python -c "import time; time.sleep(2)"
python node_controller.py state N1
```

**正确回复**：`{ "items": [ "apple" ], "tombstone": [], "version_vector": [ 1, 0, 0 ] }`

### 9.2 制造延迟窗口，两边各写一个

```bat
python node_controller.py cut N1 N2
python node_controller.py cut N1 N3
python client.py --node N1 --user test_user_001 --op add --goods banana
python client.py --node N2 --user test_user_001 --op add --goods cherry
python -c "import time; time.sleep(1)"
python node_controller.py state N1
python node_controller.py state N2
```

**正确回复**：

```
[..] 绑定节点=N1 操作=add 商品=banana -> 当前集合={apple, banana} 版本向量=[2, 0, 0]
[..] 绑定节点=N2 操作=add 商品=cherry -> 当前集合={apple, cherry} 版本向量=[1, 1, 0]
{ "items": [ "apple", "banana" ], ... "version_vector": [ 2, 0, 0 ] }
{ "items": [ "apple", "cherry" ], ... "version_vector": [ 1, 1, 0 ] }
```

**判定**：两边不一致（N1 没 cherry，N2 没 banana），这就是"延迟窗口"。

### 9.3 恢复，看是否都收敛

```bat
python node_controller.py fix N1 N2
python node_controller.py fix N1 N3
python -c "import time; time.sleep(2)"
python node_controller.py state N1
python node_controller.py state N2
python node_controller.py state N3
```

**正确回复**（三份相同）：

```
{ "items": [ "apple", "banana", "cherry" ], "tombstone": [], "version_vector": [ 2, 1, 0 ] }
```

**台词**：
> "消息到达顺序不影响结果，因为 merge 满足交换律和结合律。不管谁先到，最后三个节点都是这三个商品。"

---

## 10. 段落九：混合故障（Case 9，约 90 秒）

### 10.1 清场重启，先分区

```bat
python node_controller.py reset
```

三个窗口 ↑ 回车重跑，然后：

```bat
python node_controller.py cut N1 N2
python node_controller.py cut N1 N3
python client.py --node N1 --user test_user_001 --op add --goods milk
python client.py --node N2 --user test_user_001 --op add --goods bread
python -c "import time; time.sleep(1)"
```

**正确回复**：

```
[..] 绑定节点=N1 操作=add 商品=milk -> 当前集合={milk} 版本向量=[1, 0, 0]
[..] 绑定节点=N2 操作=add 商品=bread -> 当前集合={bread} 版本向量=[0, 1, 0]
```

### 10.2 让 N2 宕机

```bat
python node_controller.py stop N2
```

**正确回复**：

```
[controller] stop_node N2 (pid=17844) killed=True
```

**同时看右上（N2 窗口）**：进程消失、回到命令提示符。

### 10.3 恢复 N1–N3 链路

```bat
python node_controller.py fix N1 N3
python -c "import time; time.sleep(2)"
python node_controller.py state N1
python node_controller.py state N3
```

**正确回复**（N1、N3 已合并）：

```
{ "items": [ "bread", "milk" ], "tombstone": [], "version_vector": [ 1, 1, 0 ] }
{ "items": [ "bread", "milk" ], "tombstone": [], "version_vector": [ 1, 1, 0 ] }
```

### 10.4 在右上窗口让 N2 以空内存回来

**右上（N2 窗口）**粘贴：

```bat
python node.py --node N2 --port 8002 --no-persist
```

**正确回复**：

```
[N2][2026-11-23 19:50:30] NODE N2 up on port 8002 persist=False pid=24310
```

> 这里**故意在节点自己的窗口手动起**，这样日志能上屏。用 `node_controller.py start` 起的是隐藏进程，窗口里看不到。

### 10.5 重新打通 N1–N2，并写一笔触发同步

```bat
python node_controller.py fix N1 N2
python client.py --node N1 --user test_user_001 --op add --goods orange
python -c "import time; time.sleep(3)"
python node_controller.py state N1
python node_controller.py state N2
python node_controller.py state N3
```

**正确回复**（三份相同）：

```
{
  "items": [ "bread", "milk", "orange" ],
  "tombstone": [],
  "version_vector": [ 2, 1, 0 ]
}
```

**台词**：
> "先分区、再宕机一个节点、再恢复，N2 还是空内存回来的。最后三个节点仍然收敛到同一个集合。故障叠加也不会留下永久分叉，这就是最终一致。"

---

## 11. 段落十：单元测试与收尾（约 45 秒）

### 11.1 跑单测

```bat
python -m unittest discover tests -v
```

**正确回复**（末尾）：

```
...
test_two_state_not_confused_with_three (test_vector_clock.TestVectorClock) ... ok

----------------------------------------------------------------------
Ran 16 tests in 0.016s

OK
```

**台词**：
> "16 个测试覆盖四块：向量比较的三态、merge 的交换律结合律幂等、tombstone 语义、JSON 存取往返。全绿。"

### 11.2 看日志文件

```bat
dir logs
```

**正确回复**：

```
2026/11/23  19:50             3,214 N1.log
2026/11/23  19:50             2,988 N2.log
2026/11/23  19:50             2,754 N3.log
```

```bat
type logs\N1.log
```

能看到带 `[N1][时间]` 前缀的完整日志流，和屏幕上一致。

### 11.3 收尾

```bat
python node_controller.py reset
```

**正确回复**：

```
[controller] stop_node N1 (pid=15320) killed=True
[controller] stop_node N2 (pid=24310) killed=True
[controller] stop_node N3 (pid=19012) killed=True
[controller] reset_all done: clean environment
```

三个节点窗口会各自回到提示符。

---

## 12. 全线速查卡（打印放手边）

| 段落 | 主控窗口命令（依次） | 一句话结论 |
|---|---|---|
| 开局 | `reset` → `run.py status` → 三窗口起 node | 三节点 ALIVE |
| 基线 | `client` N1 apple → `client` N2 banana → `state`×3 | 2 秒收敛 [1,1,0] |
| 持久化 | `add milk` → `stop N1` → `start N1` → `stop N1` → `cut`×2 → `start N1 --no-persist` → `fix`×2 | 有持久化不丢，无持久化追平 |
| 分区 | `cut`×2 → `add milk`／`add bread` → `state`×2 → 单侧 cut + `add bread`（看 DROP）→ `fix`×2 → `state`×3 | 恢复后 {bread, milk}、vc=[1,2,0] |
| 并发删除 | `add apple` → `cut`×2 → `remove apple`／`add apple` → `fix`×2 | apple 保留 |
| 重复 | `dup on` → `add milk` → 看 N2 窗口两行 | 幂等不重复 |
| 同节点并发 | `Start-Job` 双写 orange/grape | 两个都在，vc=[2,0,0] |
| 乱序 | `add apple` → `cut`×2 → `add banana`／`add cherry` → `fix`×2 | 三商品都收敛 |
| 混合故障 | `cut`×2 → 写两边 → `stop N2` → `fix N1 N3` → N2 窗口起 --no-persist → `fix N1 N2` → `add orange` | 仍收敛 |
| 收尾 | `unittest discover tests` → `dir logs` → `reset` | 16 tests OK |

---

## 13. 出错对照表（照着查）

| 现象 | 原因 | 解决 |
|---|---|---|
| `can't open file 'C:\Users\HP\node.py'` | 没切到项目目录 | `d:` 然后 `cd "d:\Trae CN\工作\Trae work\bbb\kvstore"` |
| `no such file or directory: 'xxx.py'` | 同上，或文件名敲错 | `dir` 看一眼当前目录有哪些 .py |
| `timeout: Input redirection is not supported` 或多出 `nul` 文件 | 在 PowerShell 里用了 cmd 的 `timeout` | 改成 `python -c "import time; time.sleep(2)"` 或 `Start-Sleep -Seconds 2` |
| `Address already in use` / `只有 pid 对不上` | 上次没杀干净 | 主控 `python node_controller.py reset`；仍不行按 `pitfalls.md` 第 7 条 `netstat -ano \| findstr :8001` 找 PID 再 `taskkill /F /PID` |
| 三节点窗口没日志、还是 ALIVE | 用了 `run.py start` 起了隐藏进程 | `reset` 后在三个窗口手动重跑 `node.py` |
| 重启后节点不是空的 | 漏了 `cut`，或先 `start` 后 `cut` | 严格按"先 cut → 再 start --no-persist → 再查" |
| 分区后两边数据自己一样了 | 只 cut 了一条链路，N3 当了桥梁 | N1 要和 N2、N3 **各切一条**，共两条 `cut` |
| `state` 查出来是 [0,0,0] | 该节点已死，或用户不是 `test_user_001` | 确认节点 ALIVE；`client --user` 必须与 `state` 默认用户一致 |
| `client` 报"失败/节点无响应" | reset 之后忘了重起节点，或节点窗口已回到提示符 | 主控跑 `python run.py status`，有 DEAD 就按 5.1 第 2、3 步重起并确认 |
| 改了代码没生效 | 旧进程还在跑旧代码 | 三个窗口各 Ctrl+C 后重跑 `node.py` |
| `demo.py` 一跑三个窗口就没了 | demo 会杀进程换隐藏进程 | 手动模式不要跑 demo |

---

## 14. 提交前清理

```bat
python node_controller.py reset
rmdir /s /q __pycache__
rmdir /s /q tests\__pycache__
```

PowerShell 写法：

```powershell
python node_controller.py reset
Remove-Item -Recurse -Force .\__pycache__, .\tests\__pycache__ -ErrorAction SilentlyContinue
```

`data/`、`logs/` 里可以保留少量运行产物当证据，清空也没问题——第一次启动会自动重建。
