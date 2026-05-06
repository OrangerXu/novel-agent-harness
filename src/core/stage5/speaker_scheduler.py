"""
Stage 5: 发言调度器
决定群聊中哪个角色在何时发言
"""
import random
from enum import Enum
from typing import Dict, Any, List, Optional
from dataclasses import dataclass


class TurnStrategy(Enum):
    """发言策略"""
    ROUND_ROBIN = "round_robin"      # 轮流发言
    RELEVANCE = "relevance"          # 相关性优先
    DOMINANCE = "dominance"          # 权势优先
    EMOTION = "emotion"              # 情绪驱动
    RANDOM = "random"                # 随机
    USER_DIRECTED = "user_directed"  # 用户指定


@dataclass
class SpeakerCandidate:
    """发言候选"""
    character_id: str
    character_name: str
    score: float
    reason: str


class SpeakerScheduler:
    """
    发言调度器

    调度策略：
    1. Round Robin: 轮流，确保每人都有机会
    2. Relevance: 与话题最相关的角色优先
    3. Dominance: 权势高的角色（皇帝、主公）优先发言或总结
    4. Emotion: 情绪激动的角色可能打断或强烈要求发言
    5. Random: 随机选择，增加自然感
    6. User Directed: 用户指定特定角色回应
    """

    def __init__(self, strategy: TurnStrategy = TurnStrategy.RELEVANCE):
        self.strategy = strategy
        self.last_speaker_index = -1
        self.speaker_history: List[str] = []
        self.interrupt_queue: List[str] = []  # 插话队列

    async def select_next_speaker(
        self,
        scene_context: Dict[str, Any],
        character_agents: Dict[str, Any],
        last_message: Optional[Dict[str, Any]] = None,
        user_directed: Optional[str] = None
    ) -> Optional[SpeakerCandidate]:
        """
        选择下一个发言者

        Args:
            scene_context: 场景上下文
            character_agents: 角色Agent字典
            last_message: 上一条消息
            user_directed: 用户指定的角色ID

        Returns:
            SpeakerCandidate or None
        """
        # 用户指定优先
        if user_directed and user_directed in character_agents:
            agent = character_agents[user_directed]
            return SpeakerCandidate(
                character_id=user_directed,
                character_name=agent.character_data.get("name", ""),
                score=1.0,
                reason="用户指定"
            )

        # 检查插话队列
        if self.interrupt_queue:
            char_id = self.interrupt_queue.pop(0)
            if char_id in character_agents:
                agent = character_agents[char_id]
                return SpeakerCandidate(
                    character_id=char_id,
                    character_name=agent.character_data.get("name", ""),
                    score=0.95,
                    reason="插话"
                )

        # 根据策略选择
        candidates = await self._score_candidates(
            scene_context, character_agents, last_message
        )

        if not candidates:
            return None

        # 根据策略排序/选择
        if self.strategy == TurnStrategy.ROUND_ROBIN:
            return self._round_robin_select(candidates)
        elif self.strategy == TurnStrategy.RELEVANCE:
            return max(candidates, key=lambda c: c.score)
        elif self.strategy == TurnStrategy.DOMINANCE:
            return max(candidates, key=lambda c: c.score)
        elif self.strategy == TurnStrategy.EMOTION:
            return max(candidates, key=lambda c: c.score)
        elif self.strategy == TurnStrategy.RANDOM:
            return random.choice(candidates)

        return candidates[0]

    async def _score_candidates(
        self,
        scene_context: Dict[str, Any],
        character_agents: Dict[str, Any],
        last_message: Optional[Dict[str, Any]]
    ) -> List[SpeakerCandidate]:
        """为所有候选角色打分"""
        candidates = []
        participants = scene_context.get("participants", [])
        recent_messages = scene_context.get("recent_messages", [])
        current_topic = scene_context.get("current_topic", "")

        for char_id in participants:
            if char_id not in character_agents:
                continue

            agent = character_agents[char_id]
            char_data = agent.character_data
            char_name = char_data.get("name", "")

            score = 0.5  # 基础分
            reasons = []

            # 1. 避免连续发言
            if self.speaker_history and self.speaker_history[-1] == char_id:
                score -= 0.3
                reasons.append("刚发言过")

            # 2. 话题相关性
            topic_relevance = self._calculate_topic_relevance(
                char_data, current_topic
            )
            score += topic_relevance * 0.3
            if topic_relevance > 0.5:
                reasons.append(f"与话题'{current_topic}'相关")

            # 3. 被直接提及
            if last_message and char_name in (last_message.get("content", "")):
                score += 0.4
                reasons.append("被直接提及")

            # 4. 权势/重要性
            importance = char_data.get("importance", 3)
            score += (importance - 3) * 0.05
            if importance >= 5:
                reasons.append("地位重要")

            # 5. 参与度平衡
            participation = scene_context.get("participation_count", {}).get(char_id, 0)
            avg_participation = sum(
                scene_context.get("participation_count", {}).get(cid, 0)
                for cid in participants
            ) / len(participants) if participants else 0

            if participation < avg_participation:
                score += 0.2
                reasons.append("发言较少")

            # 6. 关系相关性（如果上一条消息来自某角色）
            if recent_messages:
                last_msg = recent_messages[-1]
                if hasattr(last_msg, 'character_id') and last_msg.character_id != char_id:
                    # 检查是否与该角色有关系
                    relations = char_data.get("relations", [])
                    for rel in relations:
                        if rel.get("target") == last_msg.character_name:
                            score += 0.15
                            reasons.append(f"与{last_msg.character_name}有关系")
                            break

            candidates.append(SpeakerCandidate(
                character_id=char_id,
                character_name=char_name,
                score=min(1.0, max(0.0, score)),
                reason="; ".join(reasons) if reasons else "一般参与"
            ))

        return candidates

    def _calculate_topic_relevance(
        self,
        char_data: Dict[str, Any],
        topic: str
    ) -> float:
        """计算角色与话题的相关性"""
        # 基于角色性格关键词和话题的匹配
        personality = char_data.get("personalityKeywords", [])
        faction = char_data.get("faction", "")

        topic_role_map = {
            "军事": ["勇猛", "善战", "武将", "果决"],
            "政治": ["谋略", "智谋", "谋士", "雄才大略"],
            "外交": ["圆滑", "善辩", "机智"],
            "内政": ["仁慈", "爱民", "勤俭"],
            "人事": ["慧眼", "知人", "善任"],
        }

        relevant_traits = topic_role_map.get(topic, [])
        if not relevant_traits:
            return 0.5

        matches = sum(1 for trait in relevant_traits if trait in personality)
        return min(1.0, matches / len(relevant_traits) + 0.3)

    def _round_robin_select(
        self,
        candidates: List[SpeakerCandidate]
    ) -> SpeakerCandidate:
        """轮流选择"""
        self.last_speaker_index = (self.last_speaker_index + 1) % len(candidates)
        return candidates[self.last_speaker_index]

    def request_interrupt(self, character_id: str):
        """请求插话"""
        if character_id not in self.interrupt_queue:
            self.interrupt_queue.append(character_id)

    def record_speaker(self, character_id: str):
        """记录发言者"""
        self.speaker_history.append(character_id)
        # 只保留最近20条
        if len(self.speaker_history) > 20:
            self.speaker_history = self.speaker_history[-20:]

    def get_speaker_stats(self) -> Dict[str, int]:
        """获取发言统计"""
        stats = {}
        for speaker in self.speaker_history:
            stats[speaker] = stats.get(speaker, 0) + 1
        return stats
