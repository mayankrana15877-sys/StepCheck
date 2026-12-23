"""Analytics module for StepCheck.

Computes class-level analytics from the database.
"""

from collections import Counter
from typing import Dict, List, Any
from sqlmodel import Session, select

from core.models import Assignment, Question, Submission, Answer, Step


def compute_class_analytics(
    session: Session,
    assignment: Assignment,
    submissions: List[Submission],
) -> Dict[str, Any]:
    """Compute analytics for the class.

    Returns dict with:
    - avg_score: Average total score across all students
    - fully_correct_pct: Percentage of questions fully correct
    - questions: Dict mapping question_id to per-question analytics
    - all_error_tags: Counter of all error tags across the class
    """
    analytics = {
        "avg_score": 0.0,
        "fully_correct_pct": 0.0,
        "questions": {},
        "all_error_tags": Counter(),
    }

    total_score = 0
    total_possible = 0
    fully_correct_count = 0
    total_questions = len(assignment.questions) * len(submissions)

    for question in assignment.questions:
        q_analytics = {
            "avg_marks": 0.0,
            "fully_correct_pct": 0.0,
            "awaiting_review": 0,
            "error_tags": Counter(),
            "first_wrong_steps": Counter(),
        }

        q_scores = []
        q_fully_correct = 0
        q_total = 0

        for sub in submissions:
            answer = next((a for a in sub.answers if a.question_id == question.id), None)
            if answer:
                q_total += 1
                q_scores.append(answer.score)
                total_score += answer.score
                total_possible += question.max_marks

                if answer.score == question.max_marks:
                    q_fully_correct += 1
                    fully_correct_count += 1

                if answer.needs_review:
                    q_analytics["awaiting_review"] += 1

                # Collect error tags from steps
                steps = session.exec(select(Step).where(Step.answer_id == answer.id)).all()
                found_wrong = False
                for step in steps:
                    if step.tag:
                        q_analytics["error_tags"][step.tag] += 1
                        analytics["all_error_tags"][step.tag] += 1

                    if step.verdict == "invalid" and not found_wrong:
                        q_analytics["first_wrong_steps"][step.raw_text] += 1
                        found_wrong = True

        if q_total > 0:
            q_analytics["avg_marks"] = sum(q_scores) / q_total
            q_analytics["fully_correct_pct"] = (q_fully_correct / q_total) * 100

        analytics["questions"][question.id] = q_analytics

    if len(submissions) > 0:
        analytics["avg_score"] = total_score / len(submissions)
    if total_questions > 0:
        analytics["fully_correct_pct"] = (fully_correct_count / total_questions) * 100

    return analytics


def compute_question_analytics(
    session: Session,
    question: Question,
    submissions: List[Submission],
) -> Dict[str, Any]:
    """Compute analytics for a single question."""
    from collections import Counter

    q_analytics = {
        "avg_marks": 0.0,
        "fully_correct_pct": 0.0,
        "awaiting_review": 0,
        "error_tags": Counter(),
        "first_wrong_steps": Counter(),
        "marks_distribution": Counter(),
    }

    q_scores = []
    q_fully_correct = 0
    q_total = 0

    for sub in submissions:
        answer = next((a for a in sub.answers if a.question_id == question.id), None)
        if answer:
            q_total += 1
            q_scores.append(answer.score)
            q_analytics["marks_distribution"][answer.score] += 1

            if answer.score == question.max_marks:
                q_fully_correct += 1

            if answer.needs_review:
                q_analytics["awaiting_review"] += 1

            steps = session.exec(select(Step).where(Step.answer_id == answer.id)).all()
            found_wrong = False
            for step in steps:
                if step.tag:
                    q_analytics["error_tags"][step.tag] += 1

                if step.verdict == "invalid" and not found_wrong:
                    q_analytics["first_wrong_steps"][step.raw_text] += 1
                    found_wrong = True

    if q_total > 0:
        q_analytics["avg_marks"] = sum(q_scores) / q_total
        q_analytics["fully_correct_pct"] = (q_fully_correct / q_total) * 100

    return q_analytics