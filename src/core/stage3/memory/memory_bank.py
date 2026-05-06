"""
Stage 3: 记忆银行
整合三层记忆架构：短期记忆 + 长期记忆 + 语义记忆
"""
from typing import List, Optional, Dict, Any
from datetime import datetime

from src.core.stage3.memory.short_term import ShortTermMemory, DialogueEntry
from src.core.stage3.memory.long_term import LongTermMemory, LongTermMemoryEntry
from src.core.stage3.memory.semantic import SemanticMemory, SemanticFact


class MemoryBank:
    """记忆银行 - 三层记忆整合"""

    def __init__(self, character_id: str, persist_dir: str = "./chroma_data"):
        self.character_id = character_id
        self.short_term = ShortTermMemory(capacity=20)
        self.long_term = LongTermMemory(character_id, persist_dir)
        self.semantic = SemanticMemory()

    async def add_dialogue(self, role: str, content: str, emotional_valence: float = 0.0):
        """添加对话记录"""
        self.short_term.add(role, content, emotional_valence)

        # 检查是否需要压缩到长期记忆
        if self.short_term.is_full():
            await self._compress_short_term()

    async def _compress_short_term(self):
        """将短期记忆压缩到长期记忆"""
        entries = self.short_term.get_all()
        await self.long_term.summarize_and_store(entries)

    async def retrieve(self, query: str, k: int = 5) -> Dict[str, Any]:
        """
        加权检索记忆
        综合相关性（向量相似度）、时效性（时间衰减）、重要性（事件权重）
        """
        # 1. 获取短期记忆（最近 5 条）
        short_entries = self.short_term.get_recent(5)

        # 2. 获取长期记忆（向量检索）
        long_entries = await self.long_term.retrieve(query, k=k)

        # 3. 获取语义记忆（关键词匹配）
        semantic_entries = self.semantic.query(query)

        # 4. 加权评分
        scored_memories = []

        # 短期记忆权重高（时效性）
        for i, entry in enumerate(reversed(short_entries)):
            recency = 1.0 - (i * 0.1)  # 越近越高
            scored_memories.append({
                "content": f"{entry.role}: {entry.content}",
                "source": "short_term",
                "score": 0.5 + recency * 0.3,  # 基础分 + 时效性
                "timestamp": entry.timestamp.isoformat(),
            })

        # 长期记忆
        for entry in long_entries:
            # 计算时效性衰减
            try:
                dt = datetime.fromisoformat(entry.timestamp)
                days_ago = (datetime.now() - dt).days
                recency = max(0, 1 - days_ago / 365)
            except:
                recency = 0.5

            importance = entry.importance / 5.0
            score = 0.3 * recency + 0.2 * importance  # 相似度由向量检索保证

            scored_memories.append({
                "content": entry.content,
                "source": "long_term",
                "score": score,
                "timestamp": entry.timestamp,
            })

        # 语义记忆
        for entry in semantic_entries:
            scored_memories.append({
                "content": f"{entry.key}：{entry.value}",
                "source": "semantic",
                "score": entry.strength / 5.0 * 0.3,
                "timestamp": "",
            })

        # 按分数排序
        scored_memories.sort(key=lambda x: x["score"], reverse=True)

        return {
            "memories": scored_memories[:k],
            "short_term_count": len(short_entries),
            "long_term_count": len(long_entries),
            "semantic_count": len(semantic_entries),
        }

    async def initialize_from_character(self, character_data: Dict[str, Any]):
        """从角色数据初始化语义记忆"""
        # 从性格关键词提取信念
        keywords = character_data.get("personalityKeywords", [])
        belief_map = {
            "果决": ("相信", "果断行动", 4),
            "隐忍": ("相信", "忍耐待时", 4),
            "雄才大略": ("相信", "自己能成大事", 5),
            "重情重义": ("相信", "情义重于利益", 5),
            "刚直": ("相信", "正直不阿", 5),
            "忠诚": ("相信", "忠君报国", 5),
            "谨慎": ("相信", "小心驶得万年船", 4),
        }

        for kw in keywords:
            if kw in belief_map:
                key, value, strength = belief_map[kw]
                self.semantic.add(key, value, strength, source="性格分析")

        # 从关系提取偏好
        relations = character_data.get("relations", [])
        for rel in relations:
            rel_type = rel.get("type", "")
            if rel_type == "敌对":
                self.semantic.add("厌恶", rel.get("target", ""), 4, source="关系")
            elif rel_type in ["父子", "兄弟", "恋人"]:
                self.semantic.add("重视", rel.get("target", ""), 5, source="关系")

    def to_prompt_context(self, query: str = "") -> str:
        """生成 Prompt 可用的记忆上下文"""
        lines = ["## 记忆与经历"]

        # 短期记忆
        recent = self.short_term.get_recent(5)
        if recent:
            lines.append("### 最近对话")
            for entry in recent:
                role = "对方" if entry.role == "user" else "你"
                lines.append(f"- {role}：{entry.content}")

        # 语义记忆
        if self.semantic.get_all():
            lines.append("\n### 深层信念")
            for fact in self.semantic.get_all()[:5]:
                lines.append(f"- {fact.key}：{fact.value}")

        return "\n".join(lines)
