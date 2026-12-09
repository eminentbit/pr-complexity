import pytest

from pr_complexity import evaluation
from pr_complexity.analysis import Estimate
from pr_complexity.evaluation import Prediction, predict_program, summarise
from pr_complexity.program import ProgramEstimate

SCRIPT = "n = int(input())\nfor i in range(n):\n    print(i)\n"


def test_prediction_is_the_class_of_the_top_level_code():
    assert predict_program(SCRIPT) == "O(n)"


def test_calls_to_own_functions_are_costed():
    source = (
        "def count(xs, v):\n"
        "    return sum(1 for x in xs if x == v)\n"
        "a = list(map(int, input().split()))\n"
        "for v in a:\n"
        "    print(count(a, v))\n"
    )
    assert predict_program(source) == "O(n^2)"


def test_invalid_class_is_an_error(monkeypatch):
    fake = ProgramEstimate(Estimate("O(n!)", "made up"), {})
    monkeypatch.setattr(evaluation, "analyse_program", lambda source: fake)
    with pytest.raises(ValueError, match="O\\(n!\\)"):
        predict_program(SCRIPT)


def test_syntax_error_is_unknown():
    assert predict_program("for i in range(:\n") == "unknown"


def pred(problem, label, predicted):
    return Prediction(program_id=0, problem=problem, group="no functions",
                      label=label, predicted=predicted)


def test_summarise():
    s = summarise([
        pred("A", "O(n)", "O(n)"),
        pred("A", "O(n)", "O(n)"),
        pred("A", "O(n)", "unknown"),
        pred("B", "O(1)", "O(n)"),
    ])
    assert (s.programs, s.problems, s.correct, s.answered) == (4, 2, 2, 3)
    assert s.accuracy == 0.5
    assert s.coverage == 0.75
    assert s.answered_accuracy == 2 / 3
    assert s.problem_accuracy == (2 / 3 + 0) / 2  # each problem counts once
    assert s.confusion[("O(1)", "O(n)")] == 1


def test_summarise_nothing():
    s = summarise([])
    assert (s.accuracy, s.coverage, s.answered_accuracy, s.problem_accuracy) == (0, 0, 0, 0)
