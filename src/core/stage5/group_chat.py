"""
Stage 5: 群聊核心引擎
整合场景管理、发言调度、话题路由的完整群聊实现
"""
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from src.core.llm.base import LLMClient
from src.core.stage3.character_agent import CharacterAgent
from src.core.stage4.quality_controller import QualityController
from src.core.stage5.scene_manager import SceneManager, SceneConfig, ChatMessage
from src.core.stage5.speaker_scheduler import SpeakerScheduler, TurnStrategy
from src.core.stage5.topic_router import TopicRouter


@dataclass
class GroupChatTurn:
    """群聊轮次结果"""
    turn_number: int
    speaker_id: str
    speaker_name: str
    content: str
    thought: str
    topic_analysis: Dict[str, Any]
    quality_report: Optional[Dict[str, Any]]
    execution_path: List[str]


class GroupChat:
    """
    多角色群聊引擎

    核心流程：
    1. 初始化场景和角色
    2. 用户输入或系统触发
    3. 话题分析
    4. 选择发言者
    5. 生成回复
    6. 质量检查
    7. 更新场景状态
    8. 循环或结束
    """

    def __init__(
        self,
        neo4j_client,
        llm_client: LLMClient,
        quality_controller: QualityController,
        strategy: TurnStrategy = TurnStrategy.RELEVANCE
    ):
        self.neo4j = neo4j_client
        self.llm = llm_client
        self.quality = quality_controller
        self.scene_manager = SceneManager()
        self.scheduler = SpeakerScheduler(strategy)
        self.topic_router = TopicRouter()
        self.agents: Dict[str, CharacterAgent] = {}

    async def create_group_chat(
        self,
        config: SceneConfig,
        character_ids: List[str]
    ) -> str:
        """
        创建群聊场景

        Args:
            config: 场景配置
            character_ids: 参与角色ID列表

        Returns:
            scene_id: 场景ID
        """
        # 1. 创建场景
        scene_id = await self.scene_manager.create_scene(config, character_ids)

        # 2. 初始化所有角色Agent
        for char_id in character_ids:
            agent = CharacterAgent(char_id, self.neo4j, self.llm)
            await agent.initialize()
            self.agents[char_id] = agent

        # 3. 添加开场系统消息
        await self.scene_manager.add_message(
            scene_id=scene_id,
            character_id="system",
            character_name="系统",
            content=f"场景开启：{config.setting}",
            message_type="system"
        )

        return scene_id

    async def user_speak(
        self,
        scene_id: str,
        content: str,
        target_character: Optional[str] = None
    ) -> List[GroupChatTurn]:
        """
        用户发言，触发角色回应

        Args:
            scene_id: 场景ID
            content: 用户输入
            target_character: 指定回应角色（可选）

        Returns:
            List[GroupChatTurn]: 本轮所有角色回应
        """
        scene = self.scene_manager.scenes.get(scene_id)
        if not scene:
            raise ValueError(f"场景不存在: {scene_id}")

        # 1. 添加用户消息
        await self.scene_manager.add_message(
            scene_id=scene_id,
            character_id="user",
            character_name="用户",
            content=content,
            target_character=target_character
        )

        # 2. 话题分析
        topic_analysis = self.topic_router.analyze_message(
            content, "user", "用户"
        )

        # 3. 检查是否需要干预
        intervention = self.topic_router.should_intervene(topic_analysis)
        if intervention:
            await self.scene_manager.add_message(
                scene_id=scene_id,
                character_id="system",
                character_name="系统",
                content=f"[系统提示] {intervention}",
                message_type="system"
            )

        results = []

        # 4. 决定回应角色数量
        num_responses = self._decide_response_count(scene, topic_analysis)

        # 5. 生成回应
        for _ in range(num_responses):
            # 获取场景上下文
            context = await self.scene_manager.get_scene_context(
                scene_id, for_character_id=None
            )

            # 选择发言者
            last_msg = {"content": content, "character_id": "user"}
            candidate = await self.scheduler.select_next_speaker(
                context, self.agents, last_msg, target_character
            )

            if not candidate:
                break

            # 清除目标指定（只影响第一个回应者）
            target_character = None

            # 生成回复
            agent = self.agents[candidate.character_id]

            # 构建角色视角的上下文
            char_context = await self._build_character_context(
                scene_id, candidate.character_id, topic_analysis
            )

            response = await agent.respond(content, char_context)

            # 质量评估
            recent_msgs = await self.scene_manager.get_recent_messages(scene_id, limit=5)
            dialogue_history = [
                {"role": "user" if m.character_id == "user" else "assistant",
                 "content": m.content}
                for m in recent_msgs
            ]

            quality_report = None
            try:
                report = await self.quality.evaluate_dialogue_turn(
                    candidate.character_id,
                    agent.character_data,
                    dialogue_history,
                    response["response"]
                )
                quality_report = self.quality.report_to_dict(report)
            except Exception:
                pass  # 质量评估失败不影响主流程

            # 添加消息到场景
            await self.scene_manager.add_message(
                scene_id=scene_id,
                character_id=candidate.character_id,
                character_name=response["character_name"],
                content=response["response"],
                message_type="speech"
            )

            # 记录发言者
            self.scheduler.record_speaker(candidate.character_id)

            # 构建结果
            turn = GroupChatTurn(
                turn_number=scene["current_turn"],
                speaker_id=candidate.character_id,
                speaker_name=response["character_name"],
                content=response["response"],
                thought=response.get("thought", ""),
                topic_analysis=topic_analysis,
                quality_report=quality_report,
                execution_path=response.get("execution_path", [])
            )
            results.append(turn)

            # 检查话题转换
            new_analysis = self.topic_router.analyze_message(
                response["response"], candidate.character_id, response["character_name"]
            )
            if new_analysis.get("topic_shift"):
                # 话题转换可能影响后续发言者选择
                topic_analysis = new_analysis

        return results

    async def character_speak(
        self,
        scene_id: str,
        character_id: str,
        content: str
    ) -> GroupChatTurn:
        """
        指定角色发言（用于角色间自发对话）

        Args:
            scene_id: 场景ID
            character_id: 角色ID
            content: 发言内容

        Returns:
            GroupChatTurn
        """
        scene = self.scene_manager.scenes.get(scene_id)
        if not scene:
            raise ValueError(f"场景不存在: {scene_id}")

        agent = self.agents.get(character_id)
        if not agent:
            raise ValueError(f"角色未初始化: {character_id}")

        # 添加消息
        await self.scene_manager.add_message(
            scene_id=scene_id,
            character_id=character_id,
            character_name=agent.character_data.get("name", ""),
            content=content,
            message_type="speech"
        )

        # 话题分析
        topic_analysis = self.topic_router.analyze_message(
            content, character_id, agent.character_data.get("name", "")
        )

        return GroupChatTurn(
            turn_number=scene["current_turn"],
            speaker_id=character_id,
            speaker_name=agent.character_data.get("name", ""),
            content=content,
            thought="",
            topic_analysis=topic_analysis,
            quality_report=None,
            execution_path=[]
        )

    async def auto_progress(
        self,
        scene_id: str,
        num_turns: int = 1
    ) -> List[GroupChatTurn]:
        """
        自动推进群聊（角色间自发对话）

        Args:
            scene_id: 场景ID
            num_turns: 推进轮数

        Returns:
            List[GroupChatTurn]
        """
        all_results = []

        for _ in range(num_turns):
            # 获取最近消息作为触发
            recent = await self.scene_manager.get_recent_messages(scene_id, limit=1)
            if not recent:
                break

            last_msg = recent[0]
            trigger_content = last_msg.content

            # 选择下一个发言者
            context = await self.scene_manager.get_scene_context(scene_id)
            candidate = await self.scheduler.select_next_speaker(
                context, self.agents,
                {"content": trigger_content, "character_id": last_msg.character_id}
            )

            if not candidate:
                break

            # 生成回复
            agent = self.agents[candidate.character_id]
            char_context = await self._build_character_context(
                scene_id, candidate.character_id, None
            )

            response = await agent.respond(trigger_content, char_context)

            # 添加消息
            await self.scene_manager.add_message(
                scene_id=scene_id,
                character_id=candidate.character_id,
                character_name=response["character_name"],
                content=response["response"],
                message_type="speech"
            )

            self.scheduler.record_speaker(candidate.character_id)

            # 话题分析
            topic_analysis = self.topic_router.analyze_message(
                response["response"], candidate.character_id, response["character_name"]
            )

            turn = GroupChatTurn(
                turn_number=self.scene_manager.scenes[scene_id]["current_turn"],
                speaker_id=candidate.character_id,
                speaker_name=response["character_name"],
                content=response["response"],
                thought=response.get("thought", ""),
                topic_analysis=topic_analysis,
                quality_report=None,
                execution_path=response.get("execution_path", [])
            )
            all_results.append(turn)

        return all_results

    async def _build_character_context(
        self,
        scene_id: str,
        character_id: str,
        topic_analysis: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """构建角色视角的上下文"""
        scene = self.scene_manager.scenes.get(scene_id)
        config = scene["config"] if scene else SceneConfig("", "", "")

        # 获取其他参与者（排除自己）
        other_participants = [
            cid for cid in scene["character_ids"]
            if cid != character_id and cid in self.agents
        ]

        # 获取其他角色的公开信息
        other_chars = []
        for cid in other_participants:
            agent = self.agents[cid]
            other_chars.append({
                "id": cid,
                "name": agent.character_data.get("name", ""),
                "faction": agent.character_data.get("faction", ""),
            })

        context = {
            "scene_setting": config.setting,
            "other_participants": other_chars,
            "in_group_chat": True,
        }

        if topic_analysis:
            context["current_topic"] = topic_analysis.get("primary_topic", "")
            context["is_sensitive"] = topic_analysis.get("is_sensitive", False)

        return context

    def _decide_response_count(
        self,
        scene: Dict[str, Any],
        topic_analysis: Dict[str, Any]
    ) -> int:
        """决定本轮回应角色数量"""
        config = scene["config"]

        # 基础回应数
        base_count = min(2, len(scene["character_ids"]))

        # 敏感话题可能引发多人回应
        if topic_analysis.get("is_sensitive"):
            base_count = min(3, len(scene["character_ids"]))

        # 话题转换时可能只有1人回应
        if topic_analysis.get("topic_shift"):
            base_count = min(base_count, 2)

        # 不超过最大轮数限制
        remaining_turns = config.max_turns - scene["current_turn"]
        base_count = min(base_count, max(1, remaining_turns))

        return base_count

    async def get_scene_history(self, scene_id: str) -> List[Dict[str, Any]]:
        """获取场景完整历史"""
        scene = self.scene_manager.scenes.get(scene_id)
        if not scene:
            return []

        return [
            {
                "message_id": m.message_id,
                "character_id": m.character_id,
                "character_name": m.character_name,
                "content": m.content,
                "timestamp": m.timestamp,
                "message_type": m.message_type,
                "target_character": m.target_character,
            }
            for m in scene["messages"]
        ]

    async def get_scene_summary(self, scene_id: str) -> Dict[str, Any]:
        """获取场景摘要"""
        return self.scene_manager.get_scene_summary(scene_id)

    async def end_scene(self, scene_id: str, reason: str = ""):
        """结束场景"""
        await self.scene_manager.end_scene(scene_id, reason)

    async def add_system_message(self, scene_id: str, content: str):
        """添加系统消息"""
        await self.scene_manager.add_message(
            scene_id=scene_id,
            character_id="system",
            character_name="系统",
            content=content,
            message_type="system"
        )
