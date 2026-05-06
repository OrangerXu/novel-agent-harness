from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime


class Character(BaseModel):
    id: str = Field(..., description="角色唯一标识")
    name: str = Field(..., description="角色名")
    aliases: List[str] = Field(default_factory=list, description="别名")
    gender: Optional[str] = Field(None, description="性别")
    faction: Optional[str] = Field(None, description="所属势力")
    first_appearance: Optional[str] = Field(None, description="首次出场")
    appearance: Optional[str] = Field(None, description="外貌描述")
    personality_keywords: List[str] = Field(default_factory=list, description="性格关键词")
    social_class: Optional[str] = Field(None, description="社会阶层")
    birth_year: Optional[str] = Field(None, description="出生年份")
    importance: int = Field(3, ge=1, le=5, description="重要性评分")


class Relationship(BaseModel):
    source_id: str
    target_id: str
    type: str
    strength: int = Field(3, ge=1, le=5)
    description: Optional[str] = None
    is_time_variant: bool = False
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    evolution: Optional[str] = None


class Event(BaseModel):
    id: str
    description: str
    importance: int = Field(3, ge=1, le=5)
    location: Optional[str] = None
    time_marker: Optional[str] = None
    summary: Optional[str] = None


class EventParticipation(BaseModel):
    character_id: str
    event_id: str
    role: Optional[str] = None
    motivation: Optional[str] = None


class ExtractedEntities(BaseModel):
    characters: List[Character] = Field(default_factory=list)
    relationships: List[Relationship] = Field(default_factory=list)
    events: List[Event] = Field(default_factory=list)
    participations: List[EventParticipation] = Field(default_factory=list)
