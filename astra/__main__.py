import argparse
import json
import math
import sys
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

from .engine import Engine
from .market import demo_bars, paise, parse_bars, read_bars
from .replay import replay
from .risk import Costs, configured_risk


def benchmark():
    from .features import Features
    from .risk import STARTING_CASH

    features = Features()
    risk = configured_risk()
    with TemporaryDirectory() as directory:
        engine = Engine(Path(directory) / "bench.sqlite", risk)
        times, feature_times, risk_times = [], [], []
        for i, bar in enumerate(demo_bars(600)):
            feature_start = perf_counter_ns()
            features.update(bar)
            feature_end = perf_counter_ns()
            risk.approve(STARTING_CASH, 0, False, True, bar.open)
            risk_end = perf_counter_ns()
            start = perf_counter_ns()
            engine.on_bar(bar)
            if i >= 100:
                times.append((perf_counter_ns() - start) / 1000)
                feature_times.append((feature_end - feature_start) / 1000)
                risk_times.append((risk_end - feature_end) / 1000)
    output = {"events": len(times)}
    for stage, samples in (("bar", times), ("risk", risk_times), ("features", feature_times)):
        ranks = quantiles(samples, n=100)
        output.update({f"{stage}_us_p50": median(samples), f"{stage}_us_p95": ranks[94],
                       f"{stage}_us_p99": ranks[98]})
    return output


def main():
    parser = argparse.ArgumentParser(prog="python -m astra")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("backtest", "paper", "research"):
        command = commands.add_parser(name)
        sources = command.add_mutually_exclusive_group()
        sources.add_argument("--csv", type=Path)
        command.add_argument("--fee-bps", type=int, default=25)
        command.add_argument("--slip-bps", type=int, default=10)
        command.add_argument("--min-fee-paise", type=int, default=100)
        if name == "paper":
            sources.add_argument("--stdin", action="store_true", help="Read closed bars as a CSV stream")
            command.add_argument("--db", type=Path, default=Path("paper.sqlite"))
            command.add_argument("--interval", type=float, default=0)
        if name == "research":
            command.add_argument("--model", choices=["logistic", "lightgbm", "xgboost"], default="logistic")
            command.add_argument("--record", type=Path)
    for name in ("serve", "halt", "reconcile", "daily-report"):
        command = commands.add_parser(name)
        command.add_argument("--db", type=Path, default=Path("paper.sqlite"))
        command.add_argument("--fee-bps", type=int, default=25)
        command.add_argument("--slip-bps", type=int, default=10)
        command.add_argument("--min-fee-paise", type=int, default=100)
        if name == "serve":
            command.add_argument("--port", type=int, default=8765)
    commands.add_parser("bench")
    sandbox = commands.add_parser("sandbox")
    sandbox.add_argument("--db", type=Path, default=Path("sandbox.sqlite"))
    sandbox.add_argument("--instrument", required=True)
    sandbox.add_argument("--limit-inr", required=True)
    sandbox.add_argument("--submit", action="store_true", required=True)
    cancel = commands.add_parser("sandbox-cancel")
    cancel.add_argument("--db", type=Path, default=Path("sandbox.sqlite"))
    cancel.add_argument("--order-id", required=True)
    cancel.add_argument("--submit", action="store_true", required=True)
    args = parser.parse_args()
    if args.command == "paper" and (not math.isfinite(args.interval) or args.interval < 0):
        parser.error("--interval requires a finite, nonnegative duration")
    if args.command == "bench":
        result = benchmark()
    elif args.command == "sandbox":
        from .sandbox import place_probe

        result = place_probe(args.db, args.instrument, paise(args.limit_inr))
    elif args.command == "sandbox-cancel":
        from .sandbox import cancel_probe

        result = cancel_probe(args.db, args.order_id)
    else:
        risk = configured_risk(Costs(args.fee_bps, args.slip_bps, args.min_fee_paise))
        if args.command in {"backtest", "paper", "research"}:
            bars = read_bars(args.csv) if args.csv else demo_bars()
            if args.command == "paper" and args.stdin:
                bars = parse_bars(sys.stdin)
        if args.command == "backtest":
            result = replay(bars, risk=risk)
        elif args.command == "research":
            from .research import evaluate

            bars = list(bars)
            result = evaluate(bars, args.model, risk)
            if args.record:
                from dataclasses import asdict

                from .features import FeatureConfig
                from .registry import record

                report = record(args.record, result, bars, {
                    "costs": asdict(risk.costs), "features": asdict(FeatureConfig()),
                    "walk_forward_splits": 5, "gap": 2, "threshold": 0.55,
                    "seed": 0, "boosting_rounds": 50,
                })
                result["report"] = str(report)
        else:
            engine = Engine(args.db, risk)
            if args.command == "paper":
                if not engine.reconcile():
                    raise SystemExit("Position reconciliation failed")
                for bar in bars:
                    if engine.on_bar(bar) and args.interval:
                        sleep(args.interval)
                result = {"reconciled": engine.reconcile(), **engine.snapshot(1)}
            elif args.command == "halt":
                engine.halt()
                result = {"halted": True}
            elif args.command == "reconcile":
                result = {"matches": engine.reconcile()}
            elif args.command == "daily-report":
                result = engine.daily_report()
            else:
                from .server import serve

                serve(engine, args.port)
                return
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

