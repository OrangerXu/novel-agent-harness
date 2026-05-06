"""
Stage 4: 质量控制器
整合一致性检查、对话评估、A/B 测试的中央质量管控
"""
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from src.core.llm.base import LLMClient
from src.core.stage4.consistency_checker import ConsistencyChecker, ConsistencyIssue
from src.core.stage4.dialogue_evaluator import DialogueEvaluator, DialogueEvaluation
from src.core.stage4.ab_test_framework import ABTestFramework


@dataclass
class QualityReport:
    """质量报告"""
    character_id: str
    character_name: str
    overall_quality_score: float  # 0-100
    consistency_score: float
    dialogue_score: float
    issues: List[ConsistencyIssue]
    evaluation: Optional[DialogueEvaluation]
    recommendations: List[str]
    passed: bool


class QualityController:
    """
    质量控制器 - Stage 4 核心

    职责：
    1. 对话前：检查输入合法性
    2. 对话中：实时监控质量（可选）
    3. 对话后：全面质量评估
    4. 持续优化：基于 A/B 测试改进
    """

    def __init__(self, neo4j_client, llm_client: LLMClient):
        self.neo4j = neo4j_client
        self.llm = llm_client
        self.consistency_checker = ConsistencyChecker(neo4j_client, llm_client)
        self.dialogue_evaluator = DialogueEvaluator(llm_client)
        self.ab_test = ABTestFramework(llm_client)

        # 质量阈值
        self.thresholds = {
            "overall": 70.0,
            "consistency": 80.0,
            "dialogue": 60.0,
        }

    async def evaluate_dialogue_turn(
        self,
        character_id: str,
        character_data: Dict[str, Any],
        dialogue_history: List[Dict[str, Any]],
        response: str,
        context: Dict[str, Any] = None
    ) -> QualityReport:
        """
        评估单轮对话质量

        流程：
        1. 一致性检查
        2. 对话质量评估
        3. 综合评分
        4. 生成改进建议
        """
        context = context or {}

        # 1. 一致性检查
        consistency_result = await self.consistency_checker.check_all(
            character_id, dialogue_history, context
        )

        # 2. 对话质量评估
        dialogue_eval = await self.dialogue_evaluator.evaluate(
            character_id,
            character_data,
            dialogue_history,
            response,
            context
        )

        # 3. 计算综合分数 (0-100)
        consistency_score = consistency_result["score"] * 100
        dialogue_score = dialogue_eval.overall_score * 10  # 0-10 -> 0-100

        # 加权综合
        overall_quality = (
            consistency_score * 0.4 +  # 一致性权重 40%
            dialogue_score * 0.6        # 对话质量权重 60%
        )

        # 4. 生成建议
        recommendations = self._generate_recommendations(
            consistency_result, dialogue_eval
        )

        # 5. 判断是否通过
        passed = (
            overall_quality >= self.thresholds["overall"] and
            consistency_score >= self.thresholds["consistency"] and
            dialogue_score >= self.thresholds["dialogue"]
        )

        return QualityReport(
            character_id=character_id,
            character_name=character_data.get("name", "未知"),
            overall_quality_score=round(overall_quality, 2),
            consistency_score=round(consistency_score, 2),
            dialogue_score=round(dialogue_score, 2),
            issues=consistency_result["issues"],
            evaluation=dialogue_eval,
            recommendations=recommendations,
            passed=passed
        )

    async def batch_evaluate(
        self,
        character_id: str,
        dialogue_sessions: List[List[Dict[str, Any]]]
    ) -> Dict[str, Any]:
        """
        批量评估多轮对话

        Args:
            character_sessions: 多个对话会话，每个会话是消息列表
        """
        character_data = await self.neo4j.get_character(character_id)
        if not character_data:
            return {"error": "角色不存在"}

        reports = []
        for session in dialogue_sessions:
            if len(session) < 2:
                continue

            # 取最后一条 assistant 回复进行评估
            for i in range(len(session) - 1, -1, -1):
                if session[i].get("role") == "assistant":
                    history = session[:i]
                    response = session[i].get("content", "")

                    report = await self.evaluate_dialogue_turn(
                        character_id, character_data, history, response
                    )
                    reports.append(report)
                    break

        # 汇总统计
        if not reports:
            return {"error": "没有可评估的对话"}

        avg_overall = sum(r.overall_quality_score for r in reports) / len(reports)
        avg_consistency = sum(r.consistency_score for r in reports) / len(reports)
        avg_dialogue = sum(r.dialogue_score for r in reports) / len(reports)
        pass_rate = sum(1 for r in reports if r.passed) / len(reports) * 100

        return {
            "character_id": character_id,
            "character_name": character_data.get("name", ""),
            "total_evaluated": len(reports),
            "average_scores": {
                "overall": round(avg_overall, 2),
                "consistency": round(avg_consistency, 2),
                "dialogue": round(avg_dialogue, 2),
            },
            "pass_rate": round(pass_rate, 2),
            "reports": [
                {
                    "overall_quality_score": r.overall_quality_score,
                    "consistency_score": r.consistency_score,
                    "dialogue_score": r.dialogue_score,
                    "passed": r.passed,
                    "recommendations": r.recommendations,
                }
                for r in reports
            ]
        }

    async def run_ab_test(
        self,
        name: str,
        character_id: str,
        variant_a: Dict[str, Any],
        variant_b: Dict[str, Any],
        scenarios: List[Dict[str, Any]],
        response_generator: Any
    ) -> Dict[str, Any]:
        """
        运行 A/B 测试优化角色表现
        """
        test_id = await self.ab_test.create_test(name, variant_a, variant_b, scenarios)

        character_data = await self.neo4j.get_character(character_id)
        if not character_data:
            return {"error": "角色不存在"}

        result = await self.ab_test.run_test(test_id, character_data, response_generator)

        return self.ab_test.get_test_report(test_id)

    def _generate_recommendations(
        self,
        consistency_result: Dict[str, Any],
        dialogue_eval: DialogueEvaluation
    ) -> List[str]:
        """生成改进建议"""
        recommendations = []

        # 基于一致性问题的建议
        for issue in consistency_result["issues"]:
            if issue.severity == "error":
                recommendations.append(f"[严重] {issue.suggestion}")
            elif issue.severity == "warning":
                recommendations.append(f"[建议] {issue.suggestion}")

        # 基于对话评估的建议
        recommendations.extend(dialogue_eval.suggestions)

        return recommendations or ["当前表现良好，无需特别改进"]

    def update_thresholds(self, thresholds: Dict[str, float]):
        """更新质量阈值"""
        self.thresholds.update(thresholds)

    def get_quality_trends(self, character_id: str) -> Dict[str, Any]:
        """获取质量趋势（简化版）"""
        # 实际应该查询历史评估数据
        return {
            "character_id": character_id,
            "message": "质量趋势功能需要接入持久化存储",
            "suggested_implementations": [
                "将评估结果存入数据库",
                "按时间序列查询",
                "计算趋势指标"
            ]
        }

    def report_to_dict(self, report: QualityReport) -> Dict[str, Any]:
        """将质量报告转为字典"""
        return {
            "character_id": report.character_id,
            "character_name": report.character_name,
            "overall_quality_score": report.overall_quality_score,
            "consistency_score": report.consistency_score,
            "dialogue_score": report.dialogue_score,
            "passed": report.passed,
            "issues": [
                {
                    "type": i.issue_type,
                    "severity": i.severity,
                    "description": i.description,
                    "suggestion": i.suggestion,
                }
                for i in report.issues
            ],
            "evaluation": self.dialogue_evaluator.to_dict(report.evaluation) if report.evaluation else None,
            "recommendations": report.recommendations,
        }
