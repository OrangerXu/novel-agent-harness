"""
Stage 3: 角色 Agent
整合感知层、决策层（行为树）、执行层、护栏层的完整角色智能体
"""
from typing import Dict, Any, Optional
from datetime import datetime

from src.core.llm.base import LLMClient
from src.core.stage3.memory.memory_bank import MemoryBank
from src.core.stage3.behavior_tree.dsl import BTNode, DEFAULT_CHARACTER_BT, BT_TEMPLATES
from src.core.stage3.behavior_tree.executor import BehaviorTreeExecutor
from src.core.stage3.guardrail import GuardrailLayer
from src.core.stage3.role_prompt_builder import RolePromptBuilder
from src.storage.neo4j_client import Neo4jClient


class CharacterAgent:
    """角色 Agent - 完整的 Harness 实现"""

    def __init__(
        self,
        character_id: str,
        neo4j_client: Neo4jClient,
        llm_client: LLMClient,
        behavior_tree: Optional[BTNode] = None,
    ):
        self.character_id = character_id
        self.neo4j = neo4j_client
        self.llm = llm_client
        self.bt = behavior_tree or DEFAULT_CHARACTER_BT
        self.bt_executor = BehaviorTreeExecutor(llm_client)
        self.memory = MemoryBank(character_id)
        self.prompt_builder = RolePromptBuilder(neo4j_client, llm_client)
        self.guardrail: Optional[GuardrailLayer] = None
        self.role_prompt: Optional[str] = None
        self.character_data: Optional[Dict[str, Any]] = None

    async def initialize(self):
        """初始化角色 Agent"""
        # 1. 加载角色数据
        self.character_data = await self.neo4j.get_character(self.character_id)
        if not self.character_data:
            raise ValueError(f"角色不存在: {self.character_id}")

        # 2. 初始化护栏
        self.guardrail = GuardrailLayer(self.character_data)

        # 3. 初始化记忆
        await self.memory.initialize_from_character(self.character_data)

        # 4. 构建 Role Prompt
        prompt_result = await self.prompt_builder.build(self.character_id)
        self.role_prompt = prompt_result["system_prompt"]

        # 5. 选择合适的行为树模板
        self.bt = self._select_behavior_tree()

    def _select_behavior_tree(self) -> BTNode:
        """根据角色类型选择行为树"""
        keywords = self.character_data.get("personalityKeywords", [])
        name = self.character_data.get("name", "")

        # 根据性格关键词判断角色类型
        if any(kw in ["勇猛", "善战", "武将"] for kw in keywords):
            return BT_TEMPLATES.get("warrior", DEFAULT_CHARACTER_BT)
        elif any(kw in ["谋士", "智谋", "谋略"] for kw in keywords):
            return BT_TEMPLATES.get("advisor", DEFAULT_CHARACTER_BT)

        # 根据名字判断（简化版）
        if name in ["李世民", "李渊", "李建成"]:
            return DEFAULT_CHARACTER_BT

        return DEFAULT_CHARACTER_BT

    async def respond(self, user_message: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        角色响应主入口

        流程：
        1. 感知层：检索记忆
        2. 决策层：行为树选择策略
        3. 执行层：调用 LLM 生成回复
        4. 护栏层：一致性检查
        5. 更新记忆
        """
        context = context or {}

        # 1. 感知层：检索记忆
        memory_result = await self.memory.retrieve(user_message)
        memory_text = self._format_memories(memory_result)

        # 2. 构建行为树上下文
        bt_context = {
            "character_name": self.character_data.get("name", ""),
            "user_message": user_message,
            "memories": memory_text,
            "role_prompt": self.role_prompt,
            "in_dialogue": True,
            "has_emergency": context.get("has_emergency", False),
            "has_internal_affairs": context.get("has_internal_affairs", False),
            "military_advantage": context.get("military_advantage", False),
            "in_battle": context.get("in_battle", False),
            "asked_for_advice": context.get("asked_for_advice", False),
        }

        # 3. 决策层 + 执行层：行为树执行
        bt_result = await self.bt_executor.execute(self.bt, bt_context)
        response = bt_result.get("response", "")
        thought = bt_result.get("thought", "")
        execution_path = bt_result.get("execution_path", [])

        # 4. 护栏层：一致性检查
        if self.guardrail:
            validation = self.guardrail.validate(response)

            if not validation["is_valid"]:
                # 触发修复
                repair_prompt = self.guardrail.repair_prompt(
                    validation["violations"],
                    response,
                    bt_context
                )
                repaired = await self.llm.generate(repair_prompt, max_tokens=800, temperature=0.7)
                response = repaired.strip()
                thought += f" [修复: {', '.join(validation['violations'])}]"
        else:
            validation = {"is_valid": True, "violations": []}

        # 5. 更新记忆
        await self.memory.add_dialogue("user", user_message)
        await self.memory.add_dialogue("assistant", response)

        return {
            "character_id": self.character_id,
            "character_name": self.character_data.get("name", ""),
            "response": response,
            "thought": thought,
            "execution_path": execution_path,
            "memories_used": memory_result.get("memories", []),
            "validation": validation,
        }

    def _format_memories(self, memory_result: Dict[str, Any]) -> str:
        """格式化记忆为文本"""
        memories = memory_result.get("memories", [])
        if not memories:
            return "暂无相关记忆"

        lines = []
        for mem in memories[:5]:  # 最多取5条
            lines.append(f"- {mem['content']}")

        return "\n".join(lines)

    async def get_profile(self) -> Dict[str, Any]:
        """获取角色 Profile"""
        return {
            "character_id": self.character_id,
            "character_name": self.character_data.get("name", ""),
            "aliases": self.character_data.get("aliases", []),
            "faction": self.character_data.get("faction", ""),
            "appearance": self.character_data.get("appearance", ""),
            "personality_keywords": self.character_data.get("personalityKeywords", []),
            "behavior_tree": self.bt.name if self.bt else "default",
            "memory_stats": {
                "short_term": len(self.memory.short_term),
                "semantic": len(self.memory.semantic),
            },
        }
