from pathlib import Path

from astra.execution import PaperExecution
from astra.sandbox import place_probe


class UpstoxSandbox:
    def submit_probe(self, ledger: Path, instrument: str, limit_paise: int):
        return place_probe(ledger, instrument, limit_paise)


class DisabledLive:
    def submit(self, *_args, **_kwargs):
        raise RuntimeError("Live order execution is disabled")


__all__ = ["PaperExecution", "UpstoxSandbox", "DisabledLive"]

