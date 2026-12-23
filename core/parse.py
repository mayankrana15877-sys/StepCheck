import ast
import sympy as sp
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

# Allowed functions and constants
ALLOWED_FUNCTIONS = {
    'sqrt', 'sin', 'cos', 'tan', 'exp', 'log', 'Abs'
}

ALLOWED_CONSTANTS = {
    'pi': sp.pi,
    'E': sp.E,
}

MAX_LENGTH = 200
MAX_DEPTH = 20
MAX_EXPONENT = 20


class ParseError(Exception):
    pass


@dataclass
class ParsedExpr:
    expr: sp.Expr
    variables: Dict[str, sp.Symbol]


def parse_expression(text: str, variables: Dict[str, sp.Symbol] = None) -> ParsedExpr:
    """Parse a math expression string into a SymPy expression using AST."""
    if variables is None:
        variables = {}

    text = text.strip()
    if len(text) > MAX_LENGTH:
        raise ParseError(f"Expression too long (max {MAX_LENGTH} chars)")

    try:
        tree = ast.parse(text, mode='eval')
    except SyntaxError as e:
        raise ParseError(f"Syntax error: {e}")

    # Check depth
    if _get_depth(tree) > MAX_DEPTH:
        raise ParseError(f"Expression too deep (max {MAX_DEPTH})")

    # Build SymPy expression
    builder = _SymPyBuilder(variables)
    expr = builder.visit(tree.body)

    # Collect all variables used
    used_vars = builder.used_variables
    all_vars = {**variables}
    for v in used_vars:
        if v not in all_vars:
            all_vars[v] = sp.symbols(v, real=True)

    return ParsedExpr(expr=expr, variables=all_vars)


def parse_equation(text: str, variables: Dict[str, sp.Symbol] = None) -> tuple:
    """Parse an equation like '2*x+3=10' or 'x=2 or x=3' into (lhs_expr, rhs_expr)."""
    text = text.strip()

    # Handle "or" equations like "x=2 or x=3"
    if ' or ' in text:
        # Parse each side of the "or" and return a union equation
        parts = [p.strip() for p in text.split(' or ')]
        if len(parts) != 2:
            raise ParseError("Only binary 'or' supported")

        # Parse both equations
        lhs1, rhs1 = parse_equation(parts[0], variables)
        lhs2, rhs2 = parse_equation(parts[1], {**variables, **{str(s): s for s in lhs1.free_symbols | rhs1.free_symbols}})

        # Return as a special form - we'll handle this in verification
        # For now, return a tuple indicating it's an "or" equation
        return ('or', (lhs1, rhs1), (lhs2, rhs2))

    if '=' not in text:
        raise ParseError("Not an equation (no = found)")

    parts = text.split('=')
    if len(parts) != 2:
        raise ParseError("Multiple = signs not supported")

    lhs = parse_expression(parts[0].strip(), variables)
    rhs = parse_expression(parts[1].strip(), {**lhs.variables})

    return lhs.expr, rhs.expr


class _SymPyBuilder(ast.NodeVisitor):
    def __init__(self, variables: Dict[str, sp.Symbol]):
        self.variables = variables
        self.used_variables = set()

    def visit(self, node):
        if isinstance(node, ast.Constant):
            return self._visit_constant(node)
        elif isinstance(node, ast.Name):
            return self._visit_name(node)
        elif isinstance(node, ast.BinOp):
            return self._visit_binop(node)
        elif isinstance(node, ast.UnaryOp):
            return self._visit_unaryop(node)
        elif isinstance(node, ast.Call):
            return self._visit_call(node)
        elif isinstance(node, ast.Expr):
            return self.visit(node.value)
        else:
            raise ParseError(f"Unsupported AST node: {type(node).__name__}")

    def _visit_constant(self, node: ast.Constant):
        value = node.value
        if isinstance(value, (int, float)):
            # Convert to Rational for exact arithmetic
            if isinstance(value, float):
                return sp.Rational(str(value))
            return sp.Integer(value)
        raise ParseError(f"Unsupported constant type: {type(value)}")

    def _visit_name(self, node: ast.Name):
        name = node.id
        if name in ALLOWED_CONSTANTS:
            return ALLOWED_CONSTANTS[name]
        if name in self.variables:
            self.used_variables.add(name)
            return self.variables[name]
        # New variable - will be created as real symbol
        self.used_variables.add(name)
        return sp.symbols(name, real=True)

    def _visit_binop(self, node: ast.BinOp):
        left = self.visit(node.left)
        right = self.visit(node.right)

        if isinstance(node.op, ast.Add):
            return left + right
        elif isinstance(node.op, ast.Sub):
            return left - right
        elif isinstance(node.op, ast.Mult):
            return left * right
        elif isinstance(node.op, ast.Div):
            return left / right
        elif isinstance(node.op, ast.Pow):
            # Check exponent limit - evaluate if it's a constant expression
            exponent_val = self._eval_constant(node.right)
            if exponent_val is not None and abs(exponent_val) > MAX_EXPONENT:
                raise ParseError(f"Exponent too large (max {MAX_EXPONENT})")
            return left ** right
        else:
            raise ParseError(f"Unsupported binary operator: {type(node.op).__name__}")

    def _eval_constant(self, node: ast.AST):
        """Evaluate a node if it's a constant expression (no variables)."""
        if isinstance(node, ast.Constant):
            return node.value
        elif isinstance(node, ast.BinOp):
            left = self._eval_constant(node.left)
            right = self._eval_constant(node.right)
            if left is not None and right is not None:
                if isinstance(node.op, ast.Add):
                    return left + right
                elif isinstance(node.op, ast.Sub):
                    return left - right
                elif isinstance(node.op, ast.Mult):
                    return left * right
                elif isinstance(node.op, ast.Div):
                    return left / right
                elif isinstance(node.op, ast.Pow):
                    return left ** right
        elif isinstance(node, ast.UnaryOp):
            operand = self._eval_constant(node.operand)
            if operand is not None:
                if isinstance(node.op, ast.USub):
                    return -operand
                elif isinstance(node.op, ast.UAdd):
                    return operand
        return None

    def _visit_unaryop(self, node: ast.UnaryOp):
        operand = self.visit(node.operand)
        if isinstance(node.op, ast.USub):
            return -operand
        elif isinstance(node.op, ast.UAdd):
            return operand
        else:
            raise ParseError(f"Unsupported unary operator: {type(node.op).__name__}")

    def _visit_call(self, node: ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ParseError("Only direct function calls allowed")

        func_name = node.func.id
        if func_name not in ALLOWED_FUNCTIONS:
            raise ParseError(f"Function '{func_name}' not allowed")

        if len(node.args) != 1:
            raise ParseError(f"Function '{func_name}' takes exactly 1 argument")

        arg = self.visit(node.args[0])

        if func_name == 'sqrt':
            return sp.sqrt(arg)
        elif func_name == 'sin':
            return sp.sin(arg)
        elif func_name == 'cos':
            return sp.cos(arg)
        elif func_name == 'tan':
            return sp.tan(arg)
        elif func_name == 'exp':
            return sp.exp(arg)
        elif func_name == 'log':
            return sp.log(arg)
        elif func_name == 'Abs':
            return sp.Abs(arg)

    def _get_depth(self, node: ast.AST, depth: int = 0) -> int:
        if not hasattr(node, '_fields'):
            return depth
        max_d = depth
        for field, value in ast.iter_fields(node):
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        max_d = max(max_d, self._get_depth(item, depth + 1))
            elif isinstance(value, ast.AST):
                max_d = max(max_d, self._get_depth(value, depth + 1))
        return max_d


def _get_depth(node: ast.AST, depth: int = 0) -> int:
    if not hasattr(node, '_fields'):
        return depth
    max_d = depth
    for field, value in ast.iter_fields(node):
        if isinstance(value, list):
            for item in value:
                if isinstance(item, ast.AST):
                    max_d = max(max_d, _get_depth(item, depth + 1))
        elif isinstance(value, ast.AST):
            max_d = max(max_d, _get_depth(value, depth + 1))
    return max_d


def serialize_parsed(expr: sp.Expr, variables: Dict[str, sp.Symbol]) -> str:
    """Serialize a parsed expression for storage."""
    return str(expr)


def deserialize_parsed(text: str, variables: Dict[str, sp.Symbol]) -> sp.Expr:
    """Deserialize a stored expression string back to SymPy."""
    # This is safe because we only store our own output
    return parse_expression(text, variables).expr