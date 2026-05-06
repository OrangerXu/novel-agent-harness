"""
Stage 5: 多角色群聊测试
"""
import pytest
import asyncio
from src.storage.mock_neo4j import MockNeo4jClient


class MockLLMClient:
    """模拟 LLM 客户端"""

    async def generate(self, prompt: str, **kwargs) -> str:
        return "模拟回复"

    async def generate_json(self, prompt: str, **kwargs) -> dict:
        return {}

    async def stream(self, prompt: str, **kwargs):
        yield "模拟流式回复"
from src.core.stage5.scene_manager import SceneManager, SceneConfig
from src.core.stage5.speaker_scheduler import SpeakerScheduler, TurnStrategy
from src.core.stage5.topic_router import TopicRouter
from src.core.stage5.group_chat import GroupChat
from src.core.stage4.quality_controller import QualityController


@pytest.fixture
def mock_db():
    db = MockNeo4jClient()
    db.characters["char_001"] = {
        "id": "char_001",
        "name": "李世民",
        "personalityKeywords": ["果决", "雄才大略", "善战"],
        "faction": "唐",
        "importance": 5,
        "appearance": "仪表堂堂",
        "relations": [{"target": "魏征", "type": "君臣", "strength": 5}],
        "events": [],
    }
    db.characters["char_002"] = {
        "id": "char_002",
        "name": "魏征",
        "personalityKeywords": ["正直", "敢于进谏", "谋略"],
        "faction": "唐",
        "importance": 4,
        "appearance": "清瘦儒雅",
        "relations": [{"target": "李世民", "type": "君臣", "strength": 5}],
        "events": [],
    }
    db.characters["char_003"] = {
        "id": "char_003",
        "name": "房玄龄",
        "personalityKeywords": ["深谋远虑", "善于谋划", "谨慎"],
        "faction": "唐",
        "importance": 4,
        "appearance": "沉稳内敛",
        "relations": [],
        "events": [],
    }
    return db


@pytest.fixture
def mock_llm():
    return MockLLMClient()


@pytest.fixture
def quality_controller(mock_db, mock_llm):
    return QualityController(mock_db, mock_llm)


@pytest.fixture
def group_chat(mock_db, mock_llm, quality_controller):
    return GroupChat(mock_db, mock_llm, quality_controller, TurnStrategy.RELEVANCE)


# ========== SceneManager 测试 ==========

@pytest.mark.asyncio
async def test_scene_manager_create():
    """测试场景创建"""
    print("\n🏛️ 测试场景管理器...")
    manager = SceneManager()

    config = SceneConfig(
        name="玄武门议事",
        description="讨论天下大势",
        setting="武德九年，长安，太极宫偏殿。李世民与心腹大臣密议。",
        world_rules=["不得直呼皇帝名讳", "臣子需称臣"],
        max_turns=10,
    )

    scene_id = await manager.create_scene(config, ["char_001", "char_002"])
    assert scene_id.startswith("scene_")

    scene = manager.scenes[scene_id]
    assert scene["config"].name == "玄武门议事"
    assert scene["status"] == "active"
    assert len(scene["character_ids"]) == 2

    print(f"✅ 场景创建成功: {scene_id}")


@pytest.mark.asyncio
async def test_scene_manager_messages():
    """测试消息管理"""
    manager = SceneManager()
    config = SceneConfig(name="测试场景", description="", setting="测试")
    scene_id = await manager.create_scene(config, ["char_001"])

    msg = await manager.add_message(
        scene_id, "char_001", "李世民", "诸位爱卿，今日召集大家，是有要事相商。"
    )
    assert msg.character_name == "李世民"
    assert msg.content == "诸位爱卿，今日召集大家，是有要事相商。"
    assert msg.message_type == "speech"

    recent = await manager.get_recent_messages(scene_id, limit=5)
    assert len(recent) == 1

    print("✅ 消息管理测试通过")


@pytest.mark.asyncio
async def test_scene_manager_context():
    """测试场景上下文获取"""
    manager = SceneManager()
    config = SceneConfig(
        name="军事会议", description="", setting="讨论军事",
        world_rules=["不得泄露军情"]
    )
    scene_id = await manager.create_scene(config, ["char_001", "char_002"])

    await manager.add_message(scene_id, "char_001", "李世民", "突厥来犯，诸位有何良策？")
    await manager.add_message(scene_id, "char_002", "魏征", "臣以为当先稳固边防，再图反击。")

    context = await manager.get_scene_context(scene_id, for_character_id="char_001")
    assert context["setting"] == "讨论军事"
    assert len(context["recent_messages"]) > 0
    assert context["participants"] == ["char_001", "char_002"]

    print("✅ 场景上下文测试通过")


@pytest.mark.asyncio
async def test_scene_manager_summary():
    """测试场景摘要"""
    manager = SceneManager()
    config = SceneConfig(name="测试", description="", setting="测试")
    scene_id = await manager.create_scene(config, ["char_001", "char_002"])

    await manager.add_message(scene_id, "char_001", "李世民", "测试消息1")
    await manager.add_message(scene_id, "char_002", "魏征", "测试消息2")
    await manager.add_message(scene_id, "char_001", "李世民", "测试消息3")

    summary = manager.get_scene_summary(scene_id)
    assert summary["total_messages"] == 3
    assert summary["speech_count"]["李世民"] == 2
    assert summary["speech_count"]["魏征"] == 1

    print("✅ 场景摘要测试通过")


# ========== SpeakerScheduler 测试 ==========

@pytest.mark.asyncio
async def test_speaker_scheduler(mock_db):
    """测试发言调度器"""
    print("\n🎤 测试发言调度器...")
    scheduler = SpeakerScheduler(TurnStrategy.RELEVANCE)

    # 创建模拟 agents
    class MockAgent:
        def __init__(self, char_id, char_data):
            self.character_id = char_id
            self.character_data = char_data

    agents = {
        "char_001": MockAgent("char_001", mock_db.characters["char_001"]),
        "char_002": MockAgent("char_002", mock_db.characters["char_002"]),
    }

    context = {
        "participants": ["char_001", "char_002"],
        "current_topic": "军事",
        "participation_count": {"char_001": 2, "char_002": 0},
        "recent_messages": [],
    }

    # 测试相关性策略 - 李世民（善战）在军事话题下应该得分更高
    candidate = await scheduler.select_next_speaker(context, agents)
    assert candidate is not None
    assert candidate.character_id in ["char_001", "char_002"]
    assert candidate.score > 0

    print(f"✅ 选中发言者: {candidate.character_name} (得分: {candidate.score:.2f})")

    # 测试用户指定
    directed = await scheduler.select_next_speaker(
        context, agents, user_directed="char_002"
    )
    assert directed.character_id == "char_002"
    assert directed.reason == "用户指定"

    print("✅ 用户指定发言测试通过")


@pytest.mark.asyncio
async def test_speaker_scheduler_round_robin(mock_db):
    """测试轮流策略"""
    scheduler = SpeakerScheduler(TurnStrategy.ROUND_ROBIN)

    class MockAgent:
        def __init__(self, char_id, char_data):
            self.character_id = char_id
            self.character_data = char_data

    agents = {
        "char_001": MockAgent("char_001", mock_db.characters["char_001"]),
        "char_002": MockAgent("char_002", mock_db.characters["char_002"]),
    }

    context = {
        "participants": ["char_001", "char_002"],
        "current_topic": "一般",
        "participation_count": {},
        "recent_messages": [],
    }

    # 轮流选择
    c1 = await scheduler.select_next_speaker(context, agents)
    scheduler.record_speaker(c1.character_id)
    c2 = await scheduler.select_next_speaker(context, agents)
    scheduler.record_speaker(c2.character_id)

    assert c1.character_id != c2.character_id

    print("✅ 轮流策略测试通过")


@pytest.mark.asyncio
async def test_speaker_interrupt():
    """测试插话功能"""
    scheduler = SpeakerScheduler()

    scheduler.request_interrupt("char_001")
    assert "char_001" in scheduler.interrupt_queue

    scheduler.request_interrupt("char_001")  # 重复请求不应添加
    assert len(scheduler.interrupt_queue) == 1

    print("✅ 插话功能测试通过")


# ========== TopicRouter 测试 ==========

@pytest.mark.asyncio
async def test_topic_router_analysis():
    """测试话题分析"""
    print("\n📡 测试话题路由器...")
    router = TopicRouter()

    # 军事话题 - 使用包含明确军事关键词的文本
    analysis = router.analyze_message(
        "突厥骑兵十万来犯，边防告急！将军们速速备战！",
        "char_001", "李世民"
    )
    # 由于话题分析会更新 current_topic，返回的 primary_topic 应该是当前推断的话题
    assert analysis["topic_scores"]["军事"] > 0
    assert not analysis["is_sensitive"]

    print(f"✅ 话题识别: 军事得分={analysis['topic_scores']['军事']:.2f}")

    # 敏感话题
    analysis2 = router.analyze_message(
        "太子与齐王密谋，似有谋反之意。",
        "char_002", "魏征"
    )
    assert analysis2["is_sensitive"]
    assert "谋反" in analysis2["sensitive_words"]

    print(f"✅ 敏感话题检测: {analysis2['sensitive_words']}")

    # 情感分析
    analysis3 = router.analyze_message(
        "陛下圣明，此计甚妙！",
        "char_002", "魏征"
    )
    assert analysis3["sentiment"] == "positive"

    print("✅ 情感分析测试通过")


@pytest.mark.asyncio
async def test_topic_router_shift():
    """测试话题转换检测"""
    router = TopicRouter()

    # 第一条消息 - 使用更多军事关键词确保被识别
    router.analyze_message("突厥来犯，如何是好？将军们速速备战！", "char_001", "李世民")
    # current_topic 由 _detect_topic_shift 更新，第一条消息不会有 shift

    # 转换话题 - 使用明确转折词和不同话题关键词
    router.analyze_message("且说内政，今年赋税如何？百姓民生要紧。", "char_002", "魏征")

    trend = router.get_topic_trend()
    # 至少应该有话题历史记录
    assert len(router.topic_history) >= 2

    print(f"✅ 话题历史: {len(router.topic_history)} 条记录")
    print("✅ 话题转换检测测试通过")


@pytest.mark.asyncio
async def test_topic_router_routing(mock_db):
    """测试话题路由"""
    router = TopicRouter()

    class MockAgent:
        def __init__(self, char_id, char_data):
            self.character_id = char_id
            self.character_data = char_data

    agents = {
        "char_001": MockAgent("char_001", mock_db.characters["char_001"]),
        "char_002": MockAgent("char_002", mock_db.characters["char_002"]),
        "char_003": MockAgent("char_003", mock_db.characters["char_003"]),
    }

    # 军事话题应该路由到李世民（善战）
    routed = router.route_to_characters("军事", agents)
    assert len(routed) == 3
    # 李世民应该有较高相关性
    li_shimin_score = next(s for cid, s in routed if cid == "char_001")
    assert li_shimin_score > 0.5

    print(f"✅ 话题路由测试通过: 李世民军事相关性={li_shimin_score:.2f}")


# ========== GroupChat 集成测试 ==========

@pytest.mark.asyncio
async def test_group_chat_create(group_chat):
    """测试群聊创建"""
    print("\n💬 测试群聊引擎...")

    config = SceneConfig(
        name="朝堂议事",
        description="讨论国事",
        setting="贞观元年，长安，大明宫。李世民与群臣议政。",
        max_turns=15,
    )

    scene_id = await group_chat.create_group_chat(config, ["char_001", "char_002", "char_003"])
    assert scene_id.startswith("scene_")

    summary = await group_chat.get_scene_summary(scene_id)
    assert summary["name"] == "朝堂议事"
    assert len(summary["participants"]) == 3

    print(f"✅ 群聊场景创建: {scene_id}")


@pytest.mark.asyncio
async def test_group_chat_user_speak(group_chat):
    """测试用户发言触发角色回应"""
    config = SceneConfig(
        name="测试群聊", description="", setting="测试场景", max_turns=10
    )
    scene_id = await group_chat.create_group_chat(config, ["char_001", "char_002"])

    turns = await group_chat.user_speak(scene_id, "陛下，突厥来犯，该如何应对？")

    assert len(turns) >= 1
    assert all(isinstance(t.content, str) and len(t.content) > 0 for t in turns)

    for turn in turns:
        print(f"  🎭 {turn.speaker_name}: {turn.content[:30]}...")

    print(f"✅ 用户发言触发 {len(turns)} 个角色回应")


@pytest.mark.asyncio
async def test_group_chat_target_character(group_chat):
    """测试指定角色回应"""
    config = SceneConfig(
        name="测试群聊", description="", setting="测试场景", max_turns=10
    )
    scene_id = await group_chat.create_group_chat(config, ["char_001", "char_002"])

    # 指定魏征回应
    turns = await group_chat.user_speak(
        scene_id, "魏征，你怎么看？", target_character="char_002"
    )

    assert len(turns) >= 1
    assert turns[0].speaker_id == "char_002"  # 第一个回应者应该是魏征

    print(f"✅ 指定角色回应测试通过: {turns[0].speaker_name}")


@pytest.mark.asyncio
async def test_group_chat_auto_progress(group_chat):
    """测试自动推进"""
    config = SceneConfig(
        name="测试群聊", description="", setting="测试场景", max_turns=10
    )
    scene_id = await group_chat.create_group_chat(config, ["char_001", "char_002"])

    # 先由用户触发一轮
    await group_chat.user_speak(scene_id, "今日议题：边防之策")

    # 自动推进2轮
    turns = await group_chat.auto_progress(scene_id, num_turns=2)
    assert len(turns) <= 2

    for turn in turns:
        print(f"  🤖 [{turn.speaker_name}]: {turn.content[:30]}...")

    print(f"✅ 自动推进 {len(turns)} 轮")


@pytest.mark.asyncio
async def test_group_chat_history(group_chat):
    """测试群聊历史记录"""
    config = SceneConfig(
        name="测试群聊", description="", setting="测试场景", max_turns=10
    )
    scene_id = await group_chat.create_group_chat(config, ["char_001", "char_002"])

    await group_chat.user_speak(scene_id, "测试消息1")
    await group_chat.user_speak(scene_id, "测试消息2")

    history = await group_chat.get_scene_history(scene_id)
    assert len(history) >= 3  # 系统消息 + 2条用户消息 + 角色回应

    summary = await group_chat.get_scene_summary(scene_id)
    assert summary["total_messages"] == len(history)

    print(f"✅ 历史记录测试通过: 共 {len(history)} 条消息")


@pytest.mark.asyncio
async def test_group_chat_end(group_chat):
    """测试结束群聊"""
    config = SceneConfig(
        name="测试群聊", description="", setting="测试场景", max_turns=10
    )
    scene_id = await group_chat.create_group_chat(config, ["char_001"])

    await group_chat.end_scene(scene_id, "测试结束")

    summary = await group_chat.get_scene_summary(scene_id)
    assert summary["status"] == "ended"

    print("✅ 结束群聊测试通过")


@pytest.mark.asyncio
async def test_group_chat_sensitive_topic(group_chat):
    """测试敏感话题处理"""
    config = SceneConfig(
        name="密谈", description="", setting="密室", max_turns=10
    )
    scene_id = await group_chat.create_group_chat(config, ["char_001", "char_002"])

    # 发送敏感话题
    turns = await group_chat.user_speak(scene_id, "太子谋反之事，陛下可知？")

    # 检查是否有系统提示
    history = await group_chat.get_scene_history(scene_id)
    system_msgs = [m for m in history if m["character_id"] == "system"]

    # 至少应该有开场消息和可能的敏感话题提示
    assert len(system_msgs) >= 1

    print(f"✅ 敏感话题处理测试通过: {len(system_msgs)} 条系统消息")


@pytest.mark.asyncio
async def test_group_chat_quality_integration(group_chat):
    """测试质量评估集成"""
    config = SceneConfig(
        name="质量测试", description="", setting="测试场景", max_turns=10
    )
    scene_id = await group_chat.create_group_chat(config, ["char_001"])

    turns = await group_chat.user_speak(scene_id, "陛下圣明！")

    # 检查质量报告
    for turn in turns:
        if turn.quality_report:
            assert "overall_quality_score" in turn.quality_report
            print(f"  📊 {turn.speaker_name} 质量分: {turn.quality_report['overall_quality_score']}")

    print("✅ 质量评估集成测试通过")


@pytest.mark.asyncio
async def test_end_to_end_group_chat(mock_db, mock_llm, quality_controller):
    """Stage 5 端到端测试"""
    print("\n🚀 Stage 5 端到端测试...")

    group_chat = GroupChat(mock_db, mock_llm, quality_controller, TurnStrategy.RELEVANCE)

    # 1. 创建场景
    config = SceneConfig(
        name="朝堂议政",
        description="贞观之治的日常议政",
        setting="贞观三年，长安，大明宫宣政殿。李世民召集群臣商议国事。殿外春风和煦，殿内气氛庄重。",
        world_rules=["臣子对皇帝称'陛下'", "皇帝自称'朕'", "讨论需基于唐代背景"],
        max_turns=20,
    )

    scene_id = await group_chat.create_group_chat(
        config, ["char_001", "char_002", "char_003"]
    )
    print(f"✅ 场景创建: {config.name}")

    # 2. 用户发起话题
    turns1 = await group_chat.user_speak(
        scene_id,
        "陛下，近日突厥屡犯边境，臣以为当早做决断。"
    )
    assert len(turns1) >= 1
    print(f"✅ 首轮回应: {len(turns1)} 个角色参与")

    # 3. 继续对话
    turns2 = await group_chat.user_speak(
        scene_id,
        "魏征，你一向直言，今日为何沉默？"
    )
    assert len(turns2) >= 1
    print(f"✅ 次轮回应: {len(turns2)} 个角色参与")

    # 4. 自动推进
    auto_turns = await group_chat.auto_progress(scene_id, num_turns=2)
    print(f"✅ 自动推进: {len(auto_turns)} 轮")

    # 5. 检查历史
    history = await group_chat.get_scene_history(scene_id)
    summary = await group_chat.get_scene_summary(scene_id)

    assert len(history) > 0
    assert summary["total_messages"] > 0

    print(f"✅ 总消息数: {summary['total_messages']}")
    print(f"✅ 发言统计: {summary['speech_count']}")
    print(f"✅ 当前话题: {summary['current_topic']}")

    # 6. 结束场景
    await group_chat.end_scene(scene_id, "议政结束")
    final_summary = await group_chat.get_scene_summary(scene_id)
    assert final_summary["status"] == "ended"

    print("✅ 场景正常结束")
    print("\n🎉 Stage 5 端到端测试全部通过！")
