from typing import List, Dict, Tuple, Optional
from difflib import SequenceMatcher
from src.storage.neo4j_client import Neo4jClient
from src.core.llm.base import LLMClient
from src.models.character import Character


class EntityResolver:
    """实体消歧器：合并同一角色的不同称呼"""

    def __init__(self, neo4j_client: Neo4jClient, llm_client: LLMClient):
        self.neo4j = neo4j_client
        self.llm = llm_client

    async def resolve(self, characters: List[Character]) -> List[Character]:
        """对角色列表进行消歧，返回合并后的角色列表"""
        if len(characters) <= 1:
            return characters

        merged = []
        char_map = {}  # name -> Character

        for char in characters:
            is_merged = False

            # 1. 检查是否与已有角色同名或别名匹配
            for existing_name, existing_char in char_map.items():
                if self._name_match(char.name, existing_char):
                    # 合并别名
                    self._merge_aliases(existing_char, char)
                    is_merged = True
                    break

            # 2. 字符串相似度匹配
            if not is_merged:
                for existing_name, existing_char in char_map.items():
                    if self._string_similarity(char.name, existing_name) > 0.8:
                        self._merge_aliases(existing_char, char)
                        is_merged = True
                        break

            if not is_merged:
                char_map[char.name] = char
                merged.append(char)

        return merged

    def _name_match(self, name: str, char: Character) -> bool:
        """检查名字是否与角色名或别名匹配"""
        if name == char.name:
            return True
        if name in char.aliases:
            return True
        return False

    def _string_similarity(self, a: str, b: str) -> float:
        """计算字符串相似度"""
        return SequenceMatcher(None, a, b).ratio()

    def _merge_aliases(self, target: Character, source: Character):
        """将 source 的别名合并到 target"""
        if source.name not in target.aliases and source.name != target.name:
            target.aliases.append(source.name)
        for alias in source.aliases:
            if alias not in target.aliases and alias != target.name:
                target.aliases.append(alias)

    async def cross_validate_with_graph(self, char_a_id: str, char_b_id: str) -> float:
        """通过图谱邻域交叉验证两个角色是否为同一人"""
        neighbors_a = await self.neo4j.get_character_neighbors(char_a_id)
        neighbors_b = await self.neo4j.get_character_neighbors(char_b_id)

        if not neighbors_a or not neighbors_b:
            return 0.0

        # 计算共享邻居比例
        set_a = {(n["neighbor_id"], n["relation_type"]) for n in neighbors_a}
        set_b = {(n["neighbor_id"], n["relation_type"]) for n in neighbors_b}

        intersection = set_a & set_b
        union = set_a | set_b

        if not union:
            return 0.0

        return len(intersection) / len(union)
