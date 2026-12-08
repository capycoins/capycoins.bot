"""Tiny safe math evaluator for the counting game (no eval()).

Supports + - * / ^ (or **), x-style symbols × ÷, parentheses, decimals, and
implicit multiplication next to parentheses: (1+3)5 -> 20, 5(2+1) -> 15.
"""
from __future__ import annotations

import re
from fractions import Fraction

MAX_LENGTH = 60
MAX_ABS = 10 ** 100       # results bigger than this are rejected
MAX_EXPONENT = 100

_ALLOWED = re.compile(r"[0-9\s+\-*/^×÷().]+")
_NUM = re.compile(r"\d+\.?\d*|\.\d+")
_OP = re.compile(r"\*\*|[-+*/^×÷()]")


class MathError(Exception):
    pass


def is_candidate(text: str) -> bool:
    """True if the message has only digits/operators/brackets (i.e. no text)."""
    return (len(text) <= MAX_LENGTH
            and _ALLOWED.fullmatch(text) is not None
            and any(c.isdigit() for c in text))


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens, pos = [], 0
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        m = _NUM.match(text, pos)
        if m:
            tokens.append(("num", m.group()))
        else:
            m = _OP.match(text, pos)
            if not m:
                raise MathError("bad character")
            op = m.group()
            tokens.append(("op", "^" if op == "**" else op))
        pos = m.end()
    return tokens


def _check(value: Fraction) -> Fraction:
    if abs(value.numerator) > MAX_ABS or value.denominator > MAX_ABS:
        raise MathError("too big")
    return value


class _Parser:
    def __init__(self, tokens):
        self.t = tokens
        self.i = 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expr(self) -> Fraction:
        value = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.take()[1]
            rhs = self.term()
            value = _check(value + rhs if op == "+" else value - rhs)
        return value

    def term(self) -> Fraction:
        value = self.unary()
        while True:
            kind, val = self.peek()
            prev_closed = self.i > 0 and self.t[self.i - 1] == ("op", ")")
            if (kind, val) in (("op", "*"), ("op", "×")):
                self.take()
                value = _check(value * self.unary())
            elif (kind, val) in (("op", "/"), ("op", "÷")):
                self.take()
                rhs = self.unary()
                if rhs == 0:
                    raise MathError("divide by zero")
                value = _check(value / rhs)
            elif (kind, val) == ("op", "(") or (kind == "num" and prev_closed):
                value = _check(value * self.unary())   # implicit multiplication
            else:
                return value

    def unary(self) -> Fraction:
        if self.peek() == ("op", "-"):
            self.take()
            return -self.unary()
        if self.peek() == ("op", "+"):
            self.take()
            return self.unary()
        return self.power()

    def power(self) -> Fraction:
        base = self.primary()
        if self.peek() == ("op", "^"):
            self.take()
            exp = self.unary()
            if exp.denominator != 1 or abs(exp) > MAX_EXPONENT:
                raise MathError("bad exponent")
            if base == 0 and exp < 0:
                raise MathError("divide by zero")
            if abs(base) > 1 and abs(base) ** abs(int(exp)) > MAX_ABS:
                raise MathError("too big")
            return _check(base ** int(exp))
        return base

    def primary(self) -> Fraction:
        kind, val = self.take()
        if kind == "num" and val is not None:
            return Fraction(val)
        if (kind, val) == ("op", "("):
            value = self.expr()
            if self.take() != ("op", ")"):
                raise MathError("missing )")
            return value
        raise MathError("unexpected token")


def evaluate(text: str) -> Fraction:
    tokens = _tokenize(text)
    parser = _Parser(tokens)
    value = parser.expr()
    if parser.i != len(tokens):
        raise MathError("leftover input")
    return value