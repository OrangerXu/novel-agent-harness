"""
Stage 3: 语义记忆
角色的信念、偏好、经验总结，以键值对形式存储
"""
from typing import Dict, List, Optional
from dataclasses import dataclass


@dataclass
class SemanticFact:
    key: str  # 如 "相信", "厌恶", "恐惧"
    value: str  # 如 "血浓于水", "背叛", "被遗弃"
    strength: int = 3  # 1-5，信念强度
    source: str = ""  # 来源事件或对话


class SemanticMemory:
    """语义记忆管理器"""

    def __init__(self):
        self.facts: Dict[str, SemanticFact] = {}

    def add(self, key: str, value: str, strength: int = 3, source: str = ""):
        """添加语义记忆"""
        fact_id = f"{key}:{value}"
        self.facts[fact_id] = SemanticFact(
            key=key,
            value=value,
            strength=strength,
            source=source
        )

    def get(self, key: str) -> List[SemanticFact]:
        """获取某类语义记忆"""
        return [f for f in self.facts.values() if f.key == key]

    def get_all(self) -> List[SemanticFact]:
        """获取所有语义记忆"""
        return list(self.facts.values())

    def query(self, keyword: str) -> List[SemanticFact]:
        """关键词查询"""
        results = []
        for fact in self.facts.values():
            if keyword in fact.key or keyword in fact.value:
                results.append(fact)
        return results

    def to_prompt_text(self) -> str:
        """转换为 Prompt 文本"""
        lines = ["## 深层信念与偏好"]
        for fact in self.facts.values():
            lines.append(f"- {fact.key}：{fact.value}（强度{fact.strength}/5）")
        return "\n".join(lines)

    def __len__(self):
        return len(self.facts)
