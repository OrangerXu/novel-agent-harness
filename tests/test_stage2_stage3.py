"""
测试 Stage 2 宏观分析师和 Stage 3 角色工厂
使用 Mock Neo4j 客户端进行测试
"""
import pytest
import asyncio

from src.storage.mock_neo4j import MockNeo4jClient
from src.models.character import Character, Relationship
from src.core.stage2.macro_analyst import MacroAnalystHarness
from src.core.stage3.orchestrator import Orchestrator
from src.core.stage3.role_prompt_builder import RolePromptBuilder
from src.core.stage3.memory.memory_bank import MemoryBank
from src.core.stage3.behavior_tree.dsl import DEFAULT_CHARACTER_BT, BT_TEMPLATES
from src.core.stage3.behavior_tree.executor import BehaviorTreeExecutor
from src.core.stage3.guardrail import GuardrailLayer
from src.core.stage3.character_agent import CharacterAgent


class MockLLMClient:
    """模拟 LLM 客户端"""

    async def generate(self, prompt: str, **kwargs) -> str:
        return f"模拟回复：收到消息"

    async def generate_json(self, prompt: str, **kwargs) -> dict:
        return {
            "core_values": "测试价值观",
            "power_structure": "测试权力结构",
            "typical_roles": "测试角色类型",
            "arc_type": "growth",
            "key_turning_points": ["转折点1", "转折点2"],
        }

    async def stream(self, prompt: str, **kwargs):
        yield "模拟流式回复"


@pytest.fixture
async def setup_mock_db():
    """准备 Mock 数据库"""
    client = MockNeo4jClient()
    await client.init_schema()

    # 创建测试角色
    characters = [
        Character(id="char_001", name="李世民", aliases=["秦王"], gender="男", faction="唐", importance=5),
        Character(id="char_002", name="李渊", aliases=["唐高祖"], gender="男", faction="唐", importance=4),
        Character(id="char_003", name="李建成", aliases=["太子"], gender="男", faction="唐", importance=4),
        Character(id="char_004", name="魏征", aliases=["魏玄成"], gender="男", faction="唐", importance=4),
        Character(id="char_005", name="王世充", aliases=["郑帝"], gender="男", faction="郑", importance=4),
    ]

    for char in characters:
        await client.create_character(char)

    # 创建关系
    relationships = [
        Relationship(source_id="char_001", target_id="char_002", type="父子", strength=3, description="父子关系微妙"),
        Relationship(source_id="char_001", target_id="char_003", type="兄弟", strength=2, description="兄弟阋墙"),
        Relationship(source_id="char_001", target_id="char_004", type="君臣", strength=5, description="君臣相得"),
        Relationship(source_id="char_001", target_id="char_005", type="敌对", strength=1, description="势不两立"),
        Relationship(source_id="char_002", target_id="char_003", type="父子", strength=4, description="太子之位"),
    ]

    for rel in relationships:
        await client.create_relationship(rel)

    return client


@pytest.mark.asyncio
async def test_macro_analyst(setup_mock_db):
    """测试宏观分析师"""
    print("\n🧪 测试宏观分析师...")

    neo4j = setup_mock_db
    llm = MockLLMClient()
    analyst = MacroAnalystHarness(neo4j, llm)

    # 执行分析
    report = await analyst.analyze(top_k=10)

    # 验证势力检测
    assert len(report.factions) >= 1
    print(f"✅ 检测到 {len(report.factions)} 个势力")

    # 验证角色排序
    assert len(report.character_ranks) > 0
    top = report.character_ranks[0]
    assert top.character_id == "char_001"  # 李世民应该排第一
    print(f"✅ 角色排序完成，Top1: {top.name} (score={top.composite_score})")

    # 验证矛盾矩阵
    assert len(report.conflict_matrix) > 0
    print(f"✅ 矛盾矩阵包含 {len(report.conflict_matrix)} 对冲突")

    # 验证报告转换
    data = analyst.report_to_dict(report)
    assert "factions" in data
    assert "character_ranks" in data
    print("✅ 报告转字典成功")


@pytest.mark.asyncio
async def test_orchestrator():
    """测试并发编排器"""
    print("\n🧪 测试并发编排器...")

    orch = Orchestrator(max_concurrent=3)

    async def mock_generate(char_id: str):
        await asyncio.sleep(0.1)
        return {"status": "success", "char_id": char_id}

    char_ids = ["char_001", "char_002", "char_003", "char_004", "char_005"]
    tasks = await orch.schedule(char_ids, mock_generate)

    # 验证所有任务完成
    completed = sum(1 for t in tasks if t.status == "completed")
    assert completed == len(char_ids)
    print(f"✅ 并发编排完成，{completed}/{len(char_ids)} 成功")

    # 验证进度
    progress = orch.get_progress()
    assert progress["completed"] == len(char_ids)
    assert progress["progress_percent"] == 100.0
    print("✅ 进度统计正确")


@pytest.mark.asyncio
async def test_role_prompt_builder(setup_mock_db):
    """测试 Role Prompt 构建器"""
    print("\n🧪 测试 Role Prompt 构建器...")

    neo4j = setup_mock_db
    llm = MockLLMClient()
    builder = RolePromptBuilder(neo4j, llm)

    result = await builder.build("char_001")

    assert "system_prompt" in result
    assert "character_name" in result
    assert result["character_name"] == "李世民"
    assert "李世民" in result["system_prompt"]
    print("✅ Role Prompt 构建成功")

    # 验证 Prompt 包含关键信息
    prompt = result["system_prompt"]
    assert "身份" in prompt
    assert "性格特征" in prompt
    assert "人际关系认知" in prompt
    print("✅ Prompt 结构完整")


@pytest.mark.asyncio
async def test_memory_bank():
    """测试三层记忆架构"""
    print("\n🧪 测试三层记忆架构...")

    bank = MemoryBank("char_001")

    # 初始化语义记忆
    char_data = {
        "personalityKeywords": ["果决", "雄才大略", "重情重义"],
        "relations": [
            {"target": "魏征", "type": "君臣"},
            {"target": "李建成", "type": "敌对"},
        ]
    }
    await bank.initialize_from_character(char_data)

    # 验证语义记忆
    assert len(bank.semantic) == 4  # 3个信念 + 1个厌恶
    print(f"✅ 语义记忆初始化完成，共 {len(bank.semantic)} 条")

    # 添加对话
    await bank.add_dialogue("user", "陛下，突厥来犯！")
    await bank.add_dialogue("assistant", "朕当亲征！")
    assert len(bank.short_term) == 2
    print("✅ 短期记忆添加成功")

    # 检索记忆
    result = await bank.retrieve("突厥")
    assert "memories" in result
    print(f"✅ 记忆检索成功，返回 {len(result['memories'])} 条")


@pytest.mark.asyncio
async def test_behavior_tree():
    """测试行为树执行"""
    print("\n🧪 测试行为树执行...")

    llm = MockLLMClient()
    executor = BehaviorTreeExecutor(llm)

    # 测试对话场景
    context = {
        "character_name": "李世民",
        "user_message": "陛下，臣有本奏！",
        "memories": "暂无",
        "role_prompt": "你是李世民",
        "in_dialogue": True,
    }

    result = await executor.execute(DEFAULT_CHARACTER_BT, context)

    assert "response" in result
    assert "execution_path" in result
    assert len(result["execution_path"]) > 0
    print(f"✅ 行为树执行成功，路径: {' -> '.join(result['execution_path'])}")


@pytest.mark.asyncio
async def test_guardrail():
    """测试护栏层"""
    print("\n🧪 测试护栏层...")

    char_data = {
        "name": "李世民",
        "personalityKeywords": ["忠诚", "重情重义"],
    }
    guardrail = GuardrailLayer(char_data)

    # 测试正常回复
    valid_response = "朕观天下大势，当亲征突厥。"
    result = guardrail.validate(valid_response)
    assert result["is_valid"] is True
    print("✅ 正常回复通过校验")

    # 测试时代错误
    invalid_response = "朕用手机查看了一下战报。"
    result = guardrail.validate(invalid_response)
    assert result["is_valid"] is False
    assert any("时代错误" in v for v in result["violations"])
    print("✅ 时代错误被拦截")

    # 测试人设漂移
    third_person = "李世民说：朕要出征。"
    result = guardrail.validate(third_person)
    assert result["is_valid"] is False
    assert any("人设漂移" in v for v in result["violations"])
    print("✅ 人设漂移被拦截")


@pytest.mark.asyncio
async def test_character_agent(setup_mock_db):
    """测试完整角色 Agent"""
    print("\n🧪 测试完整角色 Agent...")

    neo4j = setup_mock_db
    llm = MockLLMClient()

    # 创建 Agent
    agent = CharacterAgent("char_001", neo4j, llm)
    await agent.initialize()

    # 验证初始化
    assert agent.character_data is not None
    assert agent.role_prompt is not None
    assert agent.guardrail is not None
    print("✅ Agent 初始化成功")

    # 获取 Profile
    profile = await agent.get_profile()
    assert profile["character_name"] == "李世民"
    assert "memory_stats" in profile
    print("✅ Profile 获取成功")

    # 测试对话
    result = await agent.respond("陛下，突厥来犯，如何应对？")
    assert "response" in result
    assert "character_name" in result
    assert result["character_name"] == "李世民"
    print(f"✅ 对话成功，回复: {result['response'][:30]}...")

    # 验证记忆更新
    assert len(agent.memory.short_term) == 2  # user + assistant
    print("✅ 记忆更新成功")


@pytest.mark.asyncio
async def test_end_to_end_stage2_stage3():
    """端到端测试：Stage 1 -> Stage 2 -> Stage 3"""
    print("\n🚀 端到端测试 Stage 2 + Stage 3...")

    # 1. 准备 Mock DB
    neo4j = MockNeo4jClient()
    await neo4j.init_schema()

    # 2. 创建角色和关系
    characters = [
        Character(id="char_001", name="李世民", aliases=["秦王"], gender="男", faction="唐", importance=5),
        Character(id="char_002", name="魏征", aliases=["魏玄成"], gender="男", faction="唐", importance=4),
    ]
    for char in characters:
        await neo4j.create_character(char)

    await neo4j.create_relationship(
        Relationship(source_id="char_001", target_id="char_002", type="君臣", strength=5)
    )

    # 3. Stage 2: 宏观分析
    llm = MockLLMClient()
    analyst = MacroAnalystHarness(neo4j, llm)
    report = await analyst.analyze(top_k=10)
    assert len(report.character_ranks) == 2
    print(f"✅ 宏观分析完成，识别 {len(report.factions)} 个势力")

    # 4. Stage 3: 生成 Agent
    agent = CharacterAgent("char_001", neo4j, llm)
    await agent.initialize()
    print("✅ Agent 生成成功")

    # 5. 对话测试
    result = await agent.respond("魏卿，朕有一事相询。")
    assert result["character_name"] == "李世民"
    print(f"✅ 对话成功: {result['response'][:50]}...")

    print("\n🎉 Stage 2 + Stage 3 端到端测试全部通过！")
