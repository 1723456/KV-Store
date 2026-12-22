# -*- coding: utf-8 -*-
"""JSON 持久化：每个节点一个文件，存该节点所有用户的购物车状态。

写文件必须原子：先写临时文件再 os.replace，避免录视频 / 演示中途
进程被杀导致 json 损坏、重启读不回来。
"""

import json
import os
from pathlib import Path


def load(path):
    """读回状态；文件不存在或损坏时返回空字典，不让节点起不来。"""
    p = Path(path)
    if not p.exists():
        return {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def save(path, data):
    """原子写：写到同目录临时文件，再 replace 覆盖原文件。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())          # 尽量刷到磁盘，再 replace
    os.replace(tmp, p)                # Windows 下原子替换
