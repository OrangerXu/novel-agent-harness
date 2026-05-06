"""
Stage 5: 场景管理器
管理群聊场景的配置、状态和历史
"""
import uuid
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SceneConfig:
    """场景配置"""
    name: str
    description: str
    setting: str  # 场景设定（时间、地点、背景）
    world_rules: List[str] = field(default_factory=list)
    max_turns: int = 20  # 最大轮数
    turn_timeout: int = 30  # 每轮超时秒数
    allow_interrupt: bool = True  # 是否允许插话
    require_consensus: bool = False  # 是否需要达成共识


@dataclass
class ChatMessage:
    """群聊消息"""
    message_id: str
    character_id: str
    character_name: str
    content: str
    timestamp: str
    message_type: str = "speech"  # speech, action, thought, system
    target_character: Optional[str] = None  # 针对特定角色
    emotion: Optional[str] = None


class SceneManager:
    """
    场景管理器

    管理群聊场景的生命周期：
    1. 场景创建与配置
    2. 角色加入/离开
    3. 消息历史维护
    4. 场景状态追踪
    """

    def __init__(self):
        self.scenes: Dict[str, Dict[str, Any]] = {}

    async def create_scene(
        self,
        config: SceneConfig,
        character_ids: List[str]
    ) -> str:
        """
        创建新场景

        Args:
            config: 场景配置
            character_ids: 参与角色ID列表

        Returns:
            scene_id: 场景ID
        """
        scene_id = f"scene_{uuid.uuid4().hex[:8]}"

        self.scenes[scene_id] = {
            "id": scene_id,
            "config": config,
            "character_ids": character_ids,
            "messages": [],
            "status": "active",  # active, paused, ended
            "current_turn": 0,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "participation_count": {cid: 0 for cid in character_ids},
            "topic_stack": [],  # 话题栈
        }

        return scene_id

    async def add_message(
        self,
        scene_id: str,
        character_id: str,
        character_name: str,
        content: str,
        message_type: str = "speech",
        target_character: Optional[str] = None,
        emotion: Optional[str] = None
    ) -> ChatMessage:
        """添加消息到场景"""
        scene = self.scenes.get(scene_id)
        if not scene:
            raise ValueError(f"场景不存在: {scene_id}")

        if scene["status"] != "active":
            raise ValueError(f"场景状态不允许添加消息: {scene['status']}")

        msg = ChatMessage(
            message_id=f"msg_{uuid.uuid4().hex[:8]}",
            character_id=character_id,
            character_name=character_name,
            content=content,
            timestamp=datetime.now().isoformat(),
            message_type=message_type,
            target_character=target_character,
            emotion=emotion,
        )

        scene["messages"].append(msg)
        scene["current_turn"] += 1
        scene["updated_at"] = datetime.now().isoformat()
        scene["participation_count"][character_id] = scene["participation_count"].get(character_id, 0) + 1

        return msg

    async def get_recent_messages(
        self,
        scene_id: str,
        limit: int = 10,
        character_id: Optional[str] = None
    ) -> List[ChatMessage]:
        """获取最近消息"""
        scene = self.scenes.get(scene_id)
        if not scene:
            return []

        messages = scene["messages"]

        # 如果指定角色，过滤掉该角色的消息（用于获取他人对话）
        if character_id:
            messages = [m for m in messages if m.character_id != character_id]

        return messages[-limit:]

    async def get_scene_context(
        self,
        scene_id: str,
        for_character_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        获取场景上下文（用于角色决策）

        Returns:
            {
                "setting": str,
                "recent_messages": List[ChatMessage],
                "participants": List[str],
                "current_topic": str,
                "turn_count": int,
            }
        """
        scene = self.scenes.get(scene_id)
        if not scene:
            raise ValueError(f"场景不存在: {scene_id}")

        config = scene["config"]
        recent = await self.get_recent_messages(scene_id, limit=10, character_id=for_character_id)

        # 推断当前话题
        current_topic = self._infer_topic(scene)

        return {
            "setting": config.setting,
            "recent_messages": recent,
            "participants": scene["character_ids"],
            "current_topic": current_topic,
            "turn_count": scene["current_turn"],
            "world_rules": config.world_rules,
        }

    def _infer_topic(self, scene: Dict[str, Any]) -> str:
        """推断当前话题（简化版）"""
        messages = scene["messages"][-5:]  # 最近5条
        if not messages:
            return "开场"

        # 简单关键词匹配
        contents = " ".join([m.content for m in messages])

        topic_keywords = {
            "军事": ["兵", "战", "征", "伐", "攻", "守", "军", "马"],
            "政治": ["政", "策", "法", "律", "制", "度", "权", "位"],
            "外交": ["使", "盟", "和", "约", "贡", "聘", "邻"],
            "内政": ["民", "税", "赋", "粮", "灾", "荒", "赈"],
            "人事": ["官", "吏", "才", "贤", "荐", "举", "任"],
        }

        topic_scores = {}
        for topic, keywords in topic_keywords.items():
            score = sum(1 for kw in keywords if kw in contents)
            if score > 0:
                topic_scores[topic] = score

        if topic_scores:
            return max(topic_scores, key=topic_scores.get)

        return "一般讨论"

    async def end_scene(self, scene_id: str, reason: str = ""):
        """结束场景"""
        scene = self.scenes.get(scene_id)
        if scene:
            scene["status"] = "ended"
            scene["end_reason"] = reason
            scene["ended_at"] = datetime.now().isoformat()

    async def pause_scene(self, scene_id: str):
        """暂停场景"""
        scene = self.scenes.get(scene_id)
        if scene:
            scene["status"] = "paused"

    async def resume_scene(self, scene_id: str):
        """恢复场景"""
        scene = self.scenes.get(scene_id)
        if scene:
            scene["status"] = "active"

    def get_scene_summary(self, scene_id: str) -> Dict[str, Any]:
        """获取场景摘要"""
        scene = self.scenes.get(scene_id)
        if not scene:
            return {"error": "场景不存在"}

        config = scene["config"]
        messages = scene["messages"]

        # 统计发言
        speech_count = {}
        for msg in messages:
            if msg.message_type == "speech":
                speech_count[msg.character_name] = speech_count.get(msg.character_name, 0) + 1

        return {
            "scene_id": scene_id,
            "name": config.name,
            "status": scene["status"],
            "setting": config.setting,
            "participants": scene["character_ids"],
            "total_turns": scene["current_turn"],
            "total_messages": len(messages),
            "speech_count": speech_count,
            "created_at": scene["created_at"],
            "current_topic": self._infer_topic(scene),
        }

    def list_active_scenes(self) -> List[Dict[str, Any]]:
        """列出活跃场景"""
        return [
            {
                "scene_id": sid,
                "name": s["config"].name,
                "participants": s["character_ids"],
                "turn_count": s["current_turn"],
            }
            for sid, s in self.scenes.items()
            if s["status"] == "active"
        ]
