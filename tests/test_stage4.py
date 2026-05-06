"""
测试 Stage 4 质量评估系统
使用 Mock Neo4j 客户端进行测试
"""
import pytest

from src.storage.mock_neo4j import MockNeo4jClient
from src.models.character import Character, Relationship
from src.core.stage4.consistency_checker import ConsistencyChecker, ConsistencyIssue
from src.core.stage4.dialogue_evaluator import DialogueEvaluator, Dimension
from src.core.stage4.ab_test_framework import ABTestFramework
from src.core.stage4.quality_controller import QualityController


class MockLLMClient:
    """模拟 LLM 客户端"""

    async def generate(self, prompt: str, **kwargs) -> str:
        return "模拟回复"

    async def generate_json(self, prompt: str, **kwargs) -> dict:
        return {}

    async def stream(self, prompt: str, **kwargs):
        yield "模拟流式回复"


@pytest.fixture
def mock_db():
    """准备 Mock 数据库"""
    client = MockNeo4jClient()

    # 创建测试角色
    characters = [
        Character(id="char_001", name="李世民", aliases=["秦王"], gender="男", faction="唐", importance=5,
                  personality_keywords=["果决", "雄才大略", "重情重义"]),
        Character(id="char_002", name="魏征", aliases=["魏玄成"], gender="男", faction="唐", importance=4,
                  personality_keywords=["刚直", "忠诚", "敢谏"]),
        Character(id="char_003", name="李建成", aliases=["太子"], gender="男", faction="唐", importance=4),
    ]

    for char in characters:
        client.characters[char.id] = {
            "id": char.id,
            "name": char.name,
            "aliases": char.aliases,
            "gender": char.gender,
            "faction": char.faction,
            "importance": char.importance,
            "personalityKeywords": char.personality_keywords,
        }

    # 创建关系
    client.relationships = [
        {"source_id": "char_001", "target_id": "char_002", "type": "君臣", "strength": 5, "description": "君臣相得"},
        {"source_id": "char_001", "target_id": "char_003", "type": "兄弟", "strength": 2, "description": "兄弟阋墙"},
    ]

    return client


@pytest.fixture
def mock_llm():
    return MockLLMClient()


@pytest.mark.asyncio
async def test_consistency_checker(mock_db, mock_llm):
    """测试一致性检查器"""
    print("\n🧪 测试一致性检查器...")

    checker = ConsistencyChecker(mock_db, mock_llm)

    dialogue_history = [
        {"role": "user", "content": "陛下，如何看待魏征？"},
        {"role": "assistant", "content": "朕视魏征为明镜，虽有时直言刺耳，然于国有益。"},
    ]

    result = await checker.check_all("char_001", dialogue_history)

    assert "passed" in result
    assert "score" in result
    assert "issues" in result
    assert "details" in result
    print(f"✅ 一致性检查完成，分数: {result['score']:.2f}, 通过: {result['passed']}")

    # 测试历史一致性 - 角色声称参与了不存在的事件
    bad_dialogue = [
        {"role": "assistant", "content": "朕用手机给魏征发了消息。"},
    ]
    result2 = await checker.check_all("char_001", bad_dialogue)
    # 应该发现时代错误
    worldview_issues = [i for i in result2["issues"] if i.issue_type == "worldview"]
    assert len(worldview_issues) > 0
    print(f"✅ 检测到世界观违规: {len(worldview_issues)} 个")


@pytest.mark.asyncio
async def test_dialogue_evaluator(mock_llm):
    """测试对话质量评估器"""
    print("\n🧪 测试对话质量评估器...")

    evaluator = DialogueEvaluator(mock_llm)

    character_data = {
        "id": "char_001",
        "name": "李世民",
        "personalityKeywords": ["果决", "雄才大略"],
        "faction": "唐",
    }

    dialogue_history = [
        {"role": "user", "content": "陛下，突厥来犯，如何应对？"},
    ]

    # 测试高质量回复
    good_response = "朕当亲征！突厥虽强，然我大唐将士用命，何惧之有？"
    eval_good = await evaluator.evaluate(
        "char_001", character_data, dialogue_history, good_response
    )

    assert eval_good.overall_score > 0
    assert len(eval_good.dimension_scores) == 6
    print(f"✅ 高质量回复评分: {eval_good.overall_score:.2f}")

    # 测试低质量回复（第三人称 + 现代词汇）
    bad_response = "李世民说：我用手机查了一下，突厥人很多。"
    eval_bad = await evaluator.evaluate(
        "char_001", character_data, dialogue_history, bad_response
    )

    assert eval_bad.overall_score < eval_good.overall_score
    print(f"✅ 低质量回复评分: {eval_bad.overall_score:.2f} (应低于高质量)")

    # 验证维度评分
    in_char = next(d for d in eval_bad.dimension_scores if d.dimension == Dimension.IN_CHARACTER)
    assert in_char.score < 8  # 第三人称应该扣分
    print(f"✅ 入戏维度评分: {in_char.score:.2f}")

    knowledge = next(d for d in eval_bad.dimension_scores if d.dimension == Dimension.KNOWLEDGE_BOUNDARY)
    assert knowledge.score <= 8  # 现代词汇应该扣分（允许等于8因为只扣2分且基础分10分）
    print(f"✅ 知识边界评分: {knowledge.score:.2f}")


@pytest.mark.asyncio
async def test_ab_test_framework(mock_llm):
    """测试 A/B 测试框架"""
    print("\n🧪 测试 A/B 测试框架...")

    ab = ABTestFramework(mock_llm)

    # 创建测试
    test_id = await ab.create_test(
        name="温度参数对比",
        variant_a_config={"temperature": 0.3, "prompt_template": "保守风格"},
        variant_b_config={"temperature": 0.9, "prompt_template": "奔放风格"},
        test_scenarios=[
            {"message": "陛下，臣有本奏！", "context": {}, "dialogue_history": []},
            {"message": "太子谋反了！", "context": {}, "dialogue_history": []},
        ]
    )

    assert test_id.startswith("abtest_")
    print(f"✅ A/B 测试创建成功: {test_id}")

    # 模拟生成器
    async def mock_generator(config, message, context):
        temp = config.get("temperature", 0.8)
        if temp > 0.5:
            return f"奔放回复：{message}"
        return f"保守回复：{message}"

    character_data = {"id": "char_001", "name": "李世民"}

    # 运行测试
    result = await ab.run_test(test_id, character_data, mock_generator)

    # 两个变体平均分可能相同，winner 可能为 None
    assert result.sample_size == 2
    print(f"✅ A/B 测试完成，胜者: {result.winner}, 提升: {result.improvement}%")

    # 获取报告
    report = ab.get_test_report(test_id)
    assert report["status"] == "completed"
    assert "variant_a" in report
    assert "variant_b" in report
    print("✅ 测试报告生成成功")


@pytest.mark.asyncio
async def test_quality_controller(mock_db, mock_llm):
    """测试质量控制器"""
    print("\n🧪 测试质量控制器...")

    controller = QualityController(mock_db, mock_llm)

    character_data = {
        "id": "char_001",
        "name": "李世民",
        "personalityKeywords": ["果决", "雄才大略"],
        "faction": "唐",
    }

    # 写入角色到 mock db
    mock_db.characters["char_001"] = character_data

    dialogue_history = [
        {"role": "user", "content": "陛下，突厥来犯！"},
    ]

    response = "朕当亲征！突厥虽强，然我大唐将士用命，何惧之有？"

    # 评估对话
    report = await controller.evaluate_dialogue_turn(
        "char_001", character_data, dialogue_history, response
    )

    assert report.character_id == "char_001"
    assert report.character_name == "李世民"
    assert report.overall_quality_score > 0
    assert report.consistency_score > 0
    assert report.dialogue_score > 0
    print(f"✅ 质量评估完成，总分: {report.overall_quality_score:.2f}")

    # 验证报告转换
    data = controller.report_to_dict(report)
    assert "overall_quality_score" in data
    assert "issues" in data
    assert "evaluation" in data
    assert "recommendations" in data
    print("✅ 报告转字典成功")


@pytest.mark.asyncio
async def test_quality_controller_batch(mock_db, mock_llm):
    """测试批量评估"""
    print("\n🧪 测试批量评估...")

    controller = QualityController(mock_db, mock_llm)

    character_data = {
        "id": "char_001",
        "name": "李世民",
        "personalityKeywords": ["果决"],
        "faction": "唐",
    }
    mock_db.characters["char_001"] = character_data

    # 多个对话会话
    sessions = [
        [
            {"role": "user", "content": "陛下好"},
            {"role": "assistant", "content": "朕安。卿有何事？"},
        ],
        [
            {"role": "user", "content": "突厥来犯"},
            {"role": "assistant", "content": "朕当亲征！"},
        ],
    ]

    result = await controller.batch_evaluate("char_001", sessions)

    assert "total_evaluated" in result
    assert "average_scores" in result
    assert "pass_rate" in result
    print(f"✅ 批量评估完成，评估轮数: {result['total_evaluated']}")
    print(f"✅ 平均分: {result['average_scores']['overall']:.2f}")
    print(f"✅ 通过率: {result['pass_rate']:.1f}%")


@pytest.mark.asyncio
async def test_end_to_end_stage4():
    """Stage 4 端到端测试"""
    print("\n🚀 Stage 4 端到端测试...")

    # 1. 准备数据
    mock_db = MockNeo4jClient()
    mock_db.characters["char_001"] = {
        "id": "char_001",
        "name": "李世民",
        "personalityKeywords": ["果决", "雄才大略"],
        "faction": "唐",
        "relations": [{"target": "魏征", "type": "君臣", "strength": 5}],
        "events": [],
    }

    llm = MockLLMClient()
    controller = QualityController(mock_db, llm)

    # 2. 评估高质量回复
    good_response = "朕视魏征为明镜，虽有时直言刺耳，然于国有益。"
    report = await controller.evaluate_dialogue_turn(
        "char_001",
        mock_db.characters["char_001"],
        [{"role": "user", "content": "陛下如何看待魏征？"}],
        good_response
    )

    assert report.passed
    print(f"✅ 高质量回复通过评估: {report.overall_quality_score:.2f}分")

    # 3. 评估低质量回复
    bad_response = "李世民说：我用手机查了，魏征是个好人。"
    report_bad = await controller.evaluate_dialogue_turn(
        "char_001",
        mock_db.characters["char_001"],
        [{"role": "user", "content": "陛下如何看待魏征？"}],
        bad_response
    )

    assert not report_bad.passed or report_bad.overall_quality_score < report.overall_quality_score
    print(f"✅ 低质量回复评分较低: {report_bad.overall_quality_score:.2f}分")

    # 4. 检查问题详情（issues 来自一致性检查，低质量回复主要触发 dialogue_eval 的 weaknesses）
    # 由于 mock 数据有限，issues 可能为空，但 evaluation 中应该有 weaknesses
    has_issues = len(report_bad.issues) > 0 or len(report_bad.evaluation.weaknesses) > 0
    assert has_issues
    if report_bad.issues:
        print(f"✅ 检测到 {len(report_bad.issues)} 个一致性问题")
    if report_bad.evaluation.weaknesses:
        print(f"✅ 检测到 {len(report_bad.evaluation.weaknesses)} 个对话质量弱点")

    print("\n🎉 Stage 4 端到端测试全部通过！")
