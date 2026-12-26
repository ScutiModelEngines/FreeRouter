"""Three small questions for each tier, with one right answer each, so a weak model does not pass for a strong one."""
from __future__ import annotations

import re

NEEDED = 2  # right answers of the three
ASK = ("Answer these three questions. Work them out first if you need to, then end with exactly three lines and nothing "
       "after them, in the form `1: answer`, `2: answer`, `3: answer`. Give only the bare value as each answer.\n\n")
_LINE = re.compile(r"^\W*([123])\W+(.+?)\s*$", re.MULTILINE)

TASKS: dict[str, tuple[tuple[str, str], ...]] = {
    "light": (
        ("What does this Python code print? print(sum(n for n in range(1, 8) if n % 2))", "16"),
        ("What is the file extension of `report.final.pdf`, without the dot?", "pdf"),
        ('In the JSON {"a": {"b": [4, 9, 2]}}, what is the value of a.b[1]?', "9"),
    ),
    "standard": (
        ('What does this Python code print? print("banana".replace("an", "x", 1)[::-1])', "anaxb"),
        (r'What does this Python code print? import re; print(len(re.findall(r"\d{2}", "12345 678 9")))', "3"),
        ("What does this Python code print?\ndef f(x, acc=[]):\n    acc.append(x)\n    return len(acc)\n"
         "f(1)\nf(2, [])\nprint(f(3))", "2"),
    ),
    "heavy": (
        ("What does this Python code print? fs = [lambda: i for i in range(3)]; print(sum(f() for f in fs))", "6"),
        ("What does this Python code print?\ndef g():\n    x = yield 1\n    while x:\n        x = yield x * 2\n"
         "    yield 7\nit = g()\nprint(next(it) + it.send(5) + it.send(0))", "18"),
        ("Table a(id) holds 1, 2, 3. Table b(ref) holds 1 and NULL. What does this standard SQL return? "
         "SELECT COUNT(*) FROM a WHERE id NOT IN (SELECT ref FROM b)", "0"),
    ),
    "extreme": (
        ("Tasks A, B, C, D, E, F run one at a time. A before C, B before C, B before D, C before F, D before E. "
         "In how many different orders can all six run?", "16"),
        ("An empty LRU cache holds 3 keys. The keys A B C A D B A E C B D A are read in this order, and a miss loads the "
         "key. How many reads are hits?", "2"),
        ("In how many ways can you pay exactly 37 with coins of 2, 5 and 9, when the order does not matter and every coin "
         "is unlimited?", "11"),
    ),
}


def question(tier: str) -> str:
    return ASK + "\n\n".join(f"{number}. {text}" for number, (text, _) in enumerate(TASKS[tier], 1))


def right_answers(tier: str, reply: str) -> int:
    """The last line of each number counts, so working out the answers first does no harm."""
    given = {int(number): answer.strip(" `*\"'.").lower() for number, answer in _LINE.findall(reply)}
    return sum(given.get(number) == answer for number, (_, answer) in enumerate(TASKS[tier], 1))
