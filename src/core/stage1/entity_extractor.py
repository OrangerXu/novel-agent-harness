import json
import uuid
from typing import List, Tuple
from src.core.llm.base import LLMClient
from src.models.character import Character, Relationship, Event, EventParticipation, ExtractedEntities


EXTRACTION_PROMPT = """你是一个专业的文学分析助手。请从以下小说文本中提取角色、关系和事件信息。

要求：
1. 角色实体：提取角色名、别名、性别、所属势力、外貌特征、性格关键词
2. 关系：提取角色之间的关系，包括关系类型（父子/师徒/敌对/同盟/恋人/主仆等）、关系强度（1-5）
3. 事件：提取重要事件，包括参与角色、事件描述、重要性（1-5）、地点、时间标记

请严格按照以下 JSON 格式输出：
{
    "characters": [
        {
            "id": "char_xxx",
            "name": "角色名",
            "aliases": ["别名1", "别名2"],
            "gender": "男/女",
            "faction": "所属势力",
            "first_appearance": "章节标记",
            "appearance": "外貌描述",
            "personality_keywords": ["关键词1", "关键词2"],
            "social_class": "社会阶层",
            "importance": 3
        }
    ],
    "relationships": [
        {
            "source_id": "char_xxx",
            "target_id": "char_xxx",
            "type": "关系类型",
            "strength": 3,
            "description": "关系描述"
        }
    ],
    "events": [
        {
            "id": "evt_xxx",
            "description": "事件描述",
            "importance": 3,
            "location": "地点",
            "time_marker": "时间标记"
        }
    ],
    "participations": [
        {
            "character_id": "char_xxx",
            "event_id": "evt_xxx",
            "role": "参与角色",
            "motivation": "动机"
        }
    ]
}

注意：
- 如果文本中没有明确信息，可以留空或使用合理推断
- 关系强度 1=很弱，5=很强
- 事件重要性 1=次要，5=核心剧情
- 确保所有 ID 在同一文本块内唯一

文本内容：
{content}
"""


class EntityExtractor:
    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client

    async def extract(self, chunk) -> Tuple[List[Character], List[Relationship], List[Event], List[EventParticipation]]:
        """从文本块中提取实体"""
        prompt = EXTRACTION_PROMPT.format(content=chunk.content)

        try:
            result = await self.llm.generate_json(prompt)
        except Exception as e:
            print(f"LLM 提取失败: {e}")
            return [], [], [], []

        entities = self._parse_result(result)
        return entities.characters, entities.relationships, entities.events, entities.participations

    def _parse_result(self, result: dict) -> ExtractedEntities:
        """解析 LLM 返回的 JSON 为模型对象"""
        characters = []
        for c in result.get("characters", []):
            char = Character(
                id=c.get("id", f"char_{uuid.uuid4().hex[:8]}"),
                name=c.get("name", "未知"),
                aliases=c.get("aliases", []),
                gender=c.get("gender"),
                faction=c.get("faction"),
                first_appearance=c.get("first_appearance"),
                appearance=c.get("appearance"),
                personality_keywords=c.get("personality_keywords", []),
                social_class=c.get("social_class"),
                importance=c.get("importance", 3),
            )
            characters.append(char)

        relationships = []
        for r in result.get("relationships", []):
            rel = Relationship(
                source_id=r.get("source_id", ""),
                target_id=r.get("target_id", ""),
                type=r.get("type", "未知"),
                strength=r.get("strength", 3),
                description=r.get("description"),
            )
            relationships.append(rel)

        events = []
        for e in result.get("events", []):
            event = Event(
                id=e.get("id", f"evt_{uuid.uuid4().hex[:8]}"),
                description=e.get("description", "未知事件"),
                importance=e.get("importance", 3),
                location=e.get("location"),
                time_marker=e.get("time_marker"),
                summary=e.get("description"),
            )
            events.append(event)

        participations = []
        for p in result.get("participations", []):
            part = EventParticipation(
                character_id=p.get("character_id", ""),
                event_id=p.get("event_id", ""),
                role=p.get("role"),
                motivation=p.get("motivation"),
            )
            participations.append(part)

        return ExtractedEntities(
            characters=characters,
            relationships=relationships,
            events=events,
            participations=participations,
        )
