"""Safe engineering expression calculator with independent numeric cross-checks.

This evaluates arithmetic expressions only. It is not a substitute for dimensional
analysis, engineering judgement, standards, or validated simulation software.
"""
import ast
import math
from decimal import Decimal, localcontext

_ALLOWED = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "log": math.log, "log10": math.log10, "exp": math.exp,
    "abs": abs, "min": min, "max": max, "pi": math.pi, "e": math.e,
}
_BIN = {ast.Add: lambda a,b:a+b, ast.Sub:lambda a,b:a-b,
        ast.Mult:lambda a,b:a*b, ast.Div:lambda a,b:a/b,
        ast.Pow:lambda a,b:a**b, ast.Mod:lambda a,b:a%b}
_UNARY = {ast.UAdd:lambda a:+a, ast.USub:lambda a:-a}


def _evaluate(node, names, decimal_mode=False):
    if isinstance(node, ast.Expression):
        return _evaluate(node.body, names, decimal_mode)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return Decimal(str(node.value)) if decimal_mode else float(node.value)
    if isinstance(node, ast.Name) and node.id in names:
        value = names[node.id]
        return Decimal(str(value)) if decimal_mode else float(value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left = _evaluate(node.left, names, decimal_mode)
        right = _evaluate(node.right, names, decimal_mode)
        if decimal_mode and isinstance(node.op, ast.Pow):
            if right != right.to_integral_value():
                raise ValueError("Decimal cross-check supports integer powers only.")
            return left ** int(right)
        return _BIN[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_evaluate(node.operand, names, decimal_mode))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn = _ALLOWED.get(node.func.id)
        if fn is None or decimal_mode:
            raise ValueError("Function is not available in the independent Decimal check.")
        if node.keywords:
            raise ValueError("Keyword arguments are not supported.")
        return fn(*[_evaluate(arg, names, False) for arg in node.args])
    raise ValueError("Only numeric constants, named variables, arithmetic operators, and listed math functions are allowed.")


def calculate(expression, variables=None):
    variables = variables or {}
    if len(expression) > 500:
        raise ValueError("Expression is too long.")
    tree = ast.parse(expression, mode="eval")
    names = dict(_ALLOWED)
    names.update({str(k): float(v) for k, v in variables.items()})
    result = _evaluate(tree, names)
    if not math.isfinite(float(result)):
        raise ValueError("Result is not finite.")
    try:
        with localcontext() as ctx:
            ctx.prec = 28
            check_names = {str(k): Decimal(str(v)) for k, v in variables.items()}
            check = _evaluate(tree, check_names, True)
            check_value = float(check)
            difference = abs(float(result) - check_value)
            tolerance = max(1e-12, abs(float(result)) * 1e-10)
            cross_check = {"method": "independent Decimal arithmetic", "result": str(check),
                           "difference": difference, "matches": difference <= tolerance}
    except Exception as exc:
        cross_check = {"method": "Decimal cross-check unavailable for this expression",
                       "detail": str(exc), "matches": None}
    return {"expression": expression, "result": result, "cross_check": cross_check,
            "warning": "Numeric verification only: confirm units, dimensions, assumptions, and equation validity separately."}
