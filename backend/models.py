"""Pydantic schemas: API request bodies + structured JSON the LLM must return."""
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# ----------------------------------------------------------------- API request bodies
class LoginIn(BaseModel):
    email: str
    password: str


class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=4)
    name: str = ""


class QuizGenIn(BaseModel):
    topic_ids: Optional[List[int]] = None
    per_topic: int = Field(default=3, ge=2, le=3)


class SubmitIn(BaseModel):
    answers: Dict[str, str] = {}


class PlanIn(BaseModel):
    days: int = Field(default=5, ge=1, le=60)
    hours_per_day: float = Field(default=2, ge=0.5, le=16)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)
    topic_id: Optional[int] = None
    history: List[dict] = []


# ----------------------------------------------------------------- LLM structured outputs
class TopicNode(BaseModel):
    name: str
    subtopics: List[str] = []


class TopicTree(BaseModel):
    topics: List[TopicNode]


class GeneratedQuestion(BaseModel):
    type: Literal["mcq", "short"]
    question: str
    options: List[str] = []
    correct_answer: str
    explanation: str = ""
    source: int = 1  # 1-based number of the context block the question came from


class GeneratedQuiz(BaseModel):
    questions: List[GeneratedQuestion]
