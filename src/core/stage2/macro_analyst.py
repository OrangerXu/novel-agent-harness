"""
Stage 2: 宏观分析师
从全局视角分析世界观结构，输出势力结构图、矛盾矩阵、角色排序等
"""
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from collections import defaultdict
import json

from src.storage.neo4j_client import Neo4jClient
from src.core.llm.base import LLMClient


@dataclass
class Faction:
    name: str
    members: List[str] = field(default_factory=list)
    core_values: str = ""
    power_structure: str = ""
    typical_roles: str = ""
    conflicts: List[str] = field(default_factory=list)


@dataclass
class ConflictPair:
    char_a: str
    char_b: str
    explicit_conflict: bool = False
    implicit_conflict: bool = False
    conflict_root: str = ""  # 权力/资源/信仰/情感
    intensity: int = 3
    evolution: str = ""


@dataclass
class CharacterRank:
    character_id: str
    name: str
    degree_centrality: float = 0.0
    betweenness_centrality: float = 0.0
    pagerank: float = 0.0
    appearance_count: int = 0
    event_involvement: int = 0
    composite_score: float = 0.0


@dataclass
class WorldRule:
    category: str  # language / taboo / common_sense
    description: str
    examples: List[str] = field(default_factory=list)


@dataclass
class NarrativeArc:
    character_id: str
    arc_type: str  # hero_journey / tragedy / growth / fall / redemption
    key_turning_points: List[str] = field(default_factory=list)


@dataclass
class MacroAnalysisReport:
    factions: List[Faction] = field(default_factory=list)
    conflict_matrix: List[ConflictPair] = field(default_factory=list)
    character_ranks: List[CharacterRank] = field(default_factory=list)
    world_rules: List[WorldRule] = field(default_factory=list)
    narrative_arcs: List[NarrativeArc] = field(default_factory=list)
    top_k_characters: List[str] = field(default_factory=list)


class MacroAnalystHarness:
    """宏观分析师 Harness"""

    def __init__(self, neo4j_client: Neo4jClient, llm_client: LLMClient):
        self.neo4j = neo4j_client
        self.llm = llm_client

    async def analyze(self, top_k: int = 20) -> MacroAnalysisReport:
        """执行完整宏观分析"""
        report = MacroAnalysisReport()

        # 1. 势力结构图（社区检测）
        report.factions = await self._detect_factions()

        # 2. 角色重要性排序
        report.character_ranks = await self._rank_characters()
        report.top_k_characters = [r.character_id for r in report.character_ranks[:top_k]]

        # 3. 社会矛盾矩阵
        report.conflict_matrix = await self._build_conflict_matrix(report.top_k_characters)

        # 4. 世界观一致性规则
        report.world_rules = await self._extract_world_rules()

        # 5. 叙事弧光模板
        report.narrative_arcs = await self._identify_narrative_arcs(report.top_k_characters)

        return report

    async def _detect_factions(self) -> List[Faction]:
        """基于图论社区检测识别势力"""
        # 简化版：按 faction 属性分组
        cql = """
        MATCH (c:Character)
        WHERE c.faction IS NOT NULL
        RETURN c.faction as faction, collect(c.id) as members, collect(c.name) as names
        """
        async with self.neo4j.driver.session() as session:
            result = await session.run(cql)
            records = await result.data()

        factions = []
        for record in records:
            faction = Faction(
                name=record["faction"],
                members=record["members"]
            )
            factions.append(faction)

        # 用 LLM 总结每个势力的特征
        for faction in factions:
            await self._summarize_faction(faction)

        return factions

    async def _summarize_faction(self, faction: Faction):
        """用 LLM 总结势力特征"""
        # 获取势力成员信息
        members_info = []
        for char_id in faction.members[:5]:  # 取前5个代表
            char = await self.neo4j.get_character(char_id)
            if char:
                members_info.append(f"- {char.get('name', '')}: {', '.join(char.get('personalityKeywords', []))}")

        prompt = f"""
        请根据以下势力成员信息，总结该势力的特征：

        势力名称：{faction.name}
        成员列表：
        {chr(10).join(members_info)}

        请输出 JSON 格式：
        {{
            "core_values": "核心价值观描述",
            "power_structure": "内部权力结构描述",
            "typical_roles": "该势力典型角色类型"
        }}
        """

        try:
            result = await self.llm.generate_json(prompt)
            faction.core_values = result.get("core_values", "")
            faction.power_structure = result.get("power_structure", "")
            faction.typical_roles = result.get("typical_roles", "")
        except Exception as e:
            print(f"势力总结失败 {faction.name}: {e}")

    async def _rank_characters(self) -> List[CharacterRank]:
        """综合图论指标和叙事指标排序角色"""
        # 获取所有角色
        all_chars = await self.neo4j.get_all_characters()

        ranks = []
        for char in all_chars:
            char_id = char["id"]
            name = char["name"]

            # 计算度中心性（关系数量）
            neighbors = await self.neo4j.get_character_neighbors(char_id)
            degree = len(neighbors)

            # 获取完整信息计算其他指标
            full_char = await self.neo4j.get_character(char_id)
            importance = full_char.get("importance", 3) if full_char else 3

            # 综合评分（简化版）
            composite = degree * 0.3 + importance * 0.7

            rank = CharacterRank(
                character_id=char_id,
                name=name,
                degree_centrality=degree,
                composite_score=composite
            )
            ranks.append(rank)

        # 按综合评分排序
        ranks.sort(key=lambda x: x.composite_score, reverse=True)
        return ranks

    async def _build_conflict_matrix(self, top_k_ids: List[str]) -> List[ConflictPair]:
        """构建 Top-K 角色之间的矛盾矩阵"""
        conflicts = []

        # 获取所有关系
        cql = """
        MATCH (a:Character)-[r:RELATION]->(b:Character)
        WHERE a.id IN $ids AND b.id IN $ids
        RETURN a.id as a_id, a.name as a_name, b.id as b_id, b.name as b_name,
               r.type as type, r.strength as strength, r.description as description
        """
        async with self.neo4j.driver.session() as session:
            result = await session.run(cql, {"ids": top_k_ids})
            records = await result.data()

        # 分析每对关系
        for record in records:
            # 判断是否为冲突关系
            conflict_types = ["敌对", "竞争", "兄弟", "权力斗争", "背叛"]
            is_conflict = record["type"] in conflict_types or record["strength"] <= 2

            if is_conflict:
                pair = ConflictPair(
                    char_a=record["a_id"],
                    char_b=record["b_id"],
                    explicit_conflict=record["type"] in ["敌对", "竞争"],
                    implicit_conflict=record["type"] not in ["敌对", "竞争"],
                    conflict_root=self._infer_conflict_root(record["type"]),
                    intensity=6 - record["strength"],  # 强度越低，冲突越激烈
                    evolution=record.get("description", "")
                )
                conflicts.append(pair)

        return conflicts

    def _infer_conflict_root(self, relation_type: str) -> str:
        """推断冲突根源"""
        mapping = {
            "敌对": "权力",
            "竞争": "资源",
            "兄弟": "权力",
            "权力斗争": "权力",
            "背叛": "情感",
            "师徒": "信仰",
        }
        return mapping.get(relation_type, "利益")

    async def _extract_world_rules(self) -> List[WorldRule]:
        """提取世界观一致性规则"""
        # 简化版：返回一些通用规则模板
        # 实际应用中应该从原文提取
        rules = [
            WorldRule(
                category="language",
                description="使用古代白话或文言风格，避免现代词汇",
                examples=["互联网", "手机", "电脑"]
            ),
            WorldRule(
                category="taboo",
                description="尊重皇权等级制度",
                examples=["直呼皇帝名讳", "以下犯上"]
            ),
        ]
        return rules

    async def _identify_narrative_arcs(self, top_k_ids: List[str]) -> List[NarrativeArc]:
        """识别关键角色的叙事弧光"""
        arcs = []

        for char_id in top_k_ids[:10]:  # 只分析前10
            char = await self.neo4j.get_character(char_id)
            if not char:
                continue

            # 获取角色事件
            events = char.get("events", [])
            event_descriptions = [e.get("event", "") for e in events if e.get("event")]

            # 用 LLM 判断叙事弧光类型
            prompt = f"""
            根据以下角色的关键事件，判断其叙事弧光类型：

            角色：{char.get('name', '')}
            性格：{', '.join(char.get('personalityKeywords', []))}
            关键事件：
            {chr(10).join(event_descriptions[:5])}

            请选择一种弧光类型：
            - hero_journey: 英雄之旅
            - tragedy: 悲剧
            - growth: 成长
            - fall: 堕落
            - redemption: 救赎

            输出 JSON：
            {{
                "arc_type": "类型",
                "key_turning_points": ["转折点1", "转折点2"]
            }}
            """

            try:
                result = await self.llm.generate_json(prompt)
                arc = NarrativeArc(
                    character_id=char_id,
                    arc_type=result.get("arc_type", "growth"),
                    key_turning_points=result.get("key_turning_points", [])
                )
                arcs.append(arc)
            except Exception as e:
                print(f"弧光识别失败 {char_id}: {e}")

        return arcs

    def report_to_dict(self, report: MacroAnalysisReport) -> dict:
        """将报告转为字典"""
        return {
            "factions": [
                {
                    "name": f.name,
                    "member_count": len(f.members),
                    "core_values": f.core_values,
                    "power_structure": f.power_structure,
                    "typical_roles": f.typical_roles,
                }
                for f in report.factions
            ],
            "conflict_matrix": [
                {
                    "char_a": c.char_a,
                    "char_b": c.char_b,
                    "explicit": c.explicit_conflict,
                    "implicit": c.implicit_conflict,
                    "root": c.conflict_root,
                    "intensity": c.intensity,
                }
                for c in report.conflict_matrix
            ],
            "character_ranks": [
                {
                    "id": r.character_id,
                    "name": r.name,
                    "composite_score": r.composite_score,
                }
                for r in report.character_ranks[:20]
            ],
            "top_k_characters": report.top_k_characters,
            "world_rules": [
                {
                    "category": r.category,
                    "description": r.description,
                }
                for r in report.world_rules
            ],
            "narrative_arcs": [
                {
                    "character_id": a.character_id,
                    "arc_type": a.arc_type,
                    "turning_points": a.key_turning_points,
                }
                for a in report.narrative_arcs
            ],
        }
