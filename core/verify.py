import sys
import importlib.machinery
import sympy as sp
from typing import List, Optional, Tuple, Dict, Any
from dataclasses import dataclass
from enum import Enum
from concurrent.futures import ProcessPoolExecutor, TimeoutError as FuturesTimeoutError
import time
import json

from core.parse import parse_expression, parse_equation, ParseError
from core.schemas import StepVerdict, VerificationMethod, DomainRestriction


def _ensure_main_spec():
    """Ensure __main__ has a __spec__ to prevent worker re-execution on Windows spawn.

    When running under Streamlit, the ScriptRunner replaces sys.modules["__main__"]
    with a fresh ModuleType that has __file__ but no __spec__. On Windows with the
    default "spawn" start method, multiprocessing sees this __main__ and re-executes
    it in the worker, which crashes because the page code depends on Streamlit context.

    Setting __spec__ to None tells multiprocessing not to re-exec the main script.
    """
    main_mod = sys.modules.get("__main__")
    if main_mod is not None and not hasattr(main_mod, "__spec__"):
        main_mod.__spec__ = importlib.machinery.ModuleSpec("__main__", loader=None)


class VerificationResult:
    def __init__(
        self,
        verdict: StepVerdict,
        method: Optional[VerificationMethod] = None,
        domain_restrictions: List[DomainRestriction] = None,
        counterexample: Optional[str] = None,
        error: Optional[str] = None,
    ):
        self.verdict = verdict
        self.method = method
        self.domain_restrictions = domain_restrictions or []
        self.counterexample = counterexample
        self.error = error


def verify_step(
    prev_raw: str,
    next_raw: str,
    prev_kind: str,
    next_kind: str,
    variables: Dict[str, sp.Symbol] = None,
) -> VerificationResult:
    """
    Verify a step by comparing next line with previous line.
    Returns a VerificationResult with verdict, method, and any domain restrictions.
    """
    if variables is None:
        variables = {}

    try:
        if prev_kind == "expression" and next_kind == "expression":
            return _verify_expression(prev_raw, next_raw, variables)
        elif prev_kind == "equation" and next_kind == "equation":
            return _verify_equation(prev_raw, next_raw, variables)
        else:
            # Type mismatch - cannot verify
            return VerificationResult(
                verdict=StepVerdict.unverified,
                method=VerificationMethod.unsupported,
                error="Type mismatch between steps",
            )
    except ParseError as e:
        return VerificationResult(
            verdict=StepVerdict.unverified,
            method=VerificationMethod.parse_error,
            error=str(e),
        )
    except Exception as e:
        return VerificationResult(
            verdict=StepVerdict.unverified,
            method=VerificationMethod.unsupported,
            error=str(e),
        )


def _verify_expression(prev_raw: str, next_raw: str, variables: Dict[str, sp.Symbol]) -> VerificationResult:
    """Verify an expression step."""
    prev_parsed = parse_expression(prev_raw, variables)
    next_parsed = parse_expression(next_raw, {**prev_parsed.variables})

    prev_expr = prev_parsed.expr
    next_expr = next_parsed.expr

    # Check domain restrictions
    restrictions = _check_domain_restrictions(prev_expr, next_expr, prev_parsed.variables)

    # Try exact proof
    diff = sp.simplify(prev_expr - next_expr)
    if diff == 0:
        return VerificationResult(
            verdict=StepVerdict.valid,
            method=VerificationMethod.exact,
            domain_restrictions=restrictions,
        )

    # Try cancel (for rational expressions)
    try:
        diff_cancel = sp.cancel(prev_expr - next_expr)
        if diff_cancel == 0:
            return VerificationResult(
                verdict=StepVerdict.valid,
                method=VerificationMethod.exact,
                domain_restrictions=restrictions,
            )
    except Exception:
        pass

    # Try trigsimp
    try:
        diff_trig = sp.trigsimp(prev_expr - next_expr)
        if diff_trig == 0:
            return VerificationResult(
                verdict=StepVerdict.valid,
                method=VerificationMethod.exact,
                domain_restrictions=restrictions,
            )
    except Exception:
        pass

    # Look for counterexample
    counterexample = _find_counterexample(prev_expr, next_expr, prev_parsed.variables)
    if counterexample:
        return VerificationResult(
            verdict=StepVerdict.invalid,
            method=VerificationMethod.counterexample,
            domain_restrictions=restrictions,
            counterexample=counterexample,
        )

    # No proof, no counterexample
    return VerificationResult(
        verdict=StepVerdict.unverified,
        method=VerificationMethod.unsupported,
        domain_restrictions=restrictions,
    )


def _get_solution_set(eq_or_parts, variables: Dict[str, sp.Symbol]) -> sp.Set:
    """Get solution set from equation or 'or' parts."""
    if isinstance(eq_or_parts, tuple) and eq_or_parts[0] == 'or':
        # Handle 'or' equation: x=2 or x=3
        _, part1, part2 = eq_or_parts
        lhs1, rhs1 = part1
        lhs2, rhs2 = part2
        eq1 = sp.Eq(lhs1, rhs1)
        eq2 = sp.Eq(lhs2, rhs2)

        all_var_symbols = set()
        for expr in [lhs1, rhs1, lhs2, rhs2]:
            all_var_symbols.update(expr.free_symbols)
        all_var_names = [str(s) for s in all_var_symbols]
        for v in variables:
            if v not in all_var_names:
                all_var_names.append(v)

        if len(all_var_names) == 1:
            var = sp.symbols(all_var_names[0], real=True)
            sol1 = sp.solveset(eq1, var, domain=sp.S.Reals)
            sol2 = sp.solveset(eq2, var, domain=sp.S.Reals)
            return sol1.union(sol2)
        else:
            raise ValueError("Multiple variables in 'or' equation")
    else:
        # Regular equation
        lhs, rhs = eq_or_parts
        eq = sp.Eq(lhs, rhs)

        all_var_symbols = set()
        for expr in [lhs, rhs]:
            all_var_symbols.update(expr.free_symbols)
        all_var_names = [str(s) for s in all_var_symbols]
        for v in variables:
            if v not in all_var_names:
                all_var_names.append(v)

        if len(all_var_names) == 1:
            var = sp.symbols(all_var_names[0], real=True)
            return sp.solveset(eq, var, domain=sp.S.Reals)
        else:
            raise ValueError("Multiple variables in equation")


def _verify_equation(prev_raw: str, next_raw: str, variables: Dict[str, sp.Symbol]) -> VerificationResult:
    """Verify an equation step by comparing solution sets."""
    try:
        prev_parsed = parse_equation(prev_raw, variables)
        next_parsed = parse_equation(next_raw, {**variables})

        # Get solution sets
        try:
            prev_solutions = _get_solution_set(prev_parsed, variables)
            next_solutions = _get_solution_set(next_parsed, {**variables})
        except Exception:
            return VerificationResult(
                verdict=StepVerdict.unverified,
                method=VerificationMethod.unsupported,
                error="Could not compute solution sets",
            )

        # Check for unsupported result types
        if isinstance(prev_solutions, sp.ConditionSet) or isinstance(next_solutions, sp.ConditionSet):
            return VerificationResult(
                verdict=StepVerdict.unverified,
                method=VerificationMethod.unsupported,
                error="ConditionSet result",
            )

        # Compare solution sets
        if prev_solutions == next_solutions:
            return VerificationResult(
                verdict=StepVerdict.valid,
                method=VerificationMethod.exact,
            )

        # Check if next is missing solutions from prev (lost solution)
        try:
            diff = prev_solutions - next_solutions
            if diff != sp.EmptySet:
                # Check if the missing solutions are valid in the original equation
                return VerificationResult(
                    verdict=StepVerdict.invalid,
                    method=VerificationMethod.exact,
                    counterexample="lost_solution",
                )
        except Exception:
            pass

        # Check if next has extra solutions (possible extraneous)
        try:
            diff = next_solutions - prev_solutions
            if diff != sp.EmptySet:
                return VerificationResult(
                    verdict=StepVerdict.unverified,
                    method=VerificationMethod.unsupported,
                    counterexample="possible_extraneous_solution",
                )
        except Exception:
            pass

        # Mixed difference
        return VerificationResult(
            verdict=StepVerdict.invalid,
            method=VerificationMethod.exact,
        )

    except ParseError:
        return VerificationResult(
            verdict=StepVerdict.unverified,
            method=VerificationMethod.parse_error,
        )


def _check_domain_restrictions(
    prev_expr: sp.Expr,
    next_expr: sp.Expr,
    variables: Dict[str, sp.Symbol],
) -> List[DomainRestriction]:
    """Check for domain restrictions (denominators, log args, even roots)."""
    restrictions = []

    for var_name, var_sym in variables.items():
        # Check denominators in both expressions
        for expr in [prev_expr, next_expr]:
            denom = sp.fraction(expr)[1]
            if denom != 1 and var_sym in denom.free_symbols:
                # This variable is in a denominator - find what it cannot be
                # Solve denominator = 0 for the variable
                try:
                    denom_zeros = sp.solveset(sp.Eq(denom, 0), var_sym, domain=sp.S.Reals)
                    if denom_zeros != sp.EmptySet:
                        # Format the restriction
                        if isinstance(denom_zeros, sp.FiniteSet):
                            for zero in denom_zeros:
                                restrictions.append(DomainRestriction(
                                    variable=var_name,
                                    restriction=f"{var_name} != {zero}",
                                ))
                        else:
                            restrictions.append(DomainRestriction(
                                variable=var_name,
                                restriction=f"{var_name} != {denom_zeros}",
                            ))
                except Exception:
                    # Fallback: just say variable in denominator
                    restrictions.append(DomainRestriction(
                        variable=var_name,
                        restriction=f"{var_name} != 0 (denominator)",
                    ))

        # Check log arguments
        for expr in [prev_expr, next_expr]:
            for log_arg in expr.atoms(sp.log):
                if var_sym in log_arg.free_symbols:
                    restrictions.append(DomainRestriction(
                        variable=var_name,
                        restriction=f"{var_name} > 0 (log argument)",
                    ))

        # Check even roots (sqrt, etc.)
        for expr in [prev_expr, next_expr]:
            for root in expr.atoms(sp.sqrt):
                if var_sym in root.args[0].free_symbols:
                    restrictions.append(DomainRestriction(
                        variable=var_name,
                        restriction=f"{var_name} >= 0 (sqrt argument)",
                    ))

    # Deduplicate
    seen = set()
    unique = []
    for r in restrictions:
        key = (r.variable, r.restriction)
        if key not in seen:
            seen.add(key)
            unique.append(r)

    return unique


def _find_counterexample(
    prev_expr: sp.Expr,
    next_expr: sp.Expr,
    variables: Dict[str, sp.Symbol],
) -> Optional[str]:
    """Find a counterexample by evaluating at random points."""
    if not variables:
        return None

    var_list = list(variables.values())
    if len(var_list) > 3:
        return None  # Too many variables

    # Test points: include negative, zero, positive, fractions
    test_values = [
        -5, -2, -1, -0.5, 0, 0.5, 1, 2, 5,
        sp.Rational(1, 3), sp.Rational(2, 3),
        sp.Rational(-1, 3), sp.Rational(-2, 3),
    ]

    for vals in _cartesian_product(test_values, len(var_list)):
        subs_dict = dict(zip(var_list, vals))
        try:
            prev_val = prev_expr.subs(subs_dict).evalf()
            next_val = next_expr.subs(subs_dict).evalf()

            # Skip if either is undefined (infinity, nan, etc.)
            if not _is_finite(prev_val) or not _is_finite(next_val):
                continue

            # Check if they differ significantly
            if abs(prev_val - next_val) > 1e-10:
                # Format counterexample
                parts = [f"{v}={vals[i]}" for i, v in enumerate(var_list)]
                return ", ".join(parts)
        except Exception:
            continue

    return None


def _cartesian_product(values: list, n: int):
    """Generate cartesian product of values repeated n times."""
    if n == 1:
        for v in values:
            yield (v,)
    else:
        for v in values:
            for rest in _cartesian_product(values, n - 1):
                yield (v,) + rest


def _is_finite(val) -> bool:
    """Check if a SymPy value is finite."""
    try:
        return val.is_finite == True
    except Exception:
        return False


# Process pool for verification with timeout
_verification_pool = None
_pool_initialized = False


def get_verification_pool() -> ProcessPoolExecutor:
    global _verification_pool, _pool_initialized
    if _verification_pool is None:
        _ensure_main_spec()
        _verification_pool = ProcessPoolExecutor(max_workers=2)
        _pool_initialized = True
    return _verification_pool


def verify_with_timeout(
    prev_raw: str,
    next_raw: str,
    prev_kind: str,
    next_kind: str,
    variables: Dict[str, sp.Symbol] = None,
    timeout: float = 3.0,
) -> VerificationResult:
    """Verify a step with a timeout using a process pool."""
    pool = get_verification_pool()

    # Serialize variables for pickling
    var_dict = {k: str(v) for k, v in (variables or {}).items()}

    future = pool.submit(
        _verify_worker,
        prev_raw,
        next_raw,
        prev_kind,
        next_kind,
        var_dict,
    )

    try:
        result = future.result(timeout=timeout)
        return result
    except FuturesTimeoutError:
        return VerificationResult(
            verdict=StepVerdict.unverified,
            method=VerificationMethod.timeout,
            error="Verification timed out",
        )
    except Exception as e:
        return VerificationResult(
            verdict=StepVerdict.unverified,
            method=VerificationMethod.unsupported,
            error=str(e),
        )


def _verify_worker(
    prev_raw: str,
    next_raw: str,
    prev_kind: str,
    next_kind: str,
    var_dict: Dict[str, str],
) -> VerificationResult:
    """Worker function for process pool."""
    # Reconstruct variables
    variables = {k: sp.symbols(v, real=True) for k, v in var_dict.items()}
    return verify_step(prev_raw, next_raw, prev_kind, next_kind, variables)