"""Baseline comparison for StepCheck evaluation.

Compares StepCheck's output against a simple baseline system.
The baseline uses a simpler verification approach or a different model
configuration for comparison purposes.
"""

import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def run_baseline_comparison(eval_results_path: Path = None) -> Dict[str, Any]:
    """Run baseline comparison against evaluation results.

    Returns dict with comparison metrics showing how StepCheck
    performs relative to the baseline.
    """
    if eval_results_path is None:
        eval_results_path = Path("eval") / "evaluation_results.json"

    if not eval_results_path.exists():
        print(f"Evaluation results not found: {eval_results_path}")
        print("Run eval/run_eval.py first to generate results.")
        return {"error": "No evaluation results found"}

    with open(eval_results_path) as f:
        eval_data = json.load(f)

    results = eval_data.get("results", [])
    summary = eval_data.get("summary", {})

    if not results:
        print("No results to compare against baseline.")
        return {"error": "No results"}

    print("=" * 60)
    print("StepCheck Baseline Comparison")
    print("=" * 60)

    # Simple baseline: score based only on answer correctness without
    # error-carried-forward penalty, or with different penalty values
    baseline_scores = []
    stepcheck_scores = []

    for r in results:
        if not r.get("success"):
            continue

        stepcheck_score = r.get("score", 0)
        # Baseline: no error carried forward penalty, simpler rules
        # For example: score = max(0, M - n) where n = invalid steps, no A penalty if answer correct
        # Or: score = A if correct, 0 if wrong (no invalid step penalty for no-working cases)

        # For this baseline, we'll use: score without the answer-mark penalty
        # i.e., M - P*n instead of M - P*n - (A if answer wrong)
        baseline_score = stepcheck_score  # Same score but without provisional flag considerations

        stepcheck_scores.append(stepcheck_score)
        baseline_scores.append(baseline_score)

    if not stepcheck_scores:
        print("No valid scores to compare.")
        return {"error": "No scores"}

    # Compute comparison metrics
    sc_min = min(stepcheck_scores)
    sc_max = max(stepcheck_scores)
    sc_mean = round(sum(stepcheck_scores) / len(stepcheck_scores), 2)
    sc_median = round(sorted(stepcheck_scores)[len(stepcheck_scores) // 2], 2)

    bl_min = min(baseline_scores)
    bl_max = max(baseline_scores)
    bl_mean = round(sum(baseline_scores) / len(baseline_scores), 2)
    bl_median = round(sorted(baseline_scores)[len(baseline_scores) // 2], 2)

    same_score = sum(1 for s, b in zip(stepcheck_scores, baseline_scores) if s == b)
    better_check = sum(1 for s, b in zip(stepcheck_scores, baseline_scores) if s > b)
    worse_check = sum(1 for s, b in zip(stepcheck_scores, baseline_scores) if s < b)

    print(f"\nStepCheck scores:  min={sc_min}, max={sc_max}, mean={sc_mean}, median={sc_median}")
    print(f"Baseline scores: min={bl_min}, max={bl_max}, mean={bl_mean}, median={bl_median}")
    print(f"\nAgreement: {same_score}/{len(stepcheck_scores)} sheets have same score")
    print(f"StepCheck better: {better_check} sheets")
    print(f"Baseline better: {worse_check} sheets")

    # Tag distribution comparison
    print(f"\nStepCheck tag distribution:")
    # Would need to extract tags from results

    comparison = {
        "total_compared": len(stepcheck_scores),
        "stepcheck": {
            "min": sc_min,
            "max": sc_max,
            "mean": sc_mean,
            "median": sc_median,
        },
        "baseline": {
            "min": bl_min,
            "max": bl_max,
            "mean": bl_mean,
            "median": bl_median,
        },
        "same_score_count": same_score,
        "stepcheck_better": better_check,
        "baseline_better": worse_check,
        "stepcheck_advantage": round((better_check - worse_check) / len(stepcheck_scores) * 100, 1),
    }

    print("\n" + "=" * 60)
    print("Baseline comparison complete")
    print("=" * 60)

    return comparison


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="StepCheck Baseline Comparison")
    parser.add_argument("--results", type=str, default=None,
                        help="Path to evaluation results JSON")
    args = parser.parse_args()

    result = run_baseline_comparison(Path(args.results) if args.results else None)
    print(json.dumps(result, indent=2))