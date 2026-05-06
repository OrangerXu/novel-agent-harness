"""
Stage 3: 短期记忆（工作记忆）
当前对话/场景内的最近交互，容量有限（约 20 条）
"""
from collections import deque
from typing import List, Optional
from dataclasses import dataclass
from datetime import datetime


@dataclass
class DialogueEntry:
    role: str  # user / assistant
    content: str
    timestamp: datetime
    emotional_valence: float = 0.0  # -1 to 1


class ShortTermMemory:
    """短期记忆管理器"""

    def __init__(self, capacity: int = 20):
        self.capacity = capacity
        self.buffer: deque = deque(maxlen=capacity)

    def add(self, role: str, content: str, emotional_valence: float = 0.0):
        """添加对话记录"""
        entry = DialogueEntry(
            role=role,
            content=content,
            timestamp=datetime.now(),
            emotional_valence=emotional_valence
        )
        self.buffer.append(entry)

    def get_recent(self, n: int = 10) -> List[DialogueEntry]:
        """获取最近 n 条记录"""
        return list(self.buffer)[-n:]

    def get_all(self) -> List[DialogueEntry]:
        """获取所有记录"""
        return list(self.buffer)

    def is_full(self) -> bool:
        """检查是否已满"""
        return len(self.buffer) >= self.capacity

    def clear(self):
        """清空记忆"""
        self.buffer.clear()

    def to_prompt_text(self, n: int = 10) -> str:
        """转换为 Prompt 文本格式"""
        entries = self.get_recent(n)
        lines = []
        for entry in entries:
            role_name = "对方" if entry.role == "user" else "你"
            lines.append(f"{role_name}：{entry.content}")
        return "\n".join(lines)

    def __len__(self):
        return len(self.buffer)
