"""
Stage 3: 行为树 DSL 定义
支持四种节点：Selector / Sequence / Condition / Action
"""
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from enum import Enum


class NodeType(Enum):
    SELECTOR = "selector"    # 选择节点：从左到右执行，第一个成功即返回
    SEQUENCE = "sequence"    # 序列节点：从左到右执行，全部成功才返回
    CONDITION = "condition"  # 条件节点：判断条件是否满足
    ACTION = "action"        # 动作节点：执行具体行为


@dataclass
class BTNode:
    """行为树节点"""
    node_type: NodeType
    name: str
    condition: Optional[str] = None      # 条件表达式
    action: Optional[str] = None         # 动作描述
    children: List['BTNode'] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_composite(self) -> bool:
        """是否为组合节点"""
        return self.node_type in (NodeType.SELECTOR, NodeType.SEQUENCE)

    def is_leaf(self) -> bool:
        """是否为叶子节点"""
        return not self.is_composite()


# 预定义的行为树模板
DEFAULT_CHARACTER_BT = BTNode(
    node_type=NodeType.SELECTOR,
    name="角色决策",
    children=[
        BTNode(
            node_type=NodeType.SEQUENCE,
            name="紧急应对",
            children=[
                BTNode(
                    node_type=NodeType.CONDITION,
                    name="有紧急军情",
                    condition="context.get('has_emergency', False)"
                ),
                BTNode(
                    node_type=NodeType.SELECTOR,
                    name="军事决策",
                    children=[
                        BTNode(
                            node_type=NodeType.SEQUENCE,
                            name="主动出击",
                            children=[
                                BTNode(
                                    node_type=NodeType.CONDITION,
                                    name="兵力占优",
                                    condition="context.get('military_advantage', False)"
                                ),
                                BTNode(
                                    node_type=NodeType.ACTION,
                                    name="主动进攻",
                                    action="generate_military_response"
                                ),
                            ]
                        ),
                        BTNode(
                            node_type=NodeType.ACTION,
                            name="坚守待援",
                            action="generate_defensive_response"
                        ),
                    ]
                ),
            ]
        ),
        BTNode(
            node_type=NodeType.SEQUENCE,
            name="内政处理",
            children=[
                BTNode(
                    node_type=NodeType.CONDITION,
                    name="有内政事务",
                    condition="context.get('has_internal_affairs', False)"
                ),
                BTNode(
                    node_type=NodeType.ACTION,
                    name="处理政务",
                    action="generate_governance_response"
                ),
            ]
        ),
        BTNode(
            node_type=NodeType.SEQUENCE,
            name="社交互动",
            children=[
                BTNode(
                    node_type=NodeType.CONDITION,
                    name="有人对话",
                    condition="context.get('in_dialogue', True)"
                ),
                BTNode(
                    node_type=NodeType.ACTION,
                    name="对话回复",
                    action="generate_dialogue_response"
                ),
            ]
        ),
        BTNode(
            node_type=NodeType.ACTION,
            name="默认行为",
            action="generate_default_response"
        ),
    ]
)


# 不同角色类型的行为树模板
BT_TEMPLATES = {
    "ruler": DEFAULT_CHARACTER_BT,  # 君主/统治者
    "warrior": BTNode(  # 武将
        node_type=NodeType.SELECTOR,
        name="武将决策",
        children=[
            BTNode(
                node_type=NodeType.SEQUENCE,
                name="战斗优先",
                children=[
                    BTNode(
                        node_type=NodeType.CONDITION,
                        name="有战斗",
                        condition="context.get('in_battle', False)"
                    ),
                    BTNode(
                        node_type=NodeType.ACTION,
                        name="战斗应对",
                        action="generate_battle_response"
                    ),
                ]
            ),
            BTNode(
                node_type=NodeType.ACTION,
                name="日常训练",
                action="generate_training_response"
            ),
        ]
    ),
    "advisor": BTNode(  # 谋士
        node_type=NodeType.SELECTOR,
        name="谋士决策",
        children=[
            BTNode(
                node_type=NodeType.SEQUENCE,
                name="进谏",
                children=[
                    BTNode(
                        node_type=NodeType.CONDITION,
                        name="君主询问",
                        condition="context.get('asked_for_advice', False)"
                    ),
                    BTNode(
                        node_type=NodeType.ACTION,
                        name="提出建议",
                        action="generate_advice_response"
                    ),
                ]
            ),
            BTNode(
                node_type=NodeType.ACTION,
                name="观察分析",
                action="generate_analysis_response"
            ),
        ]
    ),
}


def load_bt_from_dict(data: dict) -> BTNode:
    """从字典加载行为树"""
    node_type = NodeType(data.get("node_type", "selector"))
    node = BTNode(
        node_type=node_type,
        name=data.get("name", "未命名"),
        condition=data.get("condition"),
        action=data.get("action"),
        metadata=data.get("metadata", {}),
    )

    for child_data in data.get("children", []):
        child = load_bt_from_dict(child_data)
        node.children.append(child)

    return node


def dump_bt_to_dict(node: BTNode) -> dict:
    """将行为树转为字典"""
    result = {
        "node_type": node.node_type.value,
        "name": node.name,
        "metadata": node.metadata,
    }

    if node.condition:
        result["condition"] = node.condition
    if node.action:
        result["action"] = node.action
    if node.children:
        result["children"] = [dump_bt_to_dict(c) for c in node.children]

    return result
