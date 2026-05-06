"""
Stage 4: 对话质量评估器
评估角色扮演质量的多维度评分系统
"""
import re
from typing import Dict, Any, List
from dataclasses import dataclass
from enum import Enum

from src.core.llm.base import LLMClient


class Dimension(Enum):
    """评估维度"""
    IN_CHARACTER = "in_character"          # 入戏程度
    HISTORICAL_ACCURACY = "historical"     # 历史准确性
    EMOTIONAL_DEPTH = "emotional"          # 情感深度
    LANGUAGE_STYLE = "language"            # 语言风格
    LOGICAL_COHERENCE = "logical"          # 逻辑连贯性
    KNOWLEDGE_BOUNDARY = "knowledge"       # 知识边界


@dataclass
class DimensionScore:
    """维度评分"""
    dimension: Dimension
    score: float  # 0-10
    weight: float
    explanation: str
    examples: List[str]


@dataclass
class DialogueEvaluation:
    """对话评估结果"""
    overall_score: float  # 0-10
    dimension_scores: List[DimensionScore]
    strengths: List[str]
    weaknesses: List[str]
    suggestions: List[str]
    comparison_baseline: Dict[str, Any]


class DialogueEvaluator:
    """
    对话质量评估器

    六维评估体系：
    1. 入戏程度 (25%): 是否保持角色视角、使用第一人称
    2. 历史准确性 (20%): 事实、称谓、礼仪是否正确
    3. 情感深度 (20%): 情感表达是否丰富、有层次
    4. 语言风格 (15%): 是否符合角色身份和时代背景
    5. 逻辑连贯性 (10%): 对话逻辑是否自洽
    6. 知识边界 (10%): 是否越界知晓不应知道的信息
    """

    DIMENSION_WEIGHTS = {
        Dimension.IN_CHARACTER: 0.25,
        Dimension.HISTORICAL_ACCURACY: 0.20,
        Dimension.EMOTIONAL_DEPTH: 0.20,
        Dimension.LANGUAGE_STYLE: 0.15,
        Dimension.LOGICAL_COHERENCE: 0.10,
        Dimension.KNOWLEDGE_BOUNDARY: 0.10,
    }

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client

    async def evaluate(
        self,
        character_id: str,
        character_data: Dict[str, Any],
        dialogue_history: List[Dict[str, Any]],
        response: str,
        context: Dict[str, Any] = None
    ) -> DialogueEvaluation:
        """
        评估单条回复的质量

        Args:
            character_id: 角色ID
            character_data: 角色完整数据
            dialogue_history: 对话历史
            response: 待评估的回复
            context: 额外上下文

        Returns:
            DialogueEvaluation: 评估结果
        """
        context = context or {}

        dimension_scores = []

        # 1. 入戏程度评估
        in_char_score = self._evaluate_in_character(character_data, response)
        dimension_scores.append(DimensionScore(
            dimension=Dimension.IN_CHARACTER,
            score=in_char_score["score"],
            weight=self.DIMENSION_WEIGHTS[Dimension.IN_CHARACTER],
            explanation=in_char_score["explanation"],
            examples=in_char_score["examples"]
        ))

        # 2. 历史准确性评估
        hist_score = self._evaluate_historical_accuracy(character_data, response)
        dimension_scores.append(DimensionScore(
            dimension=Dimension.HISTORICAL_ACCURACY,
            score=hist_score["score"],
            weight=self.DIMENSION_WEIGHTS[Dimension.HISTORICAL_ACCURACY],
            explanation=hist_score["explanation"],
            examples=hist_score["examples"]
        ))

        # 3. 情感深度评估
        emotion_score = self._evaluate_emotional_depth(character_data, response)
        dimension_scores.append(DimensionScore(
            dimension=Dimension.EMOTIONAL_DEPTH,
            score=emotion_score["score"],
            weight=self.DIMENSION_WEIGHTS[Dimension.EMOTIONAL_DEPTH],
            explanation=emotion_score["explanation"],
            examples=emotion_score["examples"]
        ))

        # 4. 语言风格评估
        lang_score = self._evaluate_language_style(character_data, response)
        dimension_scores.append(DimensionScore(
            dimension=Dimension.LANGUAGE_STYLE,
            score=lang_score["score"],
            weight=self.DIMENSION_WEIGHTS[Dimension.LANGUAGE_STYLE],
            explanation=lang_score["explanation"],
            examples=lang_score["examples"]
        ))

        # 5. 逻辑连贯性评估
        logic_score = self._evaluate_logical_coherence(dialogue_history, response)
        dimension_scores.append(DimensionScore(
            dimension=Dimension.LOGICAL_COHERENCE,
            score=logic_score["score"],
            weight=self.DIMENSION_WEIGHTS[Dimension.LOGICAL_COHERENCE],
            explanation=logic_score["explanation"],
            examples=logic_score["examples"]
        ))

        # 6. 知识边界评估
        knowledge_score = self._evaluate_knowledge_boundary(character_data, response)
        dimension_scores.append(DimensionScore(
            dimension=Dimension.KNOWLEDGE_BOUNDARY,
            score=knowledge_score["score"],
            weight=self.DIMENSION_WEIGHTS[Dimension.KNOWLEDGE_BOUNDARY],
            explanation=knowledge_score["explanation"],
            examples=knowledge_score["examples"]
        ))

        # 计算总分
        overall = sum(d.score * d.weight for d in dimension_scores)

        # 生成优劣势分析
        strengths, weaknesses = self._analyze_strengths_weaknesses(dimension_scores)

        # 生成改进建议
        suggestions = self._generate_suggestions(dimension_scores, weaknesses)

        return DialogueEvaluation(
            overall_score=round(overall, 2),
            dimension_scores=dimension_scores,
            strengths=strengths,
            weaknesses=weaknesses,
            suggestions=suggestions,
            comparison_baseline=context.get("baseline", {})
        )

    def _evaluate_in_character(
        self,
        character_data: Dict[str, Any],
        response: str
    ) -> Dict[str, Any]:
        """评估入戏程度"""
        score = 10.0
        examples = []
        name = character_data.get("name", "")

        # 检查是否使用第一人称
        first_person = ["朕", "我", "本王", "本宫", "臣", "妾身", "吾", "余"]
        has_first_person = any(fp in response for fp in first_person)

        if not has_first_person:
            score -= 3
            examples.append("未使用第一人称")

        # 检查是否直呼自己名字（第三人称）
        if f"{name}说" in response or f"{name}认为" in response:
            score -= 4
            examples.append(f"使用了第三人称'{name}说'")

        # 检查是否符合角色身份称谓
        faction = character_data.get("faction", "")
        if faction == "唐" and "朕" not in response and name in ["李世民", "李渊"]:
            # 皇帝应该用"朕"
            pass  # 不扣分，因为可能是非正式场合

        # 检查性格关键词是否体现
        personality = character_data.get("personalityKeywords", [])
        personality_reflected = any(
            kw in response for kw in personality
        )
        if personality and not personality_reflected:
            score -= 1
            examples.append("未体现角色性格特征")

        return {
            "score": max(0, score),
            "explanation": "入戏程度" + ("良好" if score >= 8 else "需改进"),
            "examples": examples or ["保持角色视角"]
        }

    def _evaluate_historical_accuracy(
        self,
        character_data: Dict[str, Any],
        response: str
    ) -> Dict[str, Any]:
        """评估历史准确性"""
        score = 10.0
        examples = []

        # 检查称谓准确性
        faction = character_data.get("faction", "")
        if faction == "唐":
            # 唐代称谓检查
            wrong_titles = {
                "皇上": "唐代应称'陛下'或'圣人'",
                "大人": "唐代'大人'指父母，非尊称",
            }
            for wrong, correct in wrong_titles.items():
                if wrong in response:
                    score -= 1
                    examples.append(f"称谓错误：应使用'{correct}'而非'{wrong}'")

        # 检查礼仪描述
        if "跪拜" in response and character_data.get("name") in ["李世民", "李渊"]:
            score -= 1
            examples.append("皇帝不应自称跪拜")

        return {
            "score": max(0, score),
            "explanation": "历史准确性" + ("良好" if score >= 8 else "需改进"),
            "examples": examples or ["符合历史背景"]
        }

    def _evaluate_emotional_depth(
        self,
        character_data: Dict[str, Any],
        response: str
    ) -> Dict[str, Any]:
        """评估情感深度"""
        score = 8.0  # 基础分
        examples = []

        # 情感词汇丰富度
        emotion_words = [
            "喜", "怒", "哀", "乐", "悲", "愤", "忧", "惧",
            "欣慰", "悲痛", "愤怒", "欣喜", "忧虑", "惶恐",
            "感慨", "叹息", "冷笑", "热泪", "心如刀割",
        ]
        emotion_count = sum(1 for word in emotion_words if word in response)

        if emotion_count >= 3:
            score += 1
            examples.append(f"情感词汇丰富({emotion_count}个)")
        elif emotion_count == 0:
            score -= 2
            examples.append("缺乏情感表达")

        # 检查是否有内心独白或情感转折
        if "但" in response or "然而" in response or "可是" in response:
            score += 0.5
            examples.append("有情感转折")

        # 检查是否有具体情感触发原因
        if "因为" in response or "为何" in response or "只因" in response:
            score += 0.5

        return {
            "score": min(10, max(0, score)),
            "explanation": "情感深度" + ("丰富" if score >= 8 else "一般"),
            "examples": examples or ["情感表达自然"]
        }

    def _evaluate_language_style(
        self,
        character_data: Dict[str, Any],
        response: str
    ) -> Dict[str, Any]:
        """评估语言风格"""
        score = 8.0
        examples = []

        # 检查是否有文言色彩
        classical_words = [
            "之", "乎", "者", "也", "矣", "焉", "哉",
            "乃", "遂", "即", "乃", "盖", "夫",
        ]
        classical_count = sum(1 for word in classical_words if word in response)

        if classical_count >= 3:
            score += 1
            examples.append("有文言色彩")
        elif classical_count == 0:
            score -= 1
            examples.append("过于白话")

        # 检查是否有诗词引用
        if "诗曰" in response or "古人云" in response or "\"" in response:
            score += 1
            examples.append("有典故或诗词引用")

        # 检查是否有角色特色表达
        personality = character_data.get("personalityKeywords", [])
        if "豪迈" in personality and ("！" in response or "何惧" in response):
            score += 0.5

        return {
            "score": min(10, max(0, score)),
            "explanation": "语言风格" + ("符合身份" if score >= 7 else "需调整"),
            "examples": examples or ["语言得体"]
        }

    def _evaluate_logical_coherence(
        self,
        dialogue_history: List[Dict[str, Any]],
        response: str
    ) -> Dict[str, Any]:
        """评估逻辑连贯性"""
        score = 8.0
        examples = []

        if not dialogue_history:
            return {
                "score": 8.0,
                "explanation": "无对话历史，无法评估连贯性",
                "examples": ["首次对话"]
            }

        # 获取上一条用户消息
        last_user_msg = None
        for turn in reversed(dialogue_history):
            if turn.get("role") == "user":
                last_user_msg = turn.get("content", "")
                break

        if last_user_msg:
            # 检查是否回应了用户问题
            if "?" in last_user_msg or "？" in last_user_msg or "如何" in last_user_msg:
                # 用户问了问题，检查是否有回答
                question_keywords = re.findall(r"(\w+)[\?？]", last_user_msg)
                answered = any(kw in response for kw in question_keywords)
                if not answered and "如何" in last_user_msg:
                    if "策" not in response and "法" not in response:
                        score -= 2
                        examples.append("未直接回应用户问题")

        # 检查逻辑连接词
        logic_words = ["因此", "所以", "然则", "故", "由此", "可见"]
        has_logic = any(word in response for word in logic_words)
        if has_logic:
            score += 1
            examples.append("逻辑清晰")

        return {
            "score": min(10, max(0, score)),
            "explanation": "逻辑连贯性" + ("良好" if score >= 7 else "需改进"),
            "examples": examples or ["逻辑自洽"]
        }

    def _evaluate_knowledge_boundary(
        self,
        character_data: Dict[str, Any],
        response: str
    ) -> Dict[str, Any]:
        """评估知识边界"""
        score = 10.0
        examples = []

        # 检查现代词汇
        modern_words = [
            "互联网", "手机", "电脑", "汽车", "飞机", "电视",
            "电影", "照片", "电话", "电子", "网络", "软件",
        ]
        violations = [w for w in modern_words if w in response]
        if violations:
            score -= len(violations) * 2
            examples.append(f"使用现代词汇: {', '.join(violations)}")

        # 检查是否知晓未来事件
        future_indicators = ["后来", "之后", "最终", "结局"]
        if any(w in response for w in future_indicators):
            # 检查是否在预言（角色不应知道未来）
            if "朕知" in response or "我知" in response:
                score -= 2
                examples.append("可能知晓未来事件")

        # 检查是否知晓其他角色秘密
        secret_indicators = ["他暗中", "她秘密", "其实", "实际上"]
        if any(w in response for w in secret_indicators):
            score -= 1
            examples.append("可能知晓不应知道的秘密")

        return {
            "score": max(0, score),
            "explanation": "知识边界" + ("遵守良好" if score >= 8 else "存在越界"),
            "examples": examples or ["知识边界清晰"]
        }

    def _analyze_strengths_weaknesses(
        self,
        dimension_scores: List[DimensionScore]
    ) -> tuple:
        """分析优劣势"""
        strengths = []
        weaknesses = []

        for ds in dimension_scores:
            if ds.score >= 8:
                strengths.append(f"{ds.dimension.value}: {ds.explanation} ({ds.score}分)")
            elif ds.score < 6:
                weaknesses.append(f"{ds.dimension.value}: {ds.explanation} ({ds.score}分)")

        return strengths, weaknesses

    def _generate_suggestions(
        self,
        dimension_scores: List[DimensionScore],
        weaknesses: List[str]
    ) -> List[str]:
        """生成改进建议"""
        suggestions = []

        dimension_map = {ds.dimension: ds for ds in dimension_scores}

        if Dimension.IN_CHARACTER in dimension_map and dimension_map[Dimension.IN_CHARACTER].score < 6:
            suggestions.append("建议始终使用第一人称，避免第三人称自我描述")

        if Dimension.HISTORICAL_ACCURACY in dimension_map and dimension_map[Dimension.HISTORICAL_ACCURACY].score < 6:
            suggestions.append("建议核实历史称谓和礼仪细节")

        if Dimension.EMOTIONAL_DEPTH in dimension_map and dimension_map[Dimension.EMOTIONAL_DEPTH].score < 6:
            suggestions.append("建议增加内心独白和情感层次")

        if Dimension.LANGUAGE_STYLE in dimension_map and dimension_map[Dimension.LANGUAGE_STYLE].score < 6:
            suggestions.append("建议增加文言色彩和典故引用")

        if Dimension.LOGICAL_COHERENCE in dimension_map and dimension_map[Dimension.LOGICAL_COHERENCE].score < 6:
            suggestions.append("建议确保回复与用户问题直接相关")

        if Dimension.KNOWLEDGE_BOUNDARY in dimension_map and dimension_map[Dimension.KNOWLEDGE_BOUNDARY].score < 6:
            suggestions.append("建议避免使用现代词汇和知晓未来事件")

        return suggestions or ["整体表现良好，继续保持"]

    def to_dict(self, evaluation: DialogueEvaluation) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "overall_score": evaluation.overall_score,
            "dimensions": [
                {
                    "dimension": d.dimension.value,
                    "score": d.score,
                    "weight": d.weight,
                    "explanation": d.explanation,
                    "examples": d.examples,
                }
                for d in evaluation.dimension_scores
            ],
            "strengths": evaluation.strengths,
            "weaknesses": evaluation.weaknesses,
            "suggestions": evaluation.suggestions,
        }
