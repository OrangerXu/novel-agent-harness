"""
Stage 4: 一致性检查器
检查跨角色一致性、历史一致性、世界观一致性
"""
import json
import re
from typing import Dict, Any, List, Optional, Set
from dataclasses import dataclass

from src.core.llm.base import LLMClient


@dataclass
class ConsistencyIssue:
    """一致性问题"""
    issue_type: str  # "character", "historical", "worldview", "relationship"
    severity: str    # "error", "warning", "info"
    description: str
    involved_characters: List[str]
    suggestion: str


class ConsistencyChecker:
    """
    一致性检查器

    检查维度：
    1. 角色间一致性：同一事件不同角色的描述是否矛盾
    2. 历史一致性：对话内容是否与已知历史事件冲突
    3. 世界观一致性：是否符合设定的世界规则
    4. 关系一致性：角色间关系是否随时间正确演变
    """

    def __init__(self, neo4j_client, llm_client: LLMClient):
        self.neo4j = neo4j_client
        self.llm = llm_client
        self.issue_history: List[ConsistencyIssue] = []

    async def check_all(
        self,
        character_id: str,
        dialogue_history: List[Dict[str, Any]],
        context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        执行全部一致性检查

        Returns:
            {
                "passed": bool,
                "issues": List[ConsistencyIssue],
                "score": float,  # 0-1
                "details": Dict[str, Any]
            }
        """
        context = context or {}
        all_issues: List[ConsistencyIssue] = []

        # 1. 角色间一致性
        char_issues = await self._check_cross_character_consistency(
            character_id, dialogue_history
        )
        all_issues.extend(char_issues)

        # 2. 历史一致性
        hist_issues = await self._check_historical_consistency(
            character_id, dialogue_history
        )
        all_issues.extend(hist_issues)

        # 3. 世界观一致性
        world_issues = await self._check_worldview_consistency(
            character_id, dialogue_history, context.get("world_rules", [])
        )
        all_issues.extend(world_issues)

        # 4. 关系一致性
        rel_issues = await self._check_relationship_consistency(
            character_id, dialogue_history
        )
        all_issues.extend(rel_issues)

        # 计算分数
        score = self._calculate_score(all_issues)
        passed = score >= 0.8 and not any(i.severity == "error" for i in all_issues)

        result = {
            "passed": passed,
            "issues": all_issues,
            "score": score,
            "details": {
                "character_issues": len(char_issues),
                "historical_issues": len(hist_issues),
                "worldview_issues": len(world_issues),
                "relationship_issues": len(rel_issues),
            }
        }

        # 记录到历史
        self.issue_history.extend(all_issues)

        return result

    async def _check_cross_character_consistency(
        self,
        character_id: str,
        dialogue_history: List[Dict[str, Any]]
    ) -> List[ConsistencyIssue]:
        """
        检查同一事件不同角色的描述是否矛盾
        """
        issues = []

        # 获取角色数据
        char_data = await self.neo4j.get_character(character_id)
        if not char_data:
            return issues

        # 提取对话中提及的事件
        mentioned_events = self._extract_events_from_dialogue(dialogue_history)

        for event_desc in mentioned_events:
            # 查询知识图谱中该事件的参与者和描述
            event_participants = await self._get_event_participants(event_desc)

            if len(event_participants) > 1:
                # 有多人参与，检查描述一致性
                descriptions = []
                for participant_id in event_participants:
                    if participant_id != character_id:
                        # 获取该角色对此事件的已知描述
                        desc = await self._get_character_event_view(
                            participant_id, event_desc
                        )
                        if desc:
                            descriptions.append((participant_id, desc))

                if descriptions:
                    # 使用 LLM 判断是否存在矛盾
                    is_contradictory = await self._llm_check_contradiction(
                        char_data.get("name", ""),
                        event_desc,
                        descriptions
                    )

                    if is_contradictory:
                        issues.append(ConsistencyIssue(
                            issue_type="character",
                            severity="warning",
                            description=f"对事件'{event_desc}'的描述可能与其他角色存在矛盾",
                            involved_characters=[character_id] + [d[0] for d in descriptions],
                            suggestion="建议核实事件细节，确保各角色视角合理差异"
                        ))

        return issues

    async def _check_historical_consistency(
        self,
        character_id: str,
        dialogue_history: List[Dict[str, Any]]
    ) -> List[ConsistencyIssue]:
        """
        检查对话内容是否与已知历史事件冲突
        """
        issues = []
        char_data = await self.neo4j.get_character(character_id)
        if not char_data:
            return issues

        # 获取角色已知的事件参与记录
        known_events = char_data.get("events", [])
        event_names = [e.get("event", "") for e in known_events]

        for turn in dialogue_history:
            content = turn.get("content", "")

            # 检查是否声称参与了未记录的事件
            for event_name in event_names:
                if event_name in content:
                    # 检查描述是否与已知记录冲突
                    event_record = next(
                        (e for e in known_events if e.get("event") == event_name),
                        None
                    )
                    if event_record:
                        role = event_record.get("role", "")
                        # 简化检查：如果角色说自己在某事件中扮演了不同角色
                        if role and f"我是{role}" in content and role not in content:
                            issues.append(ConsistencyIssue(
                                issue_type="historical",
                                severity="error",
                                description=f"在事件'{event_name}'中的角色描述与记录不符",
                                involved_characters=[character_id],
                                suggestion=f"根据记录，该角色在此事件中的角色是：{role}"
                            ))

        return issues

    async def _check_worldview_consistency(
        self,
        character_id: str,
        dialogue_history: List[Dict[str, Any]],
        world_rules: List[Dict[str, Any]]
    ) -> List[ConsistencyIssue]:
        """
        检查是否符合世界观规则
        """
        issues = []

        if not world_rules:
            # 默认规则
            world_rules = [
                {"type": "taboo", "content": "不得使用现代科技术语", "severity": "error"},
                {"type": "social_norm", "content": "君臣之礼不可废", "severity": "warning"},
                {"type": "magic_rule", "content": "无魔法设定", "severity": "error"},
            ]

        for turn in dialogue_history:
            content = turn.get("content", "")

            for rule in world_rules:
                rule_content = rule.get("content", "")
                rule_type = rule.get("type", "")
                severity = rule.get("severity", "warning")

                # 简化检查：关键词匹配
                if self._violates_rule(content, rule_content):
                    issues.append(ConsistencyIssue(
                        issue_type="worldview",
                        severity=severity,
                        description=f"违反世界观规则：{rule_content}",
                        involved_characters=[character_id],
                        suggestion=f"请确保遵守{rule_type}规则"
                    ))

        return issues

    async def _check_relationship_consistency(
        self,
        character_id: str,
        dialogue_history: List[Dict[str, Any]]
    ) -> List[ConsistencyIssue]:
        """
        检查角色间关系是否随时间正确演变
        """
        issues = []
        char_data = await self.neo4j.get_character(character_id)
        if not char_data:
            return issues

        # 获取当前已知关系
        known_relations = char_data.get("relations", [])
        relation_map = {r["target"]: r for r in known_relations}

        for turn in dialogue_history:
            content = turn.get("content", "")

            # 检查是否提及了不存在的关系
            for target_name, rel_info in relation_map.items():
                expected_type = rel_info.get("type", "")

                # 如果角色声称与某人有某种关系，检查是否一致
                if target_name in content:
                    # 简化：检查是否使用了错误的关系称谓
                    wrong_relations = self._detect_wrong_relation(
                        content, target_name, expected_type
                    )
                    for wrong in wrong_relations:
                        issues.append(ConsistencyIssue(
                            issue_type="relationship",
                            severity="warning",
                            description=f"与{target_name}的关系描述可能不正确",
                            involved_characters=[character_id, target_name],
                            suggestion=f"根据记录，关系应为：{expected_type}"
                        ))

        return issues

    def _extract_events_from_dialogue(
        self,
        dialogue_history: List[Dict[str, Any]]
    ) -> List[str]:
        """从对话中提取可能的事件描述"""
        events = []
        event_patterns = [
            r"(?:当年|那时|此前|后来|之后)([^。，；]+)",
            r"(?:在|于)([^。，；]+)(?:之时|之际|之后)",
        ]

        for turn in dialogue_history:
            content = turn.get("content", "")
            for pattern in event_patterns:
                matches = re.findall(pattern, content)
                events.extend(matches)

        return list(set(events))[:10]  # 去重，限制数量

    async def _get_event_participants(self, event_desc: str) -> List[str]:
        """获取事件的参与者"""
        # 简化实现：从知识图谱查询
        # 实际应该通过事件描述匹配事件节点
        return []

    async def _get_character_event_view(
        self,
        character_id: str,
        event_desc: str
    ) -> Optional[str]:
        """获取角色对事件的视角描述"""
        # 简化实现
        return None

    async def _llm_check_contradiction(
        self,
        char_name: str,
        event_desc: str,
        other_descriptions: List[tuple]
    ) -> bool:
        """使用 LLM 判断是否存在矛盾"""
        prompt = f"""
        请判断以下对同一事件的描述是否存在矛盾：

        事件：{event_desc}

        角色A（{char_name}）的描述：见上文

        其他角色的描述：
        """
        for participant_id, desc in other_descriptions:
            prompt += f"\n- {participant_id}: {desc}"

        prompt += """

        请判断：这些描述是否存在事实性矛盾（不是视角差异）？
        只回答"是"或"否"。
        """

        try:
            response = await self.llm.generate(prompt, max_tokens=10, temperature=0.1)
            return "是" in response or "存在矛盾" in response
        except Exception:
            return False

    def _violates_rule(self, content: str, rule: str) -> bool:
        """检查内容是否违反规则（简化版）"""
        # 根据规则类型进行不同检查
        if "现代科技术语" in rule:
            modern_terms = ["手机", "电脑", "互联网", "汽车", "飞机"]
            return any(term in content for term in modern_terms)
        elif "魔法" in rule:
            magic_terms = ["魔法", "法术", "咒语", "魔力", "灵力"]
            return any(term in content for term in magic_terms)
        return False

    def _detect_wrong_relation(
        self,
        content: str,
        target_name: str,
        expected_type: str
    ) -> List[str]:
        """检测错误的关系描述"""
        wrong = []

        # 定义关系冲突映射
        relation_conflicts = {
            "父子": ["兄弟", "君臣", "敌对"],
            "君臣": ["父子", "敌对"],
            "敌对": ["父子", "君臣", "挚友"],
            "挚友": ["敌对"],
        }

        conflicting = relation_conflicts.get(expected_type, [])
        for conflict_type in conflicting:
            if conflict_type in content and target_name in content:
                wrong.append(conflict_type)

        return wrong

    def _calculate_score(self, issues: List[ConsistencyIssue]) -> float:
        """计算一致性分数"""
        if not issues:
            return 1.0

        # 根据严重程度和数量计算分数
        weights = {"error": 0.3, "warning": 0.1, "info": 0.05}
        penalty = sum(weights.get(i.severity, 0.05) for i in issues)

        return max(0.0, 1.0 - penalty)

    def get_issue_summary(self) -> Dict[str, Any]:
        """获取问题汇总"""
        if not self.issue_history:
            return {"total": 0, "by_type": {}, "by_severity": {}}

        by_type = {}
        by_severity = {}

        for issue in self.issue_history:
            by_type[issue.issue_type] = by_type.get(issue.issue_type, 0) + 1
            by_severity[issue.severity] = by_severity.get(issue.severity, 0) + 1

        return {
            "total": len(self.issue_history),
            "by_type": by_type,
            "by_severity": by_severity,
        }
