from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any


class ParseRequest(BaseModel):
    file_path: str
    file_type: str = "auto"


class ParseResponse(BaseModel):
    job_id: str
    status: str
    characters_extracted: int = 0
    relationships_extracted: int = 0
    events_extracted: int = 0
    message: str = ""


class CharacterChatRequest(BaseModel):
    character_id: str
    message: str
    session_id: str = "default"


class CharacterChatResponse(BaseModel):
    character_id: str
    character_name: str
    response: str
    execution_path: List[str] = Field(default_factory=list)
    memories_used: List[str] = Field(default_factory=list)


class CharacterProfileResponse(BaseModel):
    id: str
    name: str
    aliases: List[str] = Field(default_factory=list)
    faction: Optional[str] = None
    appearance: Optional[str] = None
    personality_keywords: List[str] = Field(default_factory=list)
    relations: List[Dict[str, Any]] = Field(default_factory=list)
    events: List[Dict[str, Any]] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    services: List[str]


class MacroAnalysisRequest(BaseModel):
    top_k: int = Field(default=20, ge=5, le=100)


class MacroAnalysisResponse(BaseModel):
    factions: List[Dict[str, Any]] = Field(default_factory=list)
    conflict_matrix: List[Dict[str, Any]] = Field(default_factory=list)
    character_ranks: List[Dict[str, Any]] = Field(default_factory=list)
    top_k_characters: List[str] = Field(default_factory=list)
    world_rules: List[Dict[str, Any]] = Field(default_factory=list)
    narrative_arcs: List[Dict[str, Any]] = Field(default_factory=list)


class AgentGenerationRequest(BaseModel):
    character_ids: List[str]


class AgentGenerationResponse(BaseModel):
    tasks: List[Dict[str, Any]] = Field(default_factory=list)
    progress: Dict[str, Any] = Field(default_factory=dict)


class AgentChatRequest(BaseModel):
    character_id: str
    message: str
    context: Dict[str, Any] = Field(default_factory=dict)
    session_id: str = "default"


class AgentChatResponse(BaseModel):
    character_id: str
    character_name: str
    response: str
    thought: str = ""
    execution_path: List[str] = Field(default_factory=list)
    memories_used: List[Dict[str, Any]] = Field(default_factory=list)
    validation: Dict[str, Any] = Field(default_factory=dict)


class QualityEvaluateRequest(BaseModel):
    character_id: str
    response: str
    dialogue_history: List[Dict[str, Any]] = Field(default_factory=list)
    context: Dict[str, Any] = Field(default_factory=dict)


class QualityEvaluateResponse(BaseModel):
    character_id: str
    character_name: str
    overall_quality_score: float
    consistency_score: float
    dialogue_score: float
    passed: bool
    issues: List[Dict[str, Any]] = Field(default_factory=list)
    evaluation: Dict[str, Any] = Field(default_factory=dict)
    recommendations: List[str] = Field(default_factory=list)


class ConsistencyCheckRequest(BaseModel):
    character_id: str
    dialogue_history: List[Dict[str, Any]] = Field(default_factory=list)
    context: Dict[str, Any] = Field(default_factory=dict)


class ConsistencyCheckResponse(BaseModel):
    character_id: str
    passed: bool
    score: float
    issues: List[Dict[str, Any]] = Field(default_factory=list)
    details: Dict[str, Any] = Field(default_factory=dict)


class ABTestCreateRequest(BaseModel):
    name: str
    character_id: str
    variant_a: Dict[str, Any]
    variant_b: Dict[str, Any]
    scenarios: List[Dict[str, Any]]


class ABTestResponse(BaseModel):
    test_id: str
    name: str
    status: str
    winner: Optional[str] = None
    improvement_percent: float = 0.0
    statistical_significance: bool = False
    sample_size: int = 0
    variant_a: Dict[str, Any] = Field(default_factory=dict)
    variant_b: Dict[str, Any] = Field(default_factory=dict)
    dimension_comparison: Dict[str, Any] = Field(default_factory=dict)


class GroupChatCreateRequest(BaseModel):
    name: str
    description: str = ""
    setting: str
    character_ids: List[str]
    world_rules: List[str] = Field(default_factory=list)
    max_turns: int = 20
    strategy: str = "relevance"  # round_robin, relevance, dominance, emotion, random


class GroupChatCreateResponse(BaseModel):
    scene_id: str
    name: str
    setting: str
    participants: List[str]
    status: str


class GroupChatSpeakRequest(BaseModel):
    scene_id: str
    message: str
    target_character: Optional[str] = None


class GroupChatTurnResponse(BaseModel):
    turn_number: int
    speaker_id: str
    speaker_name: str
    content: str
    thought: str = ""
    topic: str = ""
    is_sensitive: bool = False
    quality_score: Optional[float] = None
    execution_path: List[str] = Field(default_factory=list)


class GroupChatResponse(BaseModel):
    scene_id: str
    turns: List[GroupChatTurnResponse] = Field(default_factory=list)
    current_topic: str = ""
    total_turns: int = 0


class GroupChatHistoryResponse(BaseModel):
    scene_id: str
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    summary: Dict[str, Any] = Field(default_factory=dict)


class GroupChatAutoRequest(BaseModel):
    scene_id: str
    num_turns: int = 1


class GroupChatListResponse(BaseModel):
    scenes: List[Dict[str, Any]] = Field(default_factory=list)
