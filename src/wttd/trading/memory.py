import json
import logging
import os
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

_DAY = 86400.0
_REFUSAL_TTL = 3600.0

_log = logging.getLogger("wttd.trade")


@dataclass(frozen=True)
class Refusal:
    """How often a player let an offer for some items go, and what it was worth."""

    count: int
    value: float
    at: float


class Memory:
    """
    What a bot remembers between trades and, with a file, between runs.

    :param path: JSON file to keep it in, or ``None`` to forget it at the end.
    :param clock: Source of seconds, the same as that of the bot.
    """

    def __init__(
        self, path: str | os.PathLike[str] | None, clock: Callable[[], float]
    ) -> None:
        self._path = Path(path) if path else None
        self._clock = clock
        self._met: dict[str, float] = {}
        self._refusals: dict[tuple[str, tuple[str, ...]], Refusal] = {}
        self._losses: list[tuple[float, float]] = []
        self._load()

    @property
    def lost(self) -> float:
        """Medals lost within the last 24 hours."""
        now = self._clock()
        return sum(amount for at, amount in self._losses if now - at <= _DAY)

    def met_at(self, player: str) -> float:
        """When the player was last asked or traded with."""
        return self._met.get(player, float("-inf"))

    def meet(self, player: str) -> None:
        """Remember that the player was asked, or that a trade came to nothing."""
        self._met[player] = self._clock()
        self._save()

    def refusal(self, player: str, items: Iterable[str]) -> Refusal | None:
        """What is known about offers to the player for exactly these items."""
        found = self._refusals.get((player, tuple(sorted(items))))
        if found is None or self._clock() - found.at > _REFUSAL_TTL:
            return None
        return found

    def refuse(self, player: str, items: Iterable[str], value: float) -> None:
        """Remember that the player let an offer for these items go."""
        key = player, tuple(sorted(items))
        before = self.refusal(*key)
        count = before.count + 1 if before else 1
        self._refusals[key] = Refusal(count, value, self._clock())
        self._save()

    def complete(self, player: str, loss: float) -> None:
        """Remember a completed trade; the player may be asked again at once."""
        self._met.pop(player, None)
        self._refusals = {k: r for k, r in self._refusals.items() if k[0] != player}
        if loss > 0:
            self._losses.append((self._clock(), loss))
        self._save()

    def _save(self) -> None:
        now = self._clock()
        self._met = {who: at for who, at in self._met.items() if now - at <= _DAY}
        self._refusals = {
            key: refusal
            for key, refusal in self._refusals.items()
            if now - refusal.at <= _REFUSAL_TTL
        }
        self._losses = [(at, loss) for at, loss in self._losses if now - at <= _DAY]
        if not self._path:
            return
        shift = time.time() - now
        data = {
            "players": {who: at + shift for who, at in self._met.items()},
            "refusals": [
                [who, list(items), refusal.count, refusal.value, refusal.at + shift]
                for (who, items), refusal in self._refusals.items()
            ],
            "losses": [[at + shift, loss] for at, loss in self._losses],
        }
        draft = self._path.with_name(self._path.name + ".tmp")
        try:
            draft.write_text(json.dumps(data), encoding="utf-8")
            os.replace(draft, self._path)
        except OSError as error:
            _log.warning("Could not save the memory to %s: %s", self._path, error)

    def _load(self) -> None:
        if not self._path or not self._path.exists():
            return
        now = self._clock()
        shift = now - time.time()
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            met = {
                str(who): min(now, float(at) + shift)
                for who, at in data["players"].items()
            }
            refusals = {
                (str(who), tuple(str(item) for item in items)): Refusal(
                    int(count), float(value), min(now, float(at) + shift)
                )
                for who, items, count, value, at in data["refusals"]
            }
            losses = [
                (min(now, float(at) + shift), float(loss))
                for at, loss in data["losses"]
            ]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            _log.warning("Ignoring the memory file %s: %s", self._path, error)
            return
        self._met, self._refusals, self._losses = met, refusals, losses
