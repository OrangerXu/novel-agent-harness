from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import tempfile
import os
import uuid

from src.api.schemas import (
    ParseRequest, ParseResponse,
    CharacterChatRequest, CharacterChatResponse,
    CharacterProfileResponse, HealthResponse,
    MacroAnalysisRequest, MacroAnalysisResponse,
    AgentGenerationRequest, AgentGenerationResponse,
    AgentChatRequest, AgentChatResponse,
    QualityEvaluateRequest, QualityEvaluateResponse,
    ConsistencyCheckRequest, ConsistencyCheckResponse,
    ABTestCreateRequest, ABTestResponse,
    GroupChatCreateRequest, GroupChatCreateResponse,
    GroupChatSpeakRequest, GroupChatResponse, GroupChatTurnResponse,
    GroupChatHistoryResponse, GroupChatAutoRequest, GroupChatListResponse,
)
from src.core.llm.openai_client import OpenAIClient
from src.core.stage1.document_parser import DocumentParser
from src.core.stage1.entity_extractor import EntityExtractor
from src.core.stage1.entity_resolver import EntityResolver
from src.core.stage2.macro_analyst import MacroAnalystHarness
from src.core.stage3.orchestrator import Orchestrator
from src.core.stage3.character_agent import CharacterAgent
from src.core.stage4.quality_controller import QualityController
from src.core.stage5.group_chat import GroupChat
from src.core.stage5.speaker_scheduler import TurnStrategy
from src.storage.neo4j_client import Neo4jClient


# 全局依赖
neo4j_client: Neo4jClient = None
llm_client: OpenAIClient = None
macro_analyst: MacroAnalystHarness = None
orchestrator: Orchestrator = None
quality_controller: QualityController = None
agent_cache: dict = {}  # character_id -> CharacterAgent
group_chat_engine: GroupChat = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global neo4j_client, llm_client, macro_analyst, orchestrator, quality_controller, group_chat_engine
    neo4j_client = Neo4jClient()
    llm_client = OpenAIClient()
    macro_analyst = MacroAnalystHarness(neo4j_client, llm_client)
    orchestrator = Orchestrator(max_concurrent=5)
    quality_controller = QualityController(neo4j_client, llm_client)
    group_chat_engine = GroupChat(neo4j_client, llm_client, quality_controller)

    # 初始化数据库 schema
    await neo4j_client.init_schema()

    yield

    await neo4j_client.close()


app = FastAPI(
    title="Novel Agent Harness API",
    version="0.1.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/pipeline/parse", response_model=ParseResponse)
async def parse_document(request: ParseRequest):
    """Stage 1: 解析文档并构建知识图谱"""
    try:
        parser = DocumentParser()
        text = await parser.parse(request.file_path, request.file_type)
        chunks = parser.chunk(text)

        extractor = EntityExtractor(llm_client)
        resolver = EntityResolver(neo4j_client, llm_client)

        all_characters = []
        all_relationships = []
        all_events = []
        all_participations = []

        for chunk in chunks[:10]:  # 限制前10块，避免过多API调用
            chars, rels, evts, parts = await extractor.extract(chunk)
            all_characters.extend(chars)
            all_relationships.extend(rels)
            all_events.extend(evts)
            all_participations.extend(parts)

        # 实体消歧
        merged_chars = await resolver.resolve(all_characters)

        # 写入 Neo4j
        for char in merged_chars:
            await neo4j_client.create_character(char)

        for rel in all_relationships:
            await neo4j_client.create_relationship(rel)

        for event in all_events:
            await neo4j_client.create_event(event)

        for part in all_participations:
            await neo4j_client.create_participation(part)

        return ParseResponse(
            job_id=f"job_{uuid.uuid4().hex[:8]}",
            status="completed",
            characters_extracted=len(merged_chars),
            relationships_extracted=len(all_relationships),
            events_extracted=len(all_events),
            message=f"成功解析文档，提取 {len(merged_chars)} 个角色"
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/pipeline/parse-upload")
async def parse_upload(file: UploadFile = File(...)):
    """上传文件并解析"""
    try:
        suffix = os.path.splitext(file.filename)[1]
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name

        request = ParseRequest(file_path=tmp_path, file_type=suffix or "auto")
        return await parse_document(request)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/characters/chat", response_model=CharacterChatResponse)
async def chat_with_character(request: CharacterChatRequest):
    """与角色 Agent 对话（简化版）"""
    try:
        profile = await neo4j_client.get_character(request.character_id)
        if not profile:
            raise HTTPException(status_code=404, detail="角色不存在")

        # 简化版：直接用 LLM 生成回复
        prompt = f"""
        你是{profile.get('name', '未知角色')}，正在与某人对话。

        你的设定：
        - 外貌：{profile.get('appearance', '未描述')}
        - 性格：{', '.join(profile.get('personalityKeywords', []))}
        - 势力：{profile.get('faction', '未知')}

        对方说：{request.message}

        请用符合角色性格的方式回复，保持第一人称。
        """

        response = await llm_client.generate(prompt, max_tokens=500, temperature=0.8)

        return CharacterChatResponse(
            character_id=request.character_id,
            character_name=profile.get('name', '未知'),
            response=response.strip(),
            execution_path=["直接生成"],
            memories_used=[]
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== Stage 2: 宏观分析接口 ==========

@app.post("/analysis/macro", response_model=MacroAnalysisResponse)
async def run_macro_analysis(request: MacroAnalysisRequest):
    """执行宏观分析"""
    try:
        report = await macro_analyst.analyze(top_k=request.top_k)
        data = macro_analyst.report_to_dict(report)
        return MacroAnalysisResponse(**data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/analysis/factions")
async def get_factions():
    """获取势力结构"""
    try:
        report = await macro_analyst.analyze(top_k=20)
        return {"factions": [f.__dict__ for f in report.factions]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/analysis/conflicts")
async def get_conflicts():
    """获取矛盾矩阵"""
    try:
        report = await macro_analyst.analyze(top_k=20)
        return {"conflicts": [c.__dict__ for c in report.conflict_matrix]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/analysis/rankings")
async def get_character_rankings():
    """获取角色排序"""
    try:
        report = await macro_analyst.analyze(top_k=50)
        return {
            "ranks": [
                {
                    "id": r.character_id,
                    "name": r.name,
                    "degree_centrality": r.degree_centrality,
                    "composite_score": r.composite_score,
                }
                for r in report.character_ranks[:30]
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== Stage 3: 角色工厂接口 ==========

@app.post("/agents/generate", response_model=AgentGenerationResponse)
async def generate_agents(request: AgentGenerationRequest):
    """批量生成角色 Agent"""
    try:
        async def generate_single(character_id: str):
            agent = CharacterAgent(character_id, neo4j_client, llm_client)
            await agent.initialize()
            agent_cache[character_id] = agent
            return {"character_id": character_id, "status": "success"}

        tasks = await orchestrator.schedule(request.character_ids, generate_single)

        return AgentGenerationResponse(
            tasks=[
                {
                    "character_id": t.character_id,
                    "status": t.status,
                    "error": t.error,
                }
                for t in tasks
            ],
            progress=orchestrator.get_progress(),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/agents/chat", response_model=AgentChatResponse)
async def agent_chat(request: AgentChatRequest):
    """与完整角色 Agent 对话（行为树 + 记忆 + 护栏）"""
    try:
        # 获取或创建 Agent
        agent = agent_cache.get(request.character_id)
        if not agent:
            agent = CharacterAgent(request.character_id, neo4j_client, llm_client)
            await agent.initialize()
            agent_cache[request.character_id] = agent

        # 执行对话
        result = await agent.respond(request.message, request.context)

        return AgentChatResponse(
            character_id=result["character_id"],
            character_name=result["character_name"],
            response=result["response"],
            thought=result.get("thought", ""),
            execution_path=result.get("execution_path", []),
            memories_used=result.get("memories_used", []),
            validation=result.get("validation", {}),
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/agents/{character_id}/profile")
async def get_agent_profile(character_id: str):
    """获取 Agent 完整 Profile"""
    try:
        agent = agent_cache.get(character_id)
        if not agent:
            agent = CharacterAgent(character_id, neo4j_client, llm_client)
            await agent.initialize()
            agent_cache[character_id] = agent

        profile = await agent.get_profile()
        return profile
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/characters/{character_id}/profile", response_model=CharacterProfileResponse)
async def get_character_profile(character_id: str):
    """获取角色完整 Profile"""
    profile = await neo4j_client.get_character(character_id)
    if not profile:
        raise HTTPException(status_code=404, detail="角色不存在")

    return CharacterProfileResponse(
        id=profile.get('id', character_id),
        name=profile.get('name', '未知'),
        aliases=profile.get('aliases', []),
        faction=profile.get('faction'),
        appearance=profile.get('appearance'),
        personality_keywords=profile.get('personalityKeywords', []),
        relations=profile.get('relations', []),
        events=profile.get('events', [])
    )


@app.get("/characters")
async def list_characters():
    """列出所有角色"""
    characters = await neo4j_client.get_all_characters()
    return {"characters": characters}


# ========== Stage 4: 质量评估接口 ==========

@app.post("/quality/evaluate", response_model=QualityEvaluateResponse)
async def evaluate_quality(request: QualityEvaluateRequest):
    """评估单轮对话质量"""
    try:
        character_data = await neo4j_client.get_character(request.character_id)
        if not character_data:
            raise HTTPException(status_code=404, detail="角色不存在")

        report = await quality_controller.evaluate_dialogue_turn(
            request.character_id,
            character_data,
            request.dialogue_history,
            request.response,
            request.context
        )

        data = quality_controller.report_to_dict(report)
        return QualityEvaluateResponse(**data)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/quality/consistency", response_model=ConsistencyCheckResponse)
async def check_consistency(request: ConsistencyCheckRequest):
    """执行一致性检查"""
    try:
        result = await quality_controller.consistency_checker.check_all(
            request.character_id,
            request.dialogue_history,
            request.context
        )

        return ConsistencyCheckResponse(
            character_id=request.character_id,
            passed=result["passed"],
            score=round(result["score"] * 100, 2),
            issues=[
                {
                    "type": i.issue_type,
                    "severity": i.severity,
                    "description": i.description,
                    "suggestion": i.suggestion,
                }
                for i in result["issues"]
            ],
            details=result["details"],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/quality/ab-test", response_model=ABTestResponse)
async def create_ab_test(request: ABTestCreateRequest):
    """创建并运行 A/B 测试"""
    try:
        async def mock_generator(config: dict, message: str, context: dict) -> str:
            """模拟回复生成器"""
            prompt = config.get("prompt_template", "你是角色，请回复：")
            prompt += f"\n用户：{message}\n回复："
            temp = config.get("temperature", 0.8)
            return await llm_client.generate(prompt, max_tokens=500, temperature=temp)

        result = await quality_controller.run_ab_test(
            request.name,
            request.character_id,
            request.variant_a,
            request.variant_b,
            request.scenarios,
            mock_generator
        )

        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])

        return ABTestResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/quality/ab-test/{test_id}")
async def get_ab_test_report(test_id: str):
    """获取 A/B 测试报告"""
    try:
        report = quality_controller.ab_test.get_test_report(test_id)
        return report
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/quality/ab-tests")
async def list_ab_tests():
    """列出所有 A/B 测试"""
    try:
        tests = quality_controller.ab_test.list_tests()
        return {"tests": tests}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ========== Stage 5: 多角色群聊接口 ==========

@app.post("/group-chat/create", response_model=GroupChatCreateResponse)
async def create_group_chat(request: GroupChatCreateRequest):
    """创建多角色群聊场景"""
    try:
        from src.core.stage5.scene_manager import SceneConfig

        strategy_map = {
            "round_robin": TurnStrategy.ROUND_ROBIN,
            "relevance": TurnStrategy.RELEVANCE,
            "dominance": TurnStrategy.DOMINANCE,
            "emotion": TurnStrategy.EMOTION,
            "random": TurnStrategy.RANDOM,
        }
        strategy = strategy_map.get(request.strategy, TurnStrategy.RELEVANCE)

        # 重新初始化群聊引擎以应用策略
        global group_chat_engine
        group_chat_engine = GroupChat(neo4j_client, llm_client, quality_controller, strategy)

        config = SceneConfig(
            name=request.name,
            description=request.description,
            setting=request.setting,
            world_rules=request.world_rules,
            max_turns=request.max_turns,
        )

        scene_id = await group_chat_engine.create_group_chat(config, request.character_ids)

        return GroupChatCreateResponse(
            scene_id=scene_id,
            name=request.name,
            setting=request.setting,
            participants=request.character_ids,
            status="active",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/group-chat/speak", response_model=GroupChatResponse)
async def group_chat_speak(request: GroupChatSpeakRequest):
    """用户发言，触发角色回应"""
    try:
        if not group_chat_engine:
            raise HTTPException(status_code=503, detail="群聊引擎未初始化")

        turns = await group_chat_engine.user_speak(
            request.scene_id,
            request.message,
            request.target_character
        )

        # 获取当前话题
        scene = group_chat_engine.scene_manager.scenes.get(request.scene_id)
        current_topic = group_chat_engine.topic_router.current_topic if hasattr(group_chat_engine, 'topic_router') else ""

        return GroupChatResponse(
            scene_id=request.scene_id,
            turns=[
                GroupChatTurnResponse(
                    turn_number=t.turn_number,
                    speaker_id=t.speaker_id,
                    speaker_name=t.speaker_name,
                    content=t.content,
                    thought=t.thought,
                    topic=t.topic_analysis.get("primary_topic", "") if t.topic_analysis else "",
                    is_sensitive=t.topic_analysis.get("is_sensitive", False) if t.topic_analysis else False,
                    quality_score=t.quality_report.get("overall_quality_score") if t.quality_report else None,
                    execution_path=t.execution_path,
                )
                for t in turns
            ],
            current_topic=current_topic,
            total_turns=scene["current_turn"] if scene else 0,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/group-chat/auto", response_model=GroupChatResponse)
async def group_chat_auto(request: GroupChatAutoRequest):
    """自动推进群聊"""
    try:
        if not group_chat_engine:
            raise HTTPException(status_code=503, detail="群聊引擎未初始化")

        turns = await group_chat_engine.auto_progress(request.scene_id, request.num_turns)

        scene = group_chat_engine.scene_manager.scenes.get(request.scene_id)
        current_topic = group_chat_engine.topic_router.current_topic if hasattr(group_chat_engine, 'topic_router') else ""

        return GroupChatResponse(
            scene_id=request.scene_id,
            turns=[
                GroupChatTurnResponse(
                    turn_number=t.turn_number,
                    speaker_id=t.speaker_id,
                    speaker_name=t.speaker_name,
                    content=t.content,
                    thought=t.thought,
                    topic=t.topic_analysis.get("primary_topic", "") if t.topic_analysis else "",
                    is_sensitive=t.topic_analysis.get("is_sensitive", False) if t.topic_analysis else False,
                    quality_score=None,
                    execution_path=t.execution_path,
                )
                for t in turns
            ],
            current_topic=current_topic,
            total_turns=scene["current_turn"] if scene else 0,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/group-chat/{scene_id}/history", response_model=GroupChatHistoryResponse)
async def get_group_chat_history(scene_id: str):
    """获取群聊历史"""
    try:
        if not group_chat_engine:
            raise HTTPException(status_code=503, detail="群聊引擎未初始化")

        history = await group_chat_engine.get_scene_history(scene_id)
        summary = await group_chat_engine.get_scene_summary(scene_id)

        return GroupChatHistoryResponse(
            scene_id=scene_id,
            messages=history,
            summary=summary,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/group-chat/{scene_id}/end")
async def end_group_chat(scene_id: str, reason: str = ""):
    """结束群聊场景"""
    try:
        if not group_chat_engine:
            raise HTTPException(status_code=503, detail="群聊引擎未初始化")

        await group_chat_engine.end_scene(scene_id, reason)
        return {"scene_id": scene_id, "status": "ended", "reason": reason}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/group-chats", response_model=GroupChatListResponse)
async def list_group_chats():
    """列出所有活跃群聊"""
    try:
        if not group_chat_engine:
            return GroupChatListResponse(scenes=[])

        scenes = group_chat_engine.scene_manager.list_active_scenes()
        return GroupChatListResponse(scenes=scenes)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        status="healthy",
        services=["api", "neo4j", "llm", "quality", "group_chat"]
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
