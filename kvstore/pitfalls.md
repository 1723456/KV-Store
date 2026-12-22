# 已知坑与排查清单

录视频 / 演示前先过一遍，避免现场翻车。每条都写了：现象 → 原因 → 代码里怎么防的 / 你该怎么排查。

## 1. 分区后数据自己和好了（自动重连）
**现象**：`cut_link` 之后等一会儿，两边数据居然又一致了，演示不出"分区期间读到不同数据"。
**原因**：有定时器在自动清除 `cut_peers`，或者反熵线程没判断链路状态就硬发。
**代码怎么防的**：`node.py` 里 `cut_peers` 只有 `cut_link` / `fix_link` 两个控制命令能改，没有任何自动清除逻辑；`_push_sync` 发送前 `if peer in self.cut_peers: continue`，`recv_sync` 接收时 `if sender in self.cut_peers: DROP`。
**排查**：`python run.py status` 看 `cut_peers` 字段，确认被切的链路还在里面；如果不在，说明有人提前调了 `fix_link`。

## 2. 向量比较写成二态，重复消息被反复合并
**现象**：同一条同步消息处理两次后 `after_merge` 不一样，或者日志里同一个状态被反复合并、版本向量虚高。
**原因**：比较时把"完全相等"并进了 `≤` 分支，或者只分"小于/不小于"两态，相等的情况误入并发。
**代码怎么防的**：`vector_clock.py:compare` 严格四态——`equal` 单独返回，`a_before_b` / `b_before_a` 用 `≤` 判定，剩下才是 `concurrent`。`tests/test_vector_clock.py::test_two_state_not_confused_with_three` 专门卡这条。
**排查**：开 `enable_dup` 跑 Case 5，看 `logs/N1.log` 里两条 `RECV` 的 `after_merge` 是否完全相同；不同就是比较写错了。

## 3. tombstone 没参与合并，删了的商品又冒回来
**现象**：A 节点删了 milk，同步到 B 后 milk 又出现了。
**原因**：合并时只 `items` 取并集，忘了把 `tombstone` 也并过去——B 那边的 items 里还有 milk，覆盖回来就复活了。
**代码怎么防的**：`crdt.py:merge` 里 `tombstone` 同样取并集。`tests/test_crdt.py::test_merge_union_tombstone` 专门测：N1 删了 milk、N2 没删，合并后 milk 保持删除。
**排查**：Case 7 跑完看 `tombstone` 字段，被删的 uuid 应该在所有节点的 tombstone 里都出现。

## 4. 重复消息导致重复计数 / 商品出现两份
**现象**：开 `enable_dup` 后，同一个商品在集合里出现两次，或版本向量多算了。
**原因**：add 时每次都新建 uuid，重复的同步如果被当成"新 add"处理就会重复；或者幂等性没做好。
**代码怎么防的**：同步走的是 `merge`，幂等（`merge(a,a)==a`），重复推同一份状态不会变；`compare` 判 `equal` 直接忽略。add 只在**本地客户端操作**时新建 uuid，同步不会触发 add。
**排查**：Case 5 后 `python node_controller.py state N1`，items 应只有 1 个 milk；日志里两条 `RECV` 的 `after_merge` 相同。

## 5. 重启后节点不是空的（无持久化演示失败）
**现象**：`start_node(N3, persist=False)` 后 N3 居然有数据，"重启为空"演示不出来。
**原因**：对端的反熵线程在 N3 刚起来、还没来得及展示时就把数据推过来了；或者 `cut_link` 下晚了。
**正确做法**：要展示"空"，必须在节点**起来之前**就 `cut_link` 把它和对端隔开——节点还没起时，活着的对端已经把它标记为 cut，等它空内存起来后对端不会推。`demo.py` Case 1/4 就是这个顺序。
**排查**：演示前在节点未启动状态先 `cut`，再起节点，立即 `python node_controller.py state <node>` 看是否为空。

## 6. JSON 写入非原子，重启读不回来 / 文件损坏
**现象**：录视频时强杀节点，重启后 `data/node_N1.json` 是半截的，`json.load` 报错或数据丢了。
**原因**：直接 `open(path, "w")` 覆盖写到一半进程被杀，文件停在中间态。
**代码怎么防的**：`storage.py:save` 先写 `.tmp` 临时文件、`fsync` 刷盘，再 `os.replace` 原子替换；`load` 捕获 `JSONDecodeError` 返回空字典，不让节点起不来。
**排查**：强杀节点后用记事本打开 json，应该是完整的；损坏的话说明没用原子写。

## 7. 端口被占用，节点起不来
**现象**：`python run.py start` 报 `Address already in use`，或 `start_node` 一直 `alive=False`。
**原因**：上一次的节点进程没杀干净（比如直接关了 IDE 没走 `stop`），端口还被占着；或者 TIME_WAIT 没释放。
**排查/修复**：先 `python node_controller.py reset`（会按 pid 和端口双杀）；还不行就 `netstat -ano | findstr :8001` 找 PID，`taskkill /F /PID <pid>`。`node.py` 绑定时设了 `SO_REUSEADDR`，正常重启不会卡 TIME_WAIT。

## 8. `stop_node` 没真正杀掉进程，"宕机"是假的
**现象**：`stop_node(N3)` 后 N3 还能响应请求，或者重启后内存数据还在。
**原因**：只停了线程没杀进程，或者 pid 文件过期指向了错误的进程。
**代码怎么防的**：`node_controller.py:stop_node` 先按 `data/node_N3.pid` 里的 pid `taskkill /F`，再按端口 `netstat` 兜底找 LISTENING 的进程杀一次，双保险。
**排查**：`stop` 后 `python run.py status` 看 N3 是否 DEAD；如果还 ALIVE，手动 `taskkill /F /PID <pid>`。

---

**演示前 30 秒自检清单**：
1. `python node_controller.py reset` 清场。
2. `python run.py start` 起节点，`run.py status` 确认三个 ALIVE、`cut_peers=[]`、`dup=False`。
3. `python -m unittest discover tests` 全绿。
4. 手动跑一遍 `python demo.py --case 2`，确认分区期间两边不同、恢复后收敛。
