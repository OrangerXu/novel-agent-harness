"""
Stage 4: A/B 测试框架
对比不同 Prompt 或参数配置的角色扮演效果
"""
import uuid
import time
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime

from src.core.llm.base import LLMClient
from src.core.stage4.dialogue_evaluator import DialogueEvaluator, DialogueEvaluation


@dataclass
class ABTestVariant:
    """A/B 测试变体"""
    id: str
    name: str
    config: Dict[str, Any]  # Prompt 模板、参数等
    responses: List[Dict[str, Any]] = field(default_factory=list)
    evaluations: List[DialogueEvaluation] = field(default_factory=list)


@dataclass
class ABTestResult:
    """A/B 测试结果"""
    test_id: str
    variant_a: ABTestVariant
    variant_b: ABTestVariant
    winner: Optional[str]
    improvement: float  # 提升百分比
    statistical_significance: bool
    sample_size: int
    duration_seconds: float


class ABTestFramework:
    """
    A/B 测试框架

    支持对比：
    1. 不同 Role Prompt 模板
    2. 不同温度参数 (temperature)
    3. 不同行为树策略
    4. 有无护栏层
    5. 不同记忆检索策略
    """

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client
        self.evaluator = DialogueEvaluator(llm_client)
        self.active_tests: Dict[str, Dict[str, Any]] = {}
        self.test_history: List[ABTestResult] = []

    async def create_test(
        self,
        name: str,
        variant_a_config: Dict[str, Any],
        variant_b_config: Dict[str, Any],
        test_scenarios: List[Dict[str, Any]]
    ) -> str:
        """
        创建 A/B 测试

        Args:
            name: 测试名称
            variant_a_config: A 变体配置
            variant_b_config: B 变体配置
            test_scenarios: 测试场景列表

        Returns:
            test_id: 测试ID
        """
        test_id = f"abtest_{uuid.uuid4().hex[:8]}"

        self.active_tests[test_id] = {
            "name": name,
            "variant_a": ABTestVariant(
                id=f"{test_id}_a",
                name="Variant A",
                config=variant_a_config
            ),
            "variant_b": ABTestVariant(
                id=f"{test_id}_b",
                name="Variant B",
                config=variant_b_config
            ),
            "scenarios": test_scenarios,
            "status": "created",
            "created_at": datetime.now().isoformat(),
        }

        return test_id

    async def run_test(
        self,
        test_id: str,
        character_data: Dict[str, Any],
        response_generator: Callable[[Dict[str, Any], str, Dict[str, Any]], Any]
    ) -> ABTestResult:
        """
        执行 A/B 测试

        Args:
            test_id: 测试ID
            character_data: 角色数据
            response_generator: 回复生成函数 (config, message, context) -> response

        Returns:
            ABTestResult: 测试结果
        """
        test = self.active_tests.get(test_id)
        if not test:
            raise ValueError(f"测试不存在: {test_id}")

        test["status"] = "running"
        start_time = time.time()

        variant_a = test["variant_a"]
        variant_b = test["variant_b"]
        scenarios = test["scenarios"]

        # 对每个场景，两个变体都生成回复并评估
        for scenario in scenarios:
            message = scenario.get("message", "")
            context = scenario.get("context", {})

            # 生成 A 变体回复
            response_a = await response_generator(
                variant_a.config, message, context
            )
            variant_a.responses.append({
                "scenario": scenario,
                "response": response_a,
            })

            # 评估 A
            eval_a = await self.evaluator.evaluate(
                character_data.get("id", ""),
                character_data,
                scenario.get("dialogue_history", []),
                response_a,
                context
            )
            variant_a.evaluations.append(eval_a)

            # 生成 B 变体回复
            response_b = await response_generator(
                variant_b.config, message, context
            )
            variant_b.responses.append({
                "scenario": scenario,
                "response": response_b,
            })

            # 评估 B
            eval_b = await self.evaluator.evaluate(
                character_data.get("id", ""),
                character_data,
                scenario.get("dialogue_history", []),
                response_b,
                context
            )
            variant_b.evaluations.append(eval_b)

        # 计算结果
        result = self._calculate_result(test_id, variant_a, variant_b, start_time)

        test["status"] = "completed"
        test["result"] = result
        self.test_history.append(result)

        return result

    def _calculate_result(
        self,
        test_id: str,
        variant_a: ABTestVariant,
        variant_b: ABTestVariant,
        start_time: float
    ) -> ABTestResult:
        """计算测试结果"""
        # 计算平均分
        avg_a = sum(e.overall_score for e in variant_a.evaluations) / len(variant_a.evaluations) if variant_a.evaluations else 0
        avg_b = sum(e.overall_score for e in variant_b.evaluations) / len(variant_b.evaluations) if variant_b.evaluations else 0

        # 判断胜者
        if avg_a > avg_b:
            winner = "A"
            improvement = ((avg_a - avg_b) / avg_b * 100) if avg_b > 0 else 0
        elif avg_b > avg_a:
            winner = "B"
            improvement = ((avg_b - avg_a) / avg_a * 100) if avg_a > 0 else 0
        else:
            winner = None
            improvement = 0

        # 简化：假设样本量大于10即有统计显著性
        statistical_significance = len(variant_a.evaluations) >= 10

        return ABTestResult(
            test_id=test_id,
            variant_a=variant_a,
            variant_b=variant_b,
            winner=winner,
            improvement=round(improvement, 2),
            statistical_significance=statistical_significance,
            sample_size=len(variant_a.evaluations),
            duration_seconds=round(time.time() - start_time, 2)
        )

    def get_test_report(self, test_id: str) -> Dict[str, Any]:
        """获取测试报告"""
        test = self.active_tests.get(test_id)
        if not test:
            return {"error": "测试不存在"}

        result = test.get("result")
        if not result:
            return {
                "test_id": test_id,
                "status": test["status"],
                "message": "测试尚未完成"
            }

        return {
            "test_id": test_id,
            "name": test["name"],
            "status": test["status"],
            "winner": result.winner,
            "improvement_percent": result.improvement,
            "statistical_significance": result.statistical_significance,
            "sample_size": result.sample_size,
            "duration_seconds": result.duration_seconds,
            "variant_a": {
                "name": result.variant_a.name,
                "avg_score": round(
                    sum(e.overall_score for e in result.variant_a.evaluations) / len(result.variant_a.evaluations), 2
                ) if result.variant_a.evaluations else 0,
                "config_summary": self._summarize_config(result.variant_a.config),
            },
            "variant_b": {
                "name": result.variant_b.name,
                "avg_score": round(
                    sum(e.overall_score for e in result.variant_b.evaluations) / len(result.variant_b.evaluations), 2
                ) if result.variant_b.evaluations else 0,
                "config_summary": self._summarize_config(result.variant_b.config),
            },
            "dimension_comparison": self._compare_dimensions(result),
        }

    def _summarize_config(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """摘要配置信息"""
        summary = {}
        if "temperature" in config:
            summary["temperature"] = config["temperature"]
        if "prompt_template" in config:
            summary["prompt_type"] = config["prompt_template"][:50] + "..."
        if "has_guardrail" in config:
            summary["has_guardrail"] = config["has_guardrail"]
        if "behavior_tree" in config:
            summary["behavior_tree"] = config["behavior_tree"]
        return summary

    def _compare_dimensions(self, result: ABTestResult) -> Dict[str, Any]:
        """对比各维度得分"""
        comparison = {}

        if not result.variant_a.evaluations or not result.variant_b.evaluations:
            return comparison

        # 取第一个评估的维度进行对比（简化）
        eval_a = result.variant_a.evaluations[0]
        eval_b = result.variant_b.evaluations[0]

        for dim_a, dim_b in zip(eval_a.dimension_scores, eval_b.dimension_scores):
            dim_name = dim_a.dimension.value
            comparison[dim_name] = {
                "variant_a": dim_a.score,
                "variant_b": dim_b.score,
                "difference": round(dim_a.score - dim_b.score, 2),
            }

        return comparison

    def list_tests(self) -> List[Dict[str, Any]]:
        """列出所有测试"""
        return [
            {
                "test_id": tid,
                "name": t["name"],
                "status": t["status"],
                "created_at": t["created_at"],
            }
            for tid, t in self.active_tests.items()
        ]
