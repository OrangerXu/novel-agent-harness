"""
Mock Neo4j Client for testing without Neo4j server
用于在没有 Neo4j 服务时进行本地开发和测试
"""
from typing import List, Optional, Dict, Any
from src.models.character import Character, Relationship, Event, EventParticipation


class MockNeo4jClient:
    """内存中的 Neo4j 模拟客户端"""

    def __init__(self):
        self.characters: Dict[str, Dict] = {}
        self.relationships: List[Dict] = []
        self.events: Dict[str, Dict] = {}
        self.participations: List[Dict] = []
        self.driver = MockDriver(self)

    async def close(self):
        pass

    async def init_schema(self):
        pass

    async def create_character(self, char: Character) -> bool:
        self.characters[char.id] = {
            "id": char.id,
            "name": char.name,
            "aliases": char.aliases,
            "gender": char.gender,
            "faction": char.faction,
            "firstAppearance": char.first_appearance,
            "appearance": char.appearance,
            "personalityKeywords": char.personality_keywords,
            "socialClass": char.social_class,
            "birthYear": char.birth_year,
            "importance": char.importance,
        }
        return True

    async def create_relationship(self, rel: Relationship) -> bool:
        self.relationships.append({
            "source_id": rel.source_id,
            "target_id": rel.target_id,
            "type": rel.type,
            "strength": rel.strength,
            "description": rel.description,
            "isTimeVariant": rel.is_time_variant,
            "startTime": rel.start_time,
            "endTime": rel.end_time,
            "evolution": rel.evolution,
        })
        return True

    async def create_event(self, event: Event) -> bool:
        self.events[event.id] = {
            "id": event.id,
            "description": event.description,
            "importance": event.importance,
            "location": event.location,
            "timeMarker": event.time_marker,
            "summary": event.summary,
        }
        return True

    async def create_participation(self, p: EventParticipation) -> bool:
        self.participations.append({
            "character_id": p.character_id,
            "event_id": p.event_id,
            "role": p.role,
            "motivation": p.motivation,
        })
        return True

    async def get_character(self, character_id: str) -> Optional[Dict[str, Any]]:
        char = self.characters.get(character_id)
        if not char:
            return None

        # 构建关系
        relations = []
        for rel in self.relationships:
            if rel["source_id"] == character_id:
                target = self.characters.get(rel["target_id"], {})
                relations.append({
                    "target": target.get("name", "未知"),
                    "type": rel["type"],
                    "strength": rel["strength"]
                })

        # 构建事件
        events = []
        for part in self.participations:
            if part["character_id"] == character_id:
                evt = self.events.get(part["event_id"], {})
                events.append({
                    "event": evt.get("description", "未知"),
                    "role": part["role"]
                })

        result = dict(char)
        result["relations"] = relations
        result["events"] = events
        return result

    async def get_all_characters(self) -> List[Dict[str, Any]]:
        return [
            {"id": c["id"], "name": c["name"], "faction": c.get("faction")}
            for c in self.characters.values()
        ]

    async def find_character_by_name(self, name: str) -> Optional[str]:
        for char_id, char in self.characters.items():
            if char["name"] == name or name in char.get("aliases", []):
                return char_id
        return None

    async def get_character_neighbors(self, character_id: str) -> List[Dict[str, Any]]:
        neighbors = []
        for rel in self.relationships:
            if rel["source_id"] == character_id:
                target = self.characters.get(rel["target_id"], {})
                neighbors.append({
                    "neighbor_id": rel["target_id"],
                    "neighbor_name": target.get("name", "未知"),
                    "relation_type": rel["type"]
                })
        return neighbors


class MockDriver:
    """模拟 Neo4j Driver"""
    def __init__(self, client: MockNeo4jClient):
        self.client = client

    def session(self):
        return MockSession(self.client)


class MockSession:
    """模拟 Neo4j Session"""
    def __init__(self, client: MockNeo4jClient):
        self.client = client

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

    async def run(self, cql: str, parameters: dict = None):
        return MockResult(self.client, cql, parameters or {})


class MockResult:
    """模拟 Neo4j Result"""
    def __init__(self, client: MockNeo4jClient, cql: str, parameters: dict):
        self.client = client
        self.cql = cql
        self.parameters = parameters

    async def data(self):
        # 简单解析 CQL 返回模拟数据
        if "c.faction" in self.cql:
            # 势力分组查询
            factions = {}
            for char in self.client.characters.values():
                faction = char.get("faction")
                if faction:
                    if faction not in factions:
                        factions[faction] = {"members": [], "names": []}
                    factions[faction]["members"].append(char["id"])
                    factions[faction]["names"].append(char["name"])

            return [
                {"faction": name, "members": data["members"], "names": data["names"]}
                for name, data in factions.items()
            ]

        if "RELATION" in self.cql and "a.id IN" in self.cql:
            # 关系查询
            ids = self.parameters.get("ids", [])
            results = []
            for rel in self.client.relationships:
                if rel["source_id"] in ids and rel["target_id"] in ids:
                    source = self.client.characters.get(rel["source_id"], {})
                    target = self.client.characters.get(rel["target_id"], {})
                    results.append({
                        "a_id": rel["source_id"],
                        "a_name": source.get("name", ""),
                        "b_id": rel["target_id"],
                        "b_name": target.get("name", ""),
                        "type": rel["type"],
                        "strength": rel["strength"],
                        "description": rel.get("description", ""),
                    })
            return results

        return []
