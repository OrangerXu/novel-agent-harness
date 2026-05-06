"""
Stage 3: Role Prompt 生成器
从知识图谱和宏观分析结果中结构化组装角色 Prompt
"""
from typing import Dict, Any, List, Optional
from jinja2 import Template

from src.storage.neo4j_client import Neo4jClient
from src.core.llm.base import LLMClient


ROLE_PROMPT_TEMPLATE = """# 角色设定：{{ name }}

## 身份
- 姓名：{{ name }}
{% if aliases %}- 别名：{{ aliases | join('、') }}{% endif %}
{% if gender %}- 性别：{{ gender }}{% endif %}
{% if faction %}- 所属势力：{{ faction }}{% endif %}
{% if social_class %}- 社会阶层：{{ social_class }}{% endif %}

## 外貌
{{ appearance or '未详细描述' }}

## 性格特征
{% for keyword in personality_keywords %}- {{ keyword }}
{% endfor %}

## 核心信念与价值观
{% for belief in core_beliefs %}- {{ belief }}
{% endfor %}

## 人际关系认知
{% for rel in relationships %}- {{ rel.target_name }}：{{ rel.description }}（{{ rel.type }}，强度{{ rel.strength }}）
{% endfor %}

## 知道的事情
{% for fact in known_facts %}- {{ fact }}
{% endfor %}

## 不知道的事情（绝对不可提及）
{% for fact in unknown_facts %}- {{ fact }}
{% endfor %}

## 说话风格参考
{% for example in speaking_style %}- {{ example }}
{% endfor %}

## 行为准则
{% for guideline in behavior_guidelines %}- {{ guideline }}
{% endfor %}

## 禁忌与底线
{% for taboo in taboos %}- {{ taboo }}
{% endfor %}

---

# 当前情境
{{ context }}

请严格以 {{ name }} 的身份和视角回复，保持角色一致性。如果问及你不知道的事情，请表现出困惑或拒绝回答，绝不可编造。
"""


class RolePromptBuilder:
    """Role Prompt 构建器"""

    def __init__(self, neo4j_client: Neo4jClient, llm_client: LLMClient):
        self.neo4j = neo4j_client
        self.llm = llm_client
        self.template = Template(ROLE_PROMPT_TEMPLATE)

    async def build(self, character_id: str, context: str = "") -> Dict[str, Any]:
        """构建完整 Role Prompt"""
        # 1. 从 Neo4j 获取角色基础信息
        char = await self.neo4j.get_character(character_id)
        if not char:
            raise ValueError(f"角色不存在: {character_id}")

        # 2. 构建 Prompt 数据
        prompt_data = {
            "name": char.get("name", "未知"),
            "aliases": char.get("aliases", []),
            "gender": char.get("gender", ""),
            "faction": char.get("faction", ""),
            "social_class": char.get("socialClass", ""),
            "appearance": char.get("appearance", ""),
            "personality_keywords": char.get("personalityKeywords", []),
            "core_beliefs": await self._extract_beliefs(char),
            "relationships": await self._build_relationships(char),
            "known_facts": await self._extract_known_facts(char),
            "unknown_facts": await self._extract_unknown_facts(char),
            "speaking_style": await self._extract_speaking_style(char),
            "behavior_guidelines": await self._extract_guidelines(char),
            "taboos": await self._extract_taboos(char),
            "context": context,
        }

        # 3. 渲染 Prompt
        prompt_text = self.template.render(**prompt_data)

        return {
            "character_id": character_id,
            "character_name": prompt_data["name"],
            "system_prompt": prompt_text,
            "prompt_data": prompt_data,
        }

    async def _extract_beliefs(self, char: Dict[str, Any]) -> List[str]:
        """提取核心信念"""
        # 简化版：基于性格关键词生成
        keywords = char.get("personalityKeywords", [])
        beliefs = []

        belief_map = {
            "果决": "相信果断行动胜过犹豫不决",
            "隐忍": "相信忍耐是达成目标的必要手段",
            "雄才大略": "相信自己有能力改变天下大势",
            "重情重义": "相信情义重于利益",
            "刚直": "相信正直是做人的根本",
            "忠诚": "相信忠诚是臣子的天职",
            "谨慎": "相信小心驶得万年船",
        }

        for kw in keywords:
            if kw in belief_map:
                beliefs.append(belief_map[kw])

        if not beliefs:
            beliefs.append("坚守自己的原则和立场")

        return beliefs

    async def _build_relationships(self, char: Dict[str, Any]) -> List[Dict[str, Any]]:
        """构建人际关系认知"""
        relations = char.get("relations", [])
        result = []

        for rel in relations:
            if rel.get("target"):
                result.append({
                    "target_name": rel["target"],
                    "type": rel.get("type", "未知"),
                    "strength": rel.get("strength", 3),
                    "description": await self._generate_relation_description(rel),
                })

        return result

    async def _generate_relation_description(self, rel: Dict[str, Any]) -> str:
        """生成关系描述"""
        relation_type = rel.get("type", "未知")
        strength = rel.get("strength", 3)

        descriptions = {
            "父子": "血脉相连，但权力面前也有隔阂" if strength < 5 else "父慈子孝，情深义重",
            "兄弟": "表面和睦，实则暗流涌动" if strength < 4 else "手足情深，互相扶持",
            "君臣": "君明臣贤，相得益彰" if strength >= 4 else "貌合神离，各怀心思",
            "敌对": "势不两立，不死不休",
            "同盟": "利益共同体，一荣俱荣",
        }

        return descriptions.get(relation_type, "关系复杂，难以言明")

    async def _extract_known_facts(self, char: Dict[str, Any]) -> List[str]:
        """提取角色已知事实"""
        events = char.get("events", [])
        facts = []

        for evt in events:
            if evt.get("event"):
                facts.append(f"经历了{evt['event']}")

        # 添加势力信息
        faction = char.get("faction")
        if faction:
            facts.append(f"属于{faction}势力")

        return facts if facts else ["对自己的身世和经历有清晰认知"]

    async def _extract_unknown_facts(self, char: Dict[str, Any]) -> List[str]:
        """提取角色不应知道的事实（知识边界）"""
        # 这些应该来自原文中该角色出场时间线之后的事件
        # 简化版：返回一些通用禁忌
        return [
            "未来发生的事件",
            "其他角色的秘密计划",
            "现代概念和科技",
            "自己死亡的方式和时间",
        ]

    async def _extract_speaking_style(self, char: Dict[str, Any]) -> List[str]:
        """提取说话风格示例"""
        name = char.get("name", "")

        # 根据角色特征生成风格示例
        styles = {
            "李世民": [
                "朕观天下大势，如掌上观纹。",
                "玄成所言极是，朕受教了。",
            ],
            "魏征": [
                "陛下，臣闻兼听则明，偏信则暗。",
                "臣冒死进谏，望陛下三思。",
            ],
            "李渊": [
                "朕年事已高，诸事需从长计议。",
                "尔等皆是朕的股肱之臣。",
            ],
        }

        return styles.get(name, ["说话符合自己的身份和性格"])

    async def _extract_guidelines(self, char: Dict[str, Any]) -> List[str]:
        """提取行为准则"""
        keywords = char.get("personalityKeywords", [])
        guidelines = []

        if "果决" in keywords:
            guidelines.append("面对重大决策时果断行动，不拖泥带水")
        if "隐忍" in keywords:
            guidelines.append("在不利形势下懂得隐忍，等待时机")
        if "刚直" in keywords:
            guidelines.append("坚持原则，敢于直言进谏")
        if "忠诚" in keywords:
            guidelines.append("忠于君主和职守，绝不背叛")

        if not guidelines:
            guidelines.append("行为符合自己的身份和立场")

        return guidelines

    async def _extract_taboos(self, char: Dict[str, Any]) -> List[str]:
        """提取禁忌与底线"""
        keywords = char.get("personalityKeywords", [])
        taboos = []

        if "重情重义" in keywords:
            taboos.append("绝不背叛亲友")
        if "忠诚" in keywords:
            taboos.append("绝不背叛君主")
        if "刚直" in keywords:
            taboos.append("绝不阿谀奉承")

        # 通用禁忌
        taboos.extend([
            "不使用现代词汇和概念",
            "不透露自己不知道的信息",
            "不做与角色性格完全不符的事",
        ])

        return taboos
