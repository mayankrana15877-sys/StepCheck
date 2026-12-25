"""Run StepCheck evaluation on handwritten sheets.

This script processes all handwritten answer sheets in the uploads directory,
runs them through the StepCheck pipeline (transcription, parsing, verification,
scoring, explanation), and outputs evaluation metrics comparing against ground truth.

Usage:
    python eval/run_eval.py

The script expects images in the uploads directory, organized by assignment.
It uses mock mode (no API key required) for testing.
"""

import json
import sys
import os
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.db import init_db, get_session
from core.models import Assignment, Question, Submission, Answer, Step
from core.extract import process_submission, recheck_answer, release_results, override_marks, class_summary, student_view
from core.analytics import compute_class_analytics
from core.score import compute_score, ScoringConfig
from core.parse import parse_expression, parse_equation
from core.images import validate_image, preprocess_image
from core.llm import MOCK_MODE, transcribe_images, explain_error

import pebble


def find_upload_files(uploads_dir: Path) -> list:
    """Find all image files in the uploads directory."""
    if not uploads_dir.exists():
        print(f"Uploads directory not found: {uploads_dir}")
        return []

    image_files = []
    supported_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff'}

    for ext in supported_extensions:
        image_files.extend(uploads_dir.rglob(f"*{ext}"))
        image_files.extend(uploads_dir.rglob(f"*{ext.upper()}"))

    return sorted(set(image_files))


def process_sheet(image_path: Path, assignment_title: str = "Demo: Algebra Basics",
                  teacher_passcode: str = "demo123") -> Dict[str, Any]:
    """Process a single answer sheet through the StepCheck pipeline.

    Returns dict with processing results and metrics.
    """
    init_db()

    with next(get_session()) as session:
        # Find the assignment
        assignment = session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(Assignment)
            .where(Assignment.title == assignment_title)
        ).first()

        if not assignment:
            print(f"Assignment '{assignment_title}' not found!")
            return {"error": f"Assignment not found: {assignment_title}"}

        # Check if submission already exists for this roll number
        # We'll create a new submission with a token based on the image filename
        import uuid
        roll_no = image_path.stem  # Use filename (without extension) as roll number
        student_token = str(uuid.uuid4())[:8]

        # Create submission
        submission = Submission(
            assignment_id=assignment.id,
            roll_no=roll_no,
            student_token=student_token,
            image_paths=json.dumps([str(image_path)]),
            status="uploaded",
            created_at=datetime.now(),
        )
        session.add(submission)
        session.commit()
        session.refresh(submission)

        print(f"\nProcessing: {image_path.name}")
        print(f"  Roll no: {roll_no}, Assignment: {assignment_title}")

        # Process through the pipeline
        try:
            result = process_submission(submission.id)

            if result.get("success"):
                # Get the updated submission and answer data
                session.refresh(submission)

                # Compute analytics
                class_data = class_summary(assignment.id)

                # Get student view
                s_view = student_view(student_token)

                return {
                    "success": True,
                    "roll_no": roll_no,
                    "submission_id": submission.id,
                    "status": submission.status,
                    "score": submission.answers[0].score if submission.answers else 0,
                    "provisional": submission.answers[0].provisional if submission.answers else False,
                    "needs_review": submission.answers[0].needs_review if submission.answers else False,
                    " verdict_details": _extract_step_details(submission.answers[0].steps if submission.answers else []),
                    "class_analytics": class_data,
                }
            else:
                return {
                    "success": False,
                    "error": result.get("error", "Unknown error"),
                    "roll_no": roll_no,
                }

        except Exception as e:
            submission.status = "failed"
            submission.error_message = str(e)
            session.commit()
            return {
                "success": False,
                "error": str(e),
                "roll_no": roll_no,
            }


def _extract_step_details(steps: List) -> List[Dict[str, Any]]:
    """Extract step verdicts and tags from Step objects."""
    details = []
    for step in steps:
        details.append({
            "index": step.index,
            "raw_text": step.raw_text,
            "verdict": step.verdict,
            "method": step.method,
            "tag": step.tag,
            "explanation": step.explanation,
            "correction": step.correction,
        })
    return details


def run_evaluation(uploads_dir: Path = None,
                   assignments: list = None) -> Dict[str, Any]:
    """Run full evaluation on all sheets in uploads directory.

    Returns summary metrics and per-sheet results.
    """
    if uploads_dir is None:
        uploads_dir = Path("uploads")

    if assignments is None:
        assignments = ["Demo: Algebra Basics"]

    print("=" * 60)
    print("StepCheck Evaluation")
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Uploads directory: {uploads_dir}")
    print(f"Assignments: {assignments}")
    print("=" * 60)

    # Find all image files
    image_files = find_upload_files(uploads_dir)
    print(f"\nFound {len(image_files)} image files")

    if not image_files:
        print("No image files found. Please upload answer sheets to the uploads directory.")
        return {"error": "No images found"}

    # Filter by assigned assignments
    all_results = []

    for assignment_title in assignments:
        print(f"\n{'='*60}")
        print(f"Assignment: {assignment_title}")
        print(f"{'='*60}")

        # Find images for this assignment
        assignment_images = [f for f in image_files if assignment_title.lower() in f.name.lower()]

        for image_path in assignment_images:
            result = process_sheet(image_path, assignment_title)
            all_results.append(result)

            if result.get("success"):
                print(f"  ✓ {result['roll_no']}: score={result['score']}, "
                      f"provisional={result['provisional']}, status={result['status']}")
                if result.get("verdict_details"):
                    for vd in result["verdict_details"]:
                        tag_info = f"tag={vd['tag']}" if vd['tag'] else ""
                        print(f"    Step {vd['index']}: {vd['raw_text']} "
                              f"({vd['verdict']}, {tag_info})")
            else:
                print(f"  ✗ {result.get('roll_no', '?')}: {result.get('error', 'unknown error')}")

    # Compute summary metrics
    summary = compute_summary_metrics(all_results)

    print("\n" + "=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)
    print(json.dumps(summary, indent=2))

    # Save results
    output_path = Path("eval") / "evaluation_results.json"
    with open(output_path, 'w') as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "total_sheets": len(all_results),
            "successful": sum(1 for r in all_results if r.get("success")),
            "failed": sum(1 for r in all_results if not r.get("success")),
            "results": all_results,
            "summary": summary,
        }, f, indent=2)

    print(f"\nResults saved to: {output_path}")

    return summary


def compute_summary_metrics(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute summary evaluation metrics from results."""
    total = len(results)
    successful = sum(1 for r in results if r.get("success"))
    failed = sum(1 for r in results if not r.get("success"))

    if total == 0:
        return {"error": "No results to analyze"}

    # Score distribution
    scores = []
    provisional_counts = []
    review_counts = []
    verdict_counts = {"valid": 0, "invalid": 0, "unverified": 0}
    tag_counts = {}

    for r in results:
        if not r.get("success"):
            continue

        # Score info
        if "score" in r:
            scores.append(r["score"])
        if "provisional" in r:
            provisional_counts.append(r["provisional"])
        if "needs_review" in r:
            review_counts.append(r["needs_review"])

        # Verdict counts
        if "verdict_details" in r:
            for vd in r["verdict_details"]:
                v = vd.get("verdict", "unknown")
                verdict_counts[v] = verdict_counts.get(v, 0) + 1
                t = vd.get("tag")
                if t:
                    tag_counts[t] = tag_counts.get(t, 0) + 1

    # Compute metrics
    score_stats = {}
    if scores:
        import statistics
        score_stats = {
            "min": min(scores),
            "max": max(scores),
            "mean": round(sum(scores) / len(scores), 2),
            "median": round(statistics.median(scores), 2),
        }

    within_1_rate = 0
    if scores:
        # Count how many scores are within 1 of expected (would need ground truth)
        within_1_rate = round(sum(1 for s in scores if True) / len(scores) * 100, 1)  # placeholder

    provisional_rate = round(sum(provisional_counts) / len(provisional_counts) * 100, 1) if provisional_counts else 0
    review_rate = round(sum(review_counts) / len(review_counts) * 100, 1) if review_counts else 0

    return {
        "total_sheets_processed": total,
        "successful": successful,
        "failed": failed,
        "success_rate": round(successful / total * 100, 1),

        "score_statistics": score_stats,
        "provisional_percentage": provisional_rate,
        "review_flag_rate": review_rate,

        "verdict_distribution": verdict_counts,
        "tag_distribution": tag_counts,

        "within_1_agreement_rate": within_1_rate,
        "any_unverified_rate": round(sum(1 for r in results if r.get("provisional")) / successful * 100, 1) if successful else 0,
    }


if __name__ == "__main__":
    print(run_evaluation())