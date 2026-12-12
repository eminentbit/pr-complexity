"""Command-line entry point.

    pr-complexity functions FILE              list the functions in a file
    pr-complexity graph FILE [--function F]   summarise a function's program graph
                             [--dot OUT.dot]  and optionally export it
    pr-complexity loops FILE [--function F]   each function's class, loops and their bounds,
                                              and external calls with how often they run
    pr-complexity compare BEFORE.py AFTER.py  compare two versions of a file
    pr-complexity diff BASE [HEAD]            compare the Python files changed since the
                                              merge base of BASE and HEAD (a pull request)
        both take --format text|markdown, --output FILE, --markdown-output FILE,
        --fail-on-regression; loops, compare and diff take --external-calls FILE
    pr-complexity codecomplex-stats [--data FILE] [--split S]
                                              count programs and graph failures
                                              in the CodeComplex dataset
    pr-complexity codecomplex-eval [--data FILE] [--split S] [--predictions OUT.csv]
    pr-complexity synthetic-generate [--out DIR] [--seed N]   build the synthetic dataset
    pr-complexity synthetic-eval [--dir DIR] [--output FILE]  score on the synthetic dataset
                                              accuracy and confusion matrices
                                              (dev split unless told otherwise)
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .analysis import COMPLEXITY_CLASSES
from .compare import compare_sources, format_markdown, format_text
from .datasets.codecomplex import (
    DEFAULT_PATH,
    LABELS,
    Program,
    dataset_stats,
    load_codecomplex,
    select,
)
from .datasets.synthetic import DEFAULT_DIR as SYNTHETIC_DIR
from .datasets.synthetic import DEFAULT_SEED as SYNTHETIC_SEED
from .datasets.synthetic import generate as generate_synthetic
from .evaluation import GROUPS, Prediction, predict_all, summarise
from .external import count_text, load_patterns
from .graphs import (
    CONTROL_FLOW_EDGES,
    DATA_FLOW_EDGES,
    SYNTAX_EDGES,
    GraphBuildError,
    build_graph,
    split_functions,
)
from .program import analyse_program
from .revisions import GitError, compare_revisions
from .synthetic_eval import evaluate as evaluate_synthetic


def _cmd_functions(args: argparse.Namespace) -> int:
    for fn in split_functions(Path(args.file).read_text(encoding="utf-8")):
        print(f"{fn.name}\tlines {fn.start_line}-{fn.end_line}")
    return 0


def _cmd_graph(args: argparse.Namespace) -> int:
    source = Path(args.file).read_text(encoding="utf-8")
    functions = split_functions(source)
    if args.function:
        matches = [f for f in functions if f.name == args.function]
        if not matches:
            print(f"error: no function named {args.function!r}", file=sys.stderr)
            return 2
        targets = matches
    else:
        targets = functions

    for fn in targets:
        try:
            graph = build_graph(fn.source)
        except GraphBuildError as exc:
            print(f"{fn.name}: {exc}", file=sys.stderr)
            return 1
        counts = graph.edge_counts()
        syntax, control, data = (sum(counts[k] for k in kinds)
                                 for kinds in (SYNTAX_EDGES, CONTROL_FLOW_EDGES, DATA_FLOW_EDGES))
        print(f"{fn.name} (lines {fn.start_line}-{fn.end_line}): {len(graph)} nodes, "
              f"{syntax} syntax, {control} control-flow, {data} data-flow edges")
        if args.dot:
            out = Path(args.dot)
            if len(targets) > 1:
                out = out.with_name(f"{out.stem}.{fn.name}{out.suffix}")
            out.write_text(graph.to_dot(include_syntax=not args.no_syntax), encoding="utf-8")
            print(f"  wrote {out}")
    return 0


def _cmd_loops(args: argparse.Namespace) -> int:
    source = Path(args.file).read_text(encoding="utf-8")
    program = analyse_program(source, patterns=_patterns(args))
    estimates = list(program.functions.items())
    if program.top_level is not None:
        estimates.append(("<top level>", program.top_level))
    if args.function:
        estimates = [(name, e) for name, e in estimates if name == args.function]
        if not estimates:
            print(f"error: no function named {args.function!r}", file=sys.stderr)
            return 2
    for name, estimate in estimates:
        loops = estimate.loops
        if name == "<top level>" and not loops and estimate.complexity == "O(1)":
            continue  # nothing worth showing
        print(f"{name}: {estimate.complexity}, {len(loops)} loop(s)")
        print(f"  why: {estimate.reason}")
        for loop in loops:
            bound = estimate.bounds.get(loop.header)
            shown = f"{bound}: {bound.reason}" if bound is not None else "not bounded"
            print(f"  line {loop.line}: {'  ' * (loop.depth - 1)}{loop.kind} "
                  f"(depth {loop.depth})  {shown}")
        for call in estimate.external:
            print(f"  line {call.line}: {call.category} call {call.shown} runs "
                  f"{count_text(call.count)} time(s)")
    return 0


def _report(comparisons, args: argparse.Namespace) -> int:
    text = format_markdown(comparisons) if args.format == "markdown" else format_text(comparisons)
    if args.output:
        Path(args.output).write_text(text + ("\n" if text else ""), encoding="utf-8")
    elif text:
        print(text)
    if args.markdown_output:
        markdown = format_markdown(comparisons)
        Path(args.markdown_output).write_text(markdown + ("\n" if markdown else ""),
                                              encoding="utf-8")
    regressions = sum(len(fc.regressions) for fc in comparisons)
    return 1 if args.fail_on_regression and regressions else 0


def _patterns(args: argparse.Namespace):
    return load_patterns(args.external_calls)


def _cmd_compare(args: argparse.Namespace) -> int:
    before = Path(args.before).read_text(encoding="utf-8")
    after = Path(args.after).read_text(encoding="utf-8")
    return _report([compare_sources(before, after, args.after, _patterns(args))], args)


def _cmd_diff(args: argparse.Namespace) -> int:
    try:
        comparisons = compare_revisions(args.repo, args.base, args.head, _patterns(args))
    except GitError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return _report(comparisons, args)


def _external_option(p: argparse.ArgumentParser) -> None:
    p.add_argument("--external-calls", metavar="FILE",
                   help="JSON file of external-call patterns to count instead of the "
                        "built-in ones (same shape as pr_complexity/external_calls.json)")


def _report_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--format", choices=["text", "markdown"], default="text",
                   help="text: every change (default); markdown: the pull request "
                        "comment, regressions only, empty when there are none")
    p.add_argument("--output", help="write the report to this file instead of printing it")
    _external_option(p)
    p.add_argument("--markdown-output", metavar="FILE",
                   help="also write the pull request comment (markdown, regressions only; "
                        "empty when there are none) to this file")
    p.add_argument("--fail-on-regression", action="store_true",
                   help="exit with status 1 if any function got worse")


def _cmd_synthetic_generate(args: argparse.Namespace) -> int:
    counts = generate_synthetic(Path(args.out), args.seed)
    print(f"wrote {counts['functions']} functions and {counts['pairs']} pairs to {args.out} "
          f"(seed {args.seed})")
    return 0


def _cmd_synthetic_eval(args: argparse.Namespace) -> int:
    results = evaluate_synthetic(args.dir)
    if args.output:
        Path(args.output).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    functions, pairs = results["functions"], results["pairs"]
    print("Single functions (RQ1)")
    print(f"{'group':12} {'functions':>9} {'coverage':>9} {'accuracy':>9}")
    for group, s in functions["summary"].items():
        print(f"{group:12} {s['functions']:9} {s['coverage']:8}% {s['accuracy']:8}%")
    print()
    print(f"{'class':28} {'functions':>9} {'coverage':>9} {'accuracy':>9}")
    for label, s in functions["by class"].items():
        print(f"{label:28} {s['functions']:9} {s['coverage']:8}% {s['accuracy']:8}%")
    ext = functions["external call counts"]
    print(f"\nExternal call counts right: {ext['correct']} of {ext['calls']} ({ext['accuracy']}%)")
    print("\nPairs (RQ3)")
    print(f"pairs: {pairs['pairs']}")
    print(f"detection rate:       {pairs['detection rate']}% of regressions flagged")
    print(f"false alarm rate:     {pairs['false alarm rate']}% of no-change pairs flagged")
    print(f"precision:            {pairs['precision']}% of flagged pairs are regressions")
    print(f"improvements flagged: {pairs['improvements flagged']}%")
    return 0


def _load_split(args: argparse.Namespace) -> list[Program] | None:
    path = Path(args.data)
    if not path.exists():
        print(f"error: {path} not found; run: python scripts/fetch_codecomplex.py",
              file=sys.stderr)
        return None
    programs = select(load_codecomplex(path), args.split)
    problems = len({p.problem for p in programs})
    print(f"CodeComplex: {path}, {args.split} split "
          f"({len(programs)} programs, {problems} problems)\n")
    print(f"Building graphs for {len(programs)} programs...", file=sys.stderr)
    return programs


def _cmd_codecomplex_stats(args: argparse.Namespace) -> int:
    programs = _load_split(args)
    if programs is None:
        return 2
    stats = dataset_stats(programs)

    row = "{:<12} {:>9} {:>13} {:>15} {:>15}"
    print(row.format("label", "programs", "no functions", "with functions", "graph failures"))
    for label, s in [*stats.by_label.items(), ("total", stats.total)]:
        print(row.format(label, s.programs, s.no_functions, s.with_functions, s.failed))
    print(f"\nCode outside functions (needs wrapping): {stats.module_code} of {len(programs)}")
    print(f"Module graphs failed: {len(stats.module_failures)} of {len(programs)}")
    print(f"Function graphs failed: {len(stats.function_failures)} of {stats.functions}")
    for pid, error in stats.module_failures:
        print(f"  program {pid}: {error}")
    for pid, name, error in stats.function_failures:
        print(f"  program {pid}, {name}: {error}")
    return 0


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def _cmd_codecomplex_eval(args: argparse.Namespace) -> int:
    if args.split == "test":
        print("note: test split; use it for final results only, not while tuning",
              file=sys.stderr)
    programs = _load_split(args)
    if programs is None:
        return 2
    predictions = predict_all(programs)
    groups = {g: [p for p in predictions if p.group == g] for g in GROUPS}

    row = "{:<15} {:>9} {:>9} {:>9} {:>9} {:>12} {:>16}"
    print(row.format("group", "programs", "problems", "coverage", "accuracy",
                     "per problem", "when answered"))
    for name, preds in [*groups.items(), ("all", predictions)]:
        s = summarise(preds)
        print(row.format(name, s.programs, s.problems, _pct(s.coverage), _pct(s.accuracy),
                         _pct(s.problem_accuracy), _pct(s.answered_accuracy)))

    print("\nBy class, all programs (few problems behind a class = noisy accuracy):")
    row = "{:<12} {:>9} {:>9} {:>9} {:>9} {:>12}"
    print(row.format("label", "programs", "problems", "coverage", "accuracy", "per problem"))
    for label in LABELS.values():
        s = summarise(p for p in predictions if p.label == label)
        print(row.format(label, s.programs, s.problems, _pct(s.coverage), _pct(s.accuracy),
                         _pct(s.problem_accuracy)))

    for name, preds in groups.items():
        _print_confusion(f"Confusion matrix, {name} (rows: label, columns: predicted)", preds)

    if args.predictions:
        _write_predictions(Path(args.predictions), programs, predictions)
        print(f"\nwrote {args.predictions}")
    return 0


def _print_confusion(title: str, predictions: list[Prediction]) -> None:
    confusion = summarise(predictions).confusion
    columns = COMPLEXITY_CLASSES
    print(f"\n{title}")
    print(f"{'':<12}" + "".join(f"{c:>12}" for c in columns))
    for label in LABELS.values():
        print(f"{label:<12}" + "".join(f"{confusion[(label, c)]:>12}" for c in columns))


def _write_predictions(path: Path, programs: list[Program], predictions: list[Prediction]):
    splits = {p.id: p.split for p in programs}
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["id", "problem", "split", "group", "label", "predicted"])
        for p in predictions:
            out.writerow([p.program_id, p.problem, splits[p.program_id], p.group, p.label,
                          p.predicted])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pr-complexity",
                                     description=next(iter((__doc__ or "").splitlines()), None))
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("functions", help="list the functions in a Python file")
    p.add_argument("file")
    p.set_defaults(func=_cmd_functions)

    p = sub.add_parser("graph", help="summarise or export program graphs")
    p.add_argument("file")
    p.add_argument("--function", help="only this function (e.g. 'total' or 'Cls.method')")
    p.add_argument("--dot", help="write Graphviz DOT to this path")
    p.add_argument("--no-syntax", action="store_true",
                   help="leave syntax edges out of the DOT file")
    p.set_defaults(func=_cmd_graph)

    p = sub.add_parser("loops", help="each function's class, loops and external calls")
    p.add_argument("file")
    p.add_argument("--function", help="only this function (e.g. 'total' or 'Cls.method')")
    _external_option(p)
    p.set_defaults(func=_cmd_loops)

    p = sub.add_parser("compare", help="compare two versions of a Python file")
    p.add_argument("before")
    p.add_argument("after")
    _report_options(p)
    p.set_defaults(func=_cmd_compare)

    p = sub.add_parser("diff", help="compare the Python files a pull request changes "
                                    "(git: from the merge base of BASE to HEAD)")
    p.add_argument("base", help="the target branch or commit, e.g. origin/main")
    p.add_argument("head", nargs="?",
                   help="the pull request commit (default: the working tree)")
    p.add_argument("--repo", default=".", help="the git repository (default: %(default)s)")
    _report_options(p)
    p.set_defaults(func=_cmd_diff)

    p = sub.add_parser("synthetic-generate",
                       help="build the synthetic dataset (functions and pairs, known answers)")
    p.add_argument("--out", default=str(SYNTHETIC_DIR), help="folder (default: %(default)s)")
    p.add_argument("--seed", type=int, default=SYNTHETIC_SEED,
                   help="random seed (default: %(default)s)")
    p.set_defaults(func=_cmd_synthetic_generate)

    p = sub.add_parser("synthetic-eval", help="score the analysis on the synthetic dataset")
    p.add_argument("--dir", default=str(SYNTHETIC_DIR), help="folder (default: %(default)s)")
    p.add_argument("--output", help="also write all results, row by row, to this JSON file")
    p.set_defaults(func=_cmd_synthetic_eval)

    p = sub.add_parser("codecomplex-stats",
                       help="count programs and graph failures in the CodeComplex dataset")
    p.add_argument("--data", default=str(DEFAULT_PATH),
                   help="path to python_data.jsonl (default: %(default)s)")
    p.add_argument("--split", choices=["dev", "test", "all"], default="all",
                   help="which programs to count (default: %(default)s)")
    p.set_defaults(func=_cmd_codecomplex_stats)

    p = sub.add_parser("codecomplex-eval",
                       help="score the complexity analysis on the CodeComplex dataset")
    p.add_argument("--data", default=str(DEFAULT_PATH),
                   help="path to python_data.jsonl (default: %(default)s)")
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev",
                   help="which programs to score (default: %(default)s; "
                        "keep test for final results)")
    p.add_argument("--predictions", help="also write one row per program to this CSV file")
    p.set_defaults(func=_cmd_codecomplex_eval)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
