from sqlmodel import SQLModel, Field, Relationship
from typing import Optional, List
from datetime import datetime, timezone
import json


class Assignment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    teacher_passcode: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    questions: List["Question"] = Relationship(
        back_populates="assignment", sa_relationship_kwargs={"lazy": "selectin"}
    )
    submissions: List["Submission"] = Relationship(
        back_populates="assignment", sa_relationship_kwargs={"lazy": "selectin"}
    )


class Question(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    assignment_id: int = Field(foreign_key="assignment.id")
    number: str
    type: str  # "simplify", "solve", "differentiate"
    given: str
    variable: str
    max_marks: int
    answer_marks: int
    error_penalty: int = 1
    penalty: int = 1  # alias for error_penalty
    milestones: str = Field(default="[]")  # JSON: [{"expression": "...", "marks": ...}]
    expected_answer: str = ""

    assignment: Optional["Assignment"] = Relationship(back_populates="questions")
    answers: List["Answer"] = Relationship(
        back_populates="question", sa_relationship_kwargs={"lazy": "selectin"}
    )


class Submission(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    assignment_id: int = Field(foreign_key="assignment.id")
    roll_no: str
    student_token: str = Field(index=True, unique=True)
    status: str = "uploaded"  # uploaded, transcribing, checked, released, failed
    image_paths: str = Field(default="[]")  # JSON list of paths
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    assignment: Optional["Assignment"] = Relationship(back_populates="submissions")
    answers: List["Answer"] = Relationship(
        back_populates="submission", sa_relationship_kwargs={"lazy": "selectin"}
    )


class Answer(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    submission_id: int = Field(foreign_key="submission.id")
    question_id: int = Field(foreign_key="question.id")
    score: int = 0
    auto_score: int = 0
    provisional: bool = False
    needs_review: bool = False
    override_note: Optional[str] = None

    submission: Optional["Submission"] = Relationship(back_populates="answers")
    question: Optional["Question"] = Relationship(back_populates="answers")
    steps: List["Step"] = Relationship(
        back_populates="answer", sa_relationship_kwargs={"lazy": "selectin"}
    )


class Step(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    answer_id: int = Field(foreign_key="answer.id")
    index: int
    raw_text: str
    parsed: str = Field(default="{}")  # JSON: parsed SymPy representation
    confidence: str = "high"  # high, low
    verdict: str = "unverified"  # valid, invalid, unverified
    method: Optional[str] = None  # exact, counterexample, etc.
    tag: Optional[str] = None  # sign_error, distribution_error, etc.
    explanation: Optional[str] = None
    counterexample: Optional[str] = None
    correction: Optional[str] = None  # JSON: corrected line

    answer: Optional["Answer"] = Relationship(back_populates="steps")
    messages: List["Message"] = Relationship(
        back_populates="step", sa_relationship_kwargs={"lazy": "selectin"}
    )


class Message(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    step_id: int = Field(foreign_key="step.id")
    role: str  # "user", "assistant"
    text: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    step: Optional["Step"] = Relationship(back_populates="messages")


def get_milestones(question: Question) -> list:
    return json.loads(question.milestones)


def set_milestones(question: Question, milestones: list) -> None:
    question.milestones = json.dumps(milestones)


def get_image_paths(submission: Submission) -> list:
    return json.loads(submission.image_paths)


def set_image_paths(submission: Submission, paths: list) -> None:
    submission.image_paths = json.dumps(paths)