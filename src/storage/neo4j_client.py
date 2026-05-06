from neo4j import AsyncGraphDatabase
from typing import List, Optional, Dict, Any
from src.models.character import Character, Relationship, Event, EventParticipation
from config.settings import settings


class Neo4jClient:
    def __init__(self):
        self.driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password)
        )

    async def close(self):
        await self.driver.close()

    async def init_schema(self):
        """初始化约束和索引"""
        async with self.driver.session() as session:
            constraints = [
                "CREATE CONSTRAINT character_id IF NOT EXISTS FOR (c:Character) REQUIRE c.id IS UNIQUE",
                "CREATE CONSTRAINT event_id IF NOT EXISTS FOR (e:Event) REQUIRE e.id IS UNIQUE",
            ]
            indexes = [
                "CREATE INDEX character_name IF NOT EXISTS FOR (c:Character) ON (c.name)",
                "CREATE INDEX relation_type IF NOT EXISTS FOR ()-[r:RELATION]-() ON (r.type)",
            ]
            for cql in constraints + indexes:
                try:
                    await session.run(cql)
                except Exception as e:
                    print(f"Schema init warning: {e}")

    async def create_character(self, char: Character) -> bool:
        cql = """
        MERGE (c:Character {id: $id})
        SET c.name = $name,
            c.aliases = $aliases,
            c.gender = $gender,
            c.faction = $faction,
            c.firstAppearance = $first_appearance,
            c.appearance = $appearance,
            c.personalityKeywords = $personality_keywords,
            c.socialClass = $social_class,
            c.birthYear = $birth_year,
            c.importance = $importance
        RETURN c.id
        """
        async with self.driver.session() as session:
            result = await session.run(cql, {
                "id": char.id,
                "name": char.name,
                "aliases": char.aliases,
                "gender": char.gender,
                "faction": char.faction,
                "first_appearance": char.first_appearance,
                "appearance": char.appearance,
                "personality_keywords": char.personality_keywords,
                "social_class": char.social_class,
                "birth_year": char.birth_year,
                "importance": char.importance,
            })
            record = await result.single()
            return record is not None

    async def create_relationship(self, rel: Relationship) -> bool:
        cql = """
        MATCH (a:Character {id: $source_id}), (b:Character {id: $target_id})
        MERGE (a)-[r:RELATION]->(b)
        SET r.type = $type,
            r.strength = $strength,
            r.description = $description,
            r.isTimeVariant = $is_time_variant,
            r.startTime = $start_time,
            r.endTime = $end_time,
            r.evolution = $evolution
        RETURN r.type
        """
        async with self.driver.session() as session:
            result = await session.run(cql, {
                "source_id": rel.source_id,
                "target_id": rel.target_id,
                "type": rel.type,
                "strength": rel.strength,
                "description": rel.description,
                "is_time_variant": rel.is_time_variant,
                "start_time": rel.start_time,
                "end_time": rel.end_time,
                "evolution": rel.evolution,
            })
            record = await result.single()
            return record is not None

    async def create_event(self, event: Event) -> bool:
        cql = """
        MERGE (e:Event {id: $id})
        SET e.description = $description,
            e.importance = $importance,
            e.location = $location,
            e.timeMarker = $time_marker,
            e.summary = $summary
        RETURN e.id
        """
        async with self.driver.session() as session:
            result = await session.run(cql, {
                "id": event.id,
                "description": event.description,
                "importance": event.importance,
                "location": event.location,
                "time_marker": event.time_marker,
                "summary": event.summary,
            })
            record = await result.single()
            return record is not None

    async def create_participation(self, p: EventParticipation) -> bool:
        cql = """
        MATCH (c:Character {id: $character_id}), (e:Event {id: $event_id})
        MERGE (c)-[r:PARTICIPATE]->(e)
        SET r.role = $role,
            r.motivation = $motivation
        RETURN r.role
        """
        async with self.driver.session() as session:
            result = await session.run(cql, {
                "character_id": p.character_id,
                "event_id": p.event_id,
                "role": p.role,
                "motivation": p.motivation,
            })
            record = await result.single()
            return record is not None

    async def get_character(self, character_id: str) -> Optional[Dict[str, Any]]:
        cql = """
        MATCH (c:Character {id: $id})
        OPTIONAL MATCH (c)-[r:RELATION]->(other:Character)
        OPTIONAL MATCH (c)-[p:PARTICIPATE]->(e:Event)
        RETURN c,
               collect(DISTINCT {target: other.name, type: r.type, strength: r.strength}) as relations,
               collect(DISTINCT {event: e.description, role: p.role}) as events
        """
        async with self.driver.session() as session:
            result = await session.run(cql, {"id": character_id})
            record = await result.single()
            if not record:
                return None
            char = dict(record["c"])
            char["relations"] = record["relations"]
            char["events"] = record["events"]
            return char

    async def get_all_characters(self) -> List[Dict[str, Any]]:
        cql = "MATCH (c:Character) RETURN c.id as id, c.name as name, c.faction as faction"
        async with self.driver.session() as session:
            result = await session.run(cql)
            records = await result.data()
            return records

    async def find_character_by_name(self, name: str) -> Optional[str]:
        """通过名字查找角色ID，用于实体消歧"""
        cql = """
        MATCH (c:Character)
        WHERE c.name = $name OR $name IN c.aliases
        RETURN c.id as id
        LIMIT 1
        """
        async with self.driver.session() as session:
            result = await session.run(cql, {"name": name})
            record = await result.single()
            return record["id"] if record else None

    async def get_character_neighbors(self, character_id: str) -> List[Dict[str, Any]]:
        """获取角色的关系邻居，用于实体消歧验证"""
        cql = """
        MATCH (c:Character {id: $id})-[r:RELATION]-(other:Character)
        RETURN other.id as neighbor_id, other.name as neighbor_name, r.type as relation_type
        """
        async with self.driver.session() as session:
            result = await session.run(cql, {"id": character_id})
            return await result.data()
