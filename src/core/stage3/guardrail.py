"""
Stage 3: 护栏层
防止知识越界、人设漂移、时代错误
"""
from typing import Dict, Any, List


class GuardrailLayer:
    """护栏层 - 角色一致性校验"""

    # 现代词汇黑名单
    MODERN_WORDS = [
        "互联网", "手机", "电脑", "汽车", "飞机", "火车",
        "电视", "电影", "照片", "电话", "电梯", "冰箱",
        "空调", "洗衣机", "微波炉", "电子", "网络",
        "软件", "硬件", "程序", "代码", "数据", "算法",
        "AI", "人工智能", "机器人", "无人机", "卫星",
        "原子弹", "导弹", "坦克", "机关枪", "手榴弹",
    ]

    def __init__(self, character_data: Dict[str, Any]):
        self.character = character_data
        self.unknown_facts: List[str] = []
        self.taboos: List[str] = []
        self._init_rules()

    def _init_rules(self):
        """初始化护栏规则"""
        # 从角色数据提取未知事实（知识边界）
        self.unknown_facts = [
            "未来发生的事件",
            "其他角色的秘密计划",
            "现代概念和科技",
            "自己死亡的方式和时间",
        ]

        # 从角色数据提取禁忌
        personality = self.character.get("personalityKeywords", [])
        if "重情重义" in personality:
            self.taboos.append("背叛亲友")
        if "忠诚" in personality:
            self.taboos.append("背叛君主")
        if "刚直" in personality:
            self.taboos.append("阿谀奉承")

    def validate(self, response: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        校验回复是否符合角色设定
        返回：{"is_valid": bool, "violations": [], "repaired": str}
        """
        violations = []
        context = context or {}

        # 1. 知识边界检查
        for fact in self.unknown_facts:
            if fact.lower() in response.lower():
                violations.append(f"知识越界：提及了不应知道的信息'{fact}'")

        # 2. 禁忌检查
        for taboo in self.taboos:
            if taboo in response:
                violations.append(f"触犯禁忌：'{taboo}'")

        # 3. 时代错误检查（现代词汇）
        for word in self.MODERN_WORDS:
            if word in response:
                violations.append(f"时代错误：使用了现代词汇'{word}'")

        # 4. 人设一致性检查（简化版：检查是否使用第一人称）
        name = self.character.get("name", "")
        # 角色应该用"朕"、"我"、"本王"等第一人称，而不是直呼自己名字
        if f"{name}说" in response or f"{name}认为" in response:
            violations.append(f"人设漂移：使用了第三人称描述自己，应保持第一人称")

        # 5. 语言风格检查（长度合理性）
        if len(response) > 2000:
            violations.append("回复过长，可能包含不自然的内容")

        return {
            "is_valid": len(violations) == 0,
            "violations": violations,
            "response": response,
        }

    def repair_prompt(self, violations: List[str], original_response: str, context: Dict[str, Any]) -> str:
        """生成修复 Prompt"""
        name = self.character.get("name", "角色")

        prompt = f"""你是{name}，之前的回复存在以下问题：

{chr(10).join(f"- {v}" for v in violations)}

原回复：{original_response}

请重新生成回复，确保：
1. 严格保持第一人称
2. 不使用任何现代词汇
3. 不提及自己不可能知道的信息
4. 符合角色的性格和身份

请直接输出修正后的回复，不要解释修改原因。
"""
        return prompt
