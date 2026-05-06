"""
Stage 5: 话题路由器
分析对话内容，路由到相关角色，检测话题转换
"""
import re
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass


@dataclass
class TopicShift:
    """话题转换"""
    from_topic: str
    to_topic: str
    trigger_message: str
    confidence: float


class TopicRouter:
    """
    话题路由器

    功能：
    1. 实时话题检测与分类
    2. 话题转换检测
    3. 角色-话题相关性匹配
    4. 敏感话题拦截
    """

    # 话题关键词映射
    TOPIC_KEYWORDS = {
        "军事": ["兵", "战", "征", "伐", "攻", "守", "军", "马", "将", "士", "卒", "阵", "刃", "弓", "弩", "甲", "骑", "步"],
        "政治": ["政", "策", "法", "律", "制", "度", "权", "位", "位", "职", "官", "吏", "诏", "旨", "敕", "令"],
        "外交": ["使", "盟", "和", "约", "贡", "聘", "邻", "邦", "国", "交", "往来", "修好", "通好"],
        "内政": ["民", "税", "赋", "粮", "灾", "荒", "赈", "仓", "库", "钱", "银", "田", "地", "户籍"],
        "人事": ["官", "吏", "才", "贤", "荐", "举", "任", "用", "罢", "黜", "升", "迁", "调", "补"],
        "宫廷": ["宫", "殿", "妃", "嫔", "后", "太子", "皇子", "公主", "宗室", "外戚", "宦官"],
        "谋略": ["计", "策", "谋", "略", "算", "策", "智", "诈", "间", "反间", "埋伏", "诱敌"],
        "忠义": ["忠", "义", "节", "孝", "信", "诚", "誓", "盟", "肝胆", "赤心", "报效"],
    }

    # 敏感话题（可能引发冲突）
    SENSITIVE_TOPICS = ["太子", "谋反", "篡位", "弑君", "通敌", "叛国"]

    def __init__(self):
        self.topic_history: List[Tuple[str, float]] = []  # (topic, confidence)
        self.current_topic: str = "开场"
        self.topic_shift_callbacks: List = []

    def analyze_message(
        self,
        content: str,
        speaker_id: str,
        speaker_name: str
    ) -> Dict[str, Any]:
        """
        分析单条消息的话题属性

        Returns:
            {
                "primary_topic": str,
                "topic_scores": Dict[str, float],
                "is_sensitive": bool,
                "sensitive_words": List[str],
                "mentioned_characters": List[str],
                "sentiment": str,
            }
        """
        # 话题分类
        topic_scores = self._classify_topic(content)
        primary_topic = max(topic_scores, key=topic_scores.get) if topic_scores else "一般"

        # 敏感词检测
        sensitive_words = self._detect_sensitive(content)
        is_sensitive = len(sensitive_words) > 0

        # 提及角色检测（简化：基于常见人名）
        mentioned = self._extract_mentions(content)

        # 情感分析（简化版）
        sentiment = self._analyze_sentiment(content)

        # 检测话题转换
        shift = self._detect_topic_shift(primary_topic, content)

        # 更新历史
        if shift:
            self.current_topic = shift.to_topic
            self.topic_history.append((shift.to_topic, shift.confidence))
        else:
            self.topic_history.append((primary_topic, topic_scores.get(primary_topic, 0.5)))

        # 限制历史长度
        if len(self.topic_history) > 50:
            self.topic_history = self.topic_history[-50:]

        return {
            "primary_topic": self.current_topic,
            "topic_scores": topic_scores,
            "is_sensitive": is_sensitive,
            "sensitive_words": sensitive_words,
            "mentioned_characters": mentioned,
            "sentiment": sentiment,
            "topic_shift": shift.__dict__ if shift else None,
        }

    def _classify_topic(self, content: str) -> Dict[str, float]:
        """对内容进行话题分类"""
        scores = {}

        for topic, keywords in self.TOPIC_KEYWORDS.items():
            score = sum(2 if kw in content else 0 for kw in keywords)
            # 归一化
            scores[topic] = min(1.0, score / 5.0)  # 最多5个匹配得满分

        return scores

    def _detect_sensitive(self, content: str) -> List[str]:
        """检测敏感词"""
        found = []
        for word in self.SENSITIVE_TOPICS:
            if word in content:
                found.append(word)
        return found

    def _extract_mentions(self, content: str) -> List[str]:
        """提取提及的角色/人名（简化版）"""
        # 常见历史人名模式
        common_names = ["陛下", "皇上", "太子", "秦王", "魏征", "房玄龄", "杜如晦",
                       "李靖", "程咬金", "秦琼", "尉迟恭", "长孙无忌"]
        found = []
        for name in common_names:
            if name in content:
                found.append(name)
        return found

    def _analyze_sentiment(self, content: str) -> str:
        """简化情感分析"""
        positive = ["善", "好", "佳", "妙", "喜", "乐", "赞", "赏", "欣", "悦"]
        negative = ["恶", "坏", "糟", "劣", "怒", "悲", "愤", "恨", "忧", "惧", "斥", "责"]

        pos_count = sum(1 for p in positive if p in content)
        neg_count = sum(1 for n in negative if n in content)

        if pos_count > neg_count:
            return "positive"
        elif neg_count > pos_count:
            return "negative"
        return "neutral"

    def _detect_topic_shift(
        self,
        new_topic: str,
        trigger_content: str
    ) -> Optional[TopicShift]:
        """检测话题是否转换"""
        if not self.topic_history:
            return None

        last_topic, last_confidence = self.topic_history[-1]

        # 如果话题变化且新话题置信度高
        if new_topic != last_topic and new_topic != "一般":
            # 计算转换置信度
            confidence = 0.7  # 基础置信度

            # 如果有明确的转折词，提高置信度
            shift_words = ["且说", "话说", "至于", "说到", "提及", "谈及", "转而"]
            if any(w in trigger_content for w in shift_words):
                confidence += 0.2

            return TopicShift(
                from_topic=last_topic,
                to_topic=new_topic,
                trigger_message=trigger_content[:50],
                confidence=min(1.0, confidence)
            )

        return None

    def get_topic_trend(self) -> Dict[str, Any]:
        """获取话题趋势"""
        if not self.topic_history:
            return {"current": "无", "trend": []}

        # 统计各话题出现频率
        topic_counts = {}
        for topic, _ in self.topic_history:
            topic_counts[topic] = topic_counts.get(topic, 0) + 1

        # 排序
        sorted_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)

        return {
            "current": self.current_topic,
            "most_discussed": sorted_topics[:3],
            "topic_changes": sum(
                1 for i in range(1, len(self.topic_history))
                if self.topic_history[i][0] != self.topic_history[i-1][0]
            ),
        }

    def route_to_characters(
        self,
        topic: str,
        character_agents: Dict[str, Any]
    ) -> List[Tuple[str, float]]:
        """
        根据话题路由到相关角色

        Returns:
            List[(character_id, relevance_score)]
        """
        routed = []

        topic_role_map = {
            "军事": ["勇猛", "善战", "武将", "果决", "刚毅"],
            "政治": ["谋略", "智谋", "谋士", "雄才大略", "深谋远虑"],
            "外交": ["圆滑", "善辩", "机智", "口才"],
            "内政": ["仁慈", "爱民", "勤俭", "务实"],
            "人事": ["慧眼", "知人", "善任", "公正"],
            "宫廷": ["谨慎", "圆滑", "机敏"],
            "谋略": ["智谋", "谋略", "深谋远虑", "机智"],
            "忠义": ["忠诚", "重情重义", "正直", "刚毅"],
        }

        relevant_traits = topic_role_map.get(topic, [])

        for char_id, agent in character_agents.items():
            char_data = agent.character_data
            personality = char_data.get("personalityKeywords", [])
            importance = char_data.get("importance", 3)

            # 计算相关性
            trait_match = sum(1 for t in relevant_traits if t in personality)
            relevance = trait_match / max(len(relevant_traits), 1) * 0.7
            relevance += (importance / 5.0) * 0.3  # 重要性权重

            routed.append((char_id, min(1.0, relevance)))

        # 按相关性排序
        routed.sort(key=lambda x: x[1], reverse=True)

        return routed

    def should_intervene(self, analysis: Dict[str, Any]) -> Optional[str]:
        """
        判断是否需要系统干预

        Returns:
            干预原因，None 表示不需要
        """
        if analysis["is_sensitive"]:
            sensitive = ", ".join(analysis["sensitive_words"])
            return f"检测到敏感话题: {sensitive}"

        if analysis["sentiment"] == "negative":
            # 检查负面情绪是否过于强烈
            return None  # 暂不干预

        return None
