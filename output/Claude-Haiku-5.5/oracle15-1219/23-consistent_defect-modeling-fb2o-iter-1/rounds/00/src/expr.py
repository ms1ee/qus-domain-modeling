"""Expressions, runtime values, and evaluation for PyCombinator."""

import operator


class Value:
    """Base class of all runtime values."""


class Number(Value):
    """A numeric value."""

    def __init__(self, value):
        self.value = value

    def __str__(self):
        return str(self.value)

    def __repr__(self):
        return "Number(%r)" % (self.value,)


class PrimitiveFunction(Value):
    """A built-in function implemented in Python."""

    def __init__(self, name, arity, fn):
        self.name = name
        # arity -1 means variadic with at least one argument.
        self.arity = arity
        self.fn = fn

    def apply(self, args):
        if self.arity >= 0:
            if len(args) != self.arity:
                raise TypeError(
                    "Invalid arguments for '%s': expected %d argument(s) but got %d"
                    % (self.name, self.arity, len(args))
                )
        elif not args:
            raise TypeError(
                "Invalid arguments for '%s': expected at least 1 argument" % self.name
            )
        values = []
        for index, arg in enumerate(args, 1):
            if not isinstance(arg, Number):
                raise TypeError(
                    "Invalid arguments for '%s': argument %d must be a number, not %s"
                    % (self.name, index, _type_name(arg))
                )
            values.append(arg.value)
        result = self.fn(*values)
        if isinstance(result, complex):
            raise ValueError("'%s' produced a non-real result" % self.name)
        return Number(result)

    def __str__(self):
        return "<built-in function %s>" % self.name

    def __repr__(self):
        return "PrimitiveFunction(%r, %r)" % (self.name, self.arity)


class LambdaFunction(Value):
    """A user-defined function with a captured environment."""

    def __init__(self, parameters, body, env):
        self.parameters = list(parameters)
        self.body = body
        self.env = env

    def apply(self, args, caller_env):
        if len(args) != len(self.parameters):
            raise TypeError(
                "Invalid arguments for lambda: expected %d argument(s) but got %d"
                % (len(self.parameters), len(args))
            )
        # Dynamic scoping: start from the caller's environment, overlay the
        # captured (closure) bindings, then bind the parameters.
        env = dict(caller_env)
        env.update(self.env)
        env.update(zip(self.parameters, args))
        return evaluate_checked(self.body, env)

    def __str__(self):
        return "<lambda(%s)>" % ", ".join(self.parameters)

    def __repr__(self):
        return "LambdaFunction(%r, %r)" % (self.parameters, self.body)


def _type_name(value):
    if isinstance(value, Number):
        return "number"
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return "function"
    return type(value).__name__


class Expr:
    """Base class of all expression nodes."""

    def eval(self, env):
        raise NotImplementedError


class Literal(Expr):
    """A numeric literal."""

    def __init__(self, value):
        self.value = value

    def eval(self, env):
        return Number(self.value)

    def __repr__(self):
        return "Literal(%r)" % (self.value,)


class Name(Expr):
    """A variable or function name. Evaluates to None if undefined."""

    def __init__(self, string):
        self.string = string

    def eval(self, env):
        return env.get(self.string)

    def __repr__(self):
        return "Name(%r)" % (self.string,)


class CallExpr(Expr):
    """A call expression: operator(operand, ...)."""

    def __init__(self, operator, operands):
        self.operator = operator
        self.operands = list(operands)

    def eval(self, env):
        func = evaluate_checked(self.operator, env)
        args = [evaluate_checked(operand, env) for operand in self.operands]
        if isinstance(func, PrimitiveFunction):
            return func.apply(args)
        if isinstance(func, LambdaFunction):
            return func.apply(args, env)
        raise TypeError("Invalid arguments: %s is not a function" % (func,))

    def __repr__(self):
        return "CallExpr(%r, %r)" % (self.operator, self.operands)


class LambdaExpr(Expr):
    """An anonymous function: fn [parameters]: body."""

    def __init__(self, parameters, body):
        self.parameters = list(parameters)
        self.body = body

    def eval(self, env):
        return LambdaFunction(self.parameters, self.body, dict(env))

    def __repr__(self):
        return "LambdaExpr(%r, %r)" % (self.parameters, self.body)


def evaluate_checked(expr, env):
    """Evaluate expr and raise NameError if it refers to an undefined name."""
    value = expr.eval(env)
    if value is None:
        if isinstance(expr, Name):
            raise NameError("Undefined name: '%s'" % expr.string)
        raise NameError("Undefined name in expression")
    return value


def _max(*values):
    return max(values)


def _min(*values):
    return min(values)


global_env = {
    "add": PrimitiveFunction("add", 2, operator.add),
    "sub": PrimitiveFunction("sub", 2, operator.sub),
    "mul": PrimitiveFunction("mul", 2, operator.mul),
    "truediv": PrimitiveFunction("truediv", 2, operator.truediv),
    "floordiv": PrimitiveFunction("floordiv", 2, operator.floordiv),
    "mod": PrimitiveFunction("mod", 2, operator.mod),
    "pow": PrimitiveFunction("pow", 2, operator.pow),
    "abs": PrimitiveFunction("abs", 1, abs),
    "max": PrimitiveFunction("max", -1, _max),
    "min": PrimitiveFunction("min", -1, _min),
    "int": PrimitiveFunction("int", 1, int),
    "float": PrimitiveFunction("float", 1, float),
}
