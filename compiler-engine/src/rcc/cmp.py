"""
A collection of file comparison functions for text-only or text and numeric
files, with varying strictness.
"""

from itertools import zip_longest
from math import isfinite
from typing import TextIO


def text_cmp(file1: str | TextIO, file2: str | TextIO) -> bool:
    if isinstance(file1, str):
        with open(file1, "r") as f1:
            return text_cmp(f1, file2)
    if isinstance(file2, str):
        with open(file2, "r") as f2:
            return text_cmp(file1, f2)
    try:
        for line1, line2 in zip_longest(file1, file2):
            if line1 is None or line2 is None:
                return False
            if line1.rstrip() != line2.rstrip():
                return False
        return True
    except UnicodeDecodeError:
        return False


def text_cmp2(file1: str | TextIO, file2: str | TextIO) -> bool:
    if isinstance(file1, str):
        with open(file1, "r") as f1:
            return text_cmp2(f1, file2)
    if isinstance(file2, str):
        with open(file2, "r") as f2:
            return text_cmp2(file1, f2)
    try:
        while True:
            line1: str | None = next(file1, None)
            line2: str | None = next(file2, None)
            if line1 is None or line2 is None:
                break
            while line1.strip() == "":
                line1 = next(file1, None)
                if line1 is None:
                    return False
            while line2.strip() == "":
                line2 = next(file2, None)
                if line2 is None:
                    return False
            if line1 != line2:
                tokens1 = line1.lower().split()
                tokens2 = line2.lower().split()
                for tok1, tok2 in zip_longest(tokens1, tokens2):
                    if tok1 != tok2:
                        return False
        return line1 == line2
    except UnicodeDecodeError:
        return False


def relaxed_text_cmp(file1: str, file2: str) -> bool:
    """Compare text tokens, allowing a single sentence-ending period."""

    def tokens(path: str) -> list[str]:
        with open(path, encoding="utf-8") as stream:
            words = stream.read().split()
        if words and words[-1].endswith(".") and words[-1][-2:-1].isalpha():
            words[-1] = words[-1][:-1]
        return words

    try:
        return tokens(file1) == tokens(file2)
    except UnicodeDecodeError:
        return False


def number_cmp(file1: str | TextIO, file2: str | TextIO, abs_error: float) -> bool:
    if isinstance(file1, str):
        with open(file1, "r") as f1:
            return number_cmp(f1, file2, abs_error)
    if isinstance(file2, str):
        with open(file2, "r") as f2:
            return number_cmp(file1, f2, abs_error)

    def as_number(token: str) -> float | None:
        try:
            return float(token)
        except ValueError:
            return None

    if not isfinite(abs_error) or abs_error < 0.0:
        raise ValueError("Error tolerance must be finite and nonnegative")
    try:
        for line1, line2 in zip_longest(file1, file2):
            if line1 is None or line2 is None:
                return False
            tokens1 = line1.split()
            tokens2 = line2.split()
            if len(tokens1) != len(tokens2):
                return False
            for tok1, tok2 in zip(tokens1, tokens2):
                first, second = as_number(tok1), as_number(tok2)
                if first is not None and second is not None:
                    if not (
                        isfinite(first)
                        and isfinite(second)
                        and abs(first - second) <= abs_error
                    ):
                        return False
                elif tok1 != tok2:
                    return False
        return True
    except UnicodeDecodeError:
        return False
