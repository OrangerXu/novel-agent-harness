"""
Stage 5: 多角色群聊场景
包含场景管理、发言调度、话题路由、跨角色一致性
"""
from .scene_manager import SceneManager, SceneConfig
from .speaker_scheduler import SpeakerScheduler, TurnStrategy
from .topic_router import TopicRouter
from .group_chat import GroupChat

__all__ = [
    "SceneManager",
    "SceneConfig",
    "SpeakerScheduler",
    "TurnStrategy",
    "TopicRouter",
    "GroupChat",
]
