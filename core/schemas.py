from pydantic import BaseModel, Field
from typing import List, Optional, Union
from enum import Enum


class StepKind(str, Enum):
    equation = "equation"
    expression = "expression"


class Equation(BaseModel):
    lhs: str
    rhs: str


class TranscribedStep(BaseModel):
    raw_text: str
    kind: StepKind
    equations: List[Equation] = Field(default_factory=list)
    expr: Optional[str] = None
    confidence: str = "high"  # high, low


class TranscribedAnswer(BaseModel):
    question_number: str
    steps: List[TranscribedStep]


class TranscriptionResponse(BaseModel):
    answers: List[TranscribedAnswer]


class StepVerdict(str, Enum):
    valid = "valid"
    invalid = "invalid"
    unverified = "unverified"


class ErrorTag(str, Enum):
    sign_error = "sign_error"
    distribution_error = "distribution_error"
    fraction_error = "fraction_error"
    transposition_error = "transposition_error"
    arithmetic_error = "arithmetic_error"
    exponent_error = "exponent_error"
    lost_solution = "lost_solution"
    derivative_rule_error = "derivative_rule_error"
    other = "other"


class VerificationMethod(str, Enum):
    exact = "exact"
    counterexample = "counterexample"
    timeout = "timeout"
    parse_error = "parse_error"
    unsupported = "unsupported"


class DomainRestriction(BaseModel):
    variable: str
    restriction: str  # e.g., "x != 1"


class StepResult(BaseModel):
    index: int
    raw_text: str
    parsed: Optional[str] = None
    confidence: str
    verdict: StepVerdict
    method: Optional[VerificationMethod] = None
    domain_restrictions: List[DomainRestriction] = Field(default_factory=list)
    tag: Optional[ErrorTag] = None
    explanation: Optional[str] = None
    counterexample: Optional[str] = None
    correction: Optional[str] = None


class ScoreResult(BaseModel):
    score: int
    auto_score: int
    needs_review: bool
    is_provisional: bool
    milestones_reached: List[int] = Field(default_factory=list)
    final_answer_correct: Optional[bool] = None


class ExplanationRequest(BaseModel):
    question_type: str
    given: str
    variable: str
    previous_line: str
    wrong_line: str
    verdict: StepVerdict
    counterexample: Optional[str] = None


class ExplanationResponse(BaseModel):
    tag: ErrorTag
    explanation: str
    correction: str


class DoubtRequest(BaseModel):
    question_type: str
    given: str
    variable: str
    student_steps: List[StepResult]
    step_index: int
    question: str


class DoubtResponse(BaseModel):
    response: str