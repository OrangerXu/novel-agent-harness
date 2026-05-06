"""
Stage 3: 行为树执行引擎
执行行为树，追踪执行路径，调用 LLM 生成具体回复
"""
from typing import Dict, Any, List, Optional, Callable
from src.core.stage3.behavior_tree.dsl import BTNode, NodeType, DEFAULT_CHARACTER_BT
from src.core.llm.base import LLMClient


class BehaviorTreeExecutor:
    """行为树执行器"""

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client
        self.execution_path: List[str] = []
        self.context: Dict[str, Any] = {}
        self.action_handlers: Dict[str, Callable] = {}

        # 注册默认动作处理器
        self._register_default_handlers()

    def _register_default_handlers(self):
        """注册默认动作处理器"""
        self.action_handlers = {
            "generate_dialogue_response": self._handle_dialogue,
            "generate_military_response": self._handle_military,
            "generate_defensive_response": self._handle_defensive,
            "generate_governance_response": self._handle_governance,
            "generate_default_response": self._handle_default,
            "generate_battle_response": self._handle_battle,
            "generate_training_response": self._handle_training,
            "generate_advice_response": self._handle_advice,
            "generate_analysis_response": self._handle_analysis,
        }

    async def execute(self, root: BTNode, context: Dict[str, Any]) -> Dict[str, Any]:
        """执行行为树"""
        self.execution_path = []
        self.context = context

        result = await self._evaluate_node(root)

        return {
            "response": result.get("response", ""),
            "thought": result.get("thought", ""),
            "execution_path": self.execution_path,
            "action": result.get("action", ""),
        }

    async def _evaluate_node(self, node: BTNode) -> Dict[str, Any]:
        """评估单个节点"""
        self.execution_path.append(node.name)

        if node.node_type == NodeType.SELECTOR:
            return await self._evaluate_selector(node)
        elif node.node_type == NodeType.SEQUENCE:
            return await self._evaluate_sequence(node)
        elif node.node_type == NodeType.CONDITION:
            return await self._evaluate_condition(node)
        elif node.node_type == NodeType.ACTION:
            return await self._evaluate_action(node)

        return {"response": "", "thought": "", "action": ""}

    async def _evaluate_selector(self, node: BTNode) -> Dict[str, Any]:
        """评估选择节点：从左到右，第一个成功即返回"""
        for child in node.children:
            result = await self._evaluate_node(child)
            if result.get("success", True) and result.get("response"):
                return result
        return {"response": "", "thought": "", "action": "", "success": False}

    async def _evaluate_sequence(self, node: BTNode) -> Dict[str, Any]:
        """评估序列节点：从左到右，全部成功才返回"""
        final_result = {"response": "", "thought": "", "action": "", "success": True}

        for child in node.children:
            result = await self._evaluate_node(child)
            if not result.get("success", True):
                return {"response": "", "thought": "", "action": "", "success": False}
            if result.get("response"):
                final_result = result

        return final_result

    async def _evaluate_condition(self, node: BTNode) -> Dict[str, Any]:
        """评估条件节点"""
        if not node.condition:
            return {"success": True}

        try:
            # 安全地评估条件表达式
            condition_result = eval(node.condition, {"context": self.context, "__builtins__": {}})
            return {"success": bool(condition_result)}
        except Exception as e:
            print(f"条件评估失败: {node.condition}, 错误: {e}")
            return {"success": False}

    async def _evaluate_action(self, node: BTNode) -> Dict[str, Any]:
        """评估动作节点"""
        if not node.action:
            return {"response": "", "thought": "", "action": "", "success": True}

        handler = self.action_handlers.get(node.action)
        if handler:
            result = await handler()
            return {**result, "success": True}

        # 如果没有处理器，返回默认响应
        return {"response": "", "thought": f"未实现的动作: {node.action}", "action": node.action, "success": True}

    # ===== 动作处理器 =====

    async def _handle_dialogue(self) -> Dict[str, Any]:
        """处理对话回复"""
        character_name = self.context.get("character_name", "角色")
        user_message = self.context.get("user_message", "")
        memories = self.context.get("memories", "")
        role_prompt = self.context.get("role_prompt", "")

        prompt = f"""{role_prompt}

## 当前对话
{memories}

对方说：{user_message}

请先输出 Thought（说明你的决策理由），再输出 Action（具体回复）。
格式：
Thought: ...
Action: ...
"""

        response = await self.llm.generate(prompt, max_tokens=800, temperature=0.8)
        return self._parse_thought_action(response)

    async def _handle_military(self) -> Dict[str, Any]:
        """处理军事进攻"""
        character_name = self.context.get("character_name", "")
        prompt = f"你是{character_name}，当前军事形势有利，决定主动出击。请用第一人称表达决心和部署。"
        response = await self.llm.generate(prompt, max_tokens=500, temperature=0.9)
        return {"response": response, "thought": "兵力占优，选择主动出击"}

    async def _handle_defensive(self) -> Dict[str, Any]:
        """处理防守"""
        character_name = self.context.get("character_name", "")
        prompt = f"你是{character_name}，当前敌强我弱，决定坚守待援。请用第一人称表达决心。"
        response = await self.llm.generate(prompt, max_tokens=500, temperature=0.8)
        return {"response": response, "thought": "兵力不足，选择坚守待援"}

    async def _handle_governance(self) -> Dict[str, Any]:
        """处理政务"""
        character_name = self.context.get("character_name", "")
        prompt = f"你是{character_name}，正在处理内政事务。请用第一人称表达治国理念。"
        response = await self.llm.generate(prompt, max_tokens=500, temperature=0.7)
        return {"response": response, "thought": "处理内政事务"}

    async def _handle_default(self) -> Dict[str, Any]:
        """默认行为"""
        character_name = self.context.get("character_name", "")
        prompt = f"你是{character_name}，当前没有特别紧急的事务。请用第一人称描述当前状态或思考。"
        response = await self.llm.generate(prompt, max_tokens=500, temperature=0.7)
        return {"response": response, "thought": "执行默认行为"}

    async def _handle_battle(self) -> Dict[str, Any]:
        """处理战斗"""
        character_name = self.context.get("character_name", "")
        prompt = f"你是{character_name}，正在战场上。请用第一人称表达战斗决心。"
        response = await self.llm.generate(prompt, max_tokens=500, temperature=0.9)
        return {"response": response, "thought": "身处战场，奋勇杀敌"}

    async def _handle_training(self) -> Dict[str, Any]:
        """处理训练"""
        character_name = self.context.get("character_name", "")
        prompt = f"你是{character_name}，正在训练士兵。请用第一人称表达治军理念。"
        response = await self.llm.generate(prompt, max_tokens=500, temperature=0.7)
        return {"response": response, "thought": "日常训练士兵"}

    async def _handle_advice(self) -> Dict[str, Any]:
        """处理建议"""
        character_name = self.context.get("character_name", "")
        user_message = self.context.get("user_message", "")
        prompt = f"你是{character_name}，君主向你询问对策。请用第一人称提出谏言。对方说：{user_message}"
        response = await self.llm.generate(prompt, max_tokens=600, temperature=0.8)
        return {"response": response, "thought": "向君主进谏"}

    async def _handle_analysis(self) -> Dict[str, Any]:
        """处理分析"""
        character_name = self.context.get("character_name", "")
        prompt = f"你是{character_name}，正在观察局势。请用第一人称分析当前形势。"
        response = await self.llm.generate(prompt, max_tokens=600, temperature=0.7)
        return {"response": response, "thought": "观察分析局势"}

    def _parse_thought_action(self, response: str) -> Dict[str, Any]:
        """解析 Thought/Action 格式"""
        thought = ""
        action = ""

        if "Thought:" in response and "Action:" in response:
            parts = response.split("Action:", 1)
            thought_part = parts[0].replace("Thought:", "").strip()
            action_part = parts[1].strip()
            thought = thought_part
            action = action_part
        else:
            action = response.strip()
            thought = "直接回复"

        return {"response": action, "thought": thought}
