"""
Stage 3: 长期记忆（情景记忆）
角色的人生经历，按时间线提取，存储在向量数据库中
"""
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
import hashlib


@dataclass
class LongTermMemoryEntry:
    id: str
    content: str  # 以角色第一人称视角重写
    timestamp: str  # 时间标记
    emotional_valence: float  # -1 to 1
    importance: int  # 1-5
    related_characters: List[str]
    source: str  # extracted / dialogue / summary
    embedding: Optional[List[float]] = None


class LongTermMemory:
    """长期记忆管理器（基于 ChromaDB）"""

    def __init__(self, character_id: str, persist_dir: str = "./chroma_data"):
        self.character_id = character_id
        self.persist_dir = persist_dir
        self.collection = None
        self._init_collection()

    def _init_collection(self):
        """初始化 ChromaDB 集合"""
        try:
            import chromadb
            client = chromadb.PersistentClient(path=self.persist_dir)
            self.collection = client.get_or_create_collection(
                name=f"memory_{self.character_id}",
                metadata={"character_id": self.character_id}
            )
        except ImportError:
            print("ChromaDB 未安装，长期记忆将使用内存存储")
            self.collection = None
            self._memory_store: Dict[str, dict] = {}

    def _generate_id(self, content: str) -> str:
        """生成唯一 ID"""
        return hashlib.md5(f"{self.character_id}:{content}".encode()).hexdigest()

    async def add(self, entry: LongTermMemoryEntry):
        """添加记忆"""
        if self.collection:
            self.collection.add(
                ids=[entry.id],
                documents=[entry.content],
                metadatas=[{
                    "timestamp": entry.timestamp,
                    "emotional_valence": entry.emotional_valence,
                    "importance": entry.importance,
                    "related_characters": ",".join(entry.related_characters),
                    "source": entry.source,
                }]
            )
        else:
            self._memory_store[entry.id] = {
                "content": entry.content,
                "metadata": {
                    "timestamp": entry.timestamp,
                    "emotional_valence": entry.emotional_valence,
                    "importance": entry.importance,
                    "related_characters": entry.related_characters,
                    "source": entry.source,
                }
            }

    async def retrieve(self, query: str, k: int = 5) -> List[LongTermMemoryEntry]:
        """检索相关记忆"""
        if self.collection:
            results = self.collection.query(
                query_texts=[query],
                n_results=k
            )

            entries = []
            for i in range(len(results["ids"][0])):
                doc_id = results["ids"][0][i]
                content = results["documents"][0][i]
                metadata = results["metadatas"][0][i]

                entry = LongTermMemoryEntry(
                    id=doc_id,
                    content=content,
                    timestamp=metadata.get("timestamp", ""),
                    emotional_valence=metadata.get("emotional_valence", 0.0),
                    importance=metadata.get("importance", 3),
                    related_characters=metadata.get("related_characters", "").split(","),
                    source=metadata.get("source", "unknown"),
                )
                entries.append(entry)

            return entries
        else:
            # 内存模式：简单关键词匹配
            entries = []
            for doc_id, data in self._memory_store.items():
                if any(word in data["content"] for word in query.split()):
                    entries.append(LongTermMemoryEntry(
                        id=doc_id,
                        content=data["content"],
                        timestamp=data["metadata"].get("timestamp", ""),
                        emotional_valence=data["metadata"].get("emotional_valence", 0.0),
                        importance=data["metadata"].get("importance", 3),
                        related_characters=data["metadata"].get("related_characters", []),
                        source=data["metadata"].get("source", "unknown"),
                    ))

            # 按重要性排序
            entries.sort(key=lambda x: x.importance, reverse=True)
            return entries[:k]

    async def summarize_and_store(self, short_term_entries: List[Any]):
        """将短期记忆压缩为摘要存入长期记忆"""
        if not short_term_entries:
            return

        # 构建摘要内容
        contents = [f"{e.role}: {e.content}" for e in short_term_entries]
        summary_content = f"对话摘要：{'；'.join(contents[:3])}..."

        entry = LongTermMemoryEntry(
            id=self._generate_id(summary_content),
            content=summary_content,
            timestamp=datetime.now().isoformat(),
            emotional_valence=0.0,
            importance=2,
            related_characters=[],
            source="summary"
        )

        await self.add(entry)
