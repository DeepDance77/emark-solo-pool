"""Haelt die aktuelle Blockvorlage aktuell.

Die eMark-Node kennt keinen Long-Poll. Zwei Ausloeser, damit ein neuer Block moeglichst sofort erkannt wird:
1. Regelmaessig (refresh_interval) eine frische Vorlage holen (neue Transaktionen, aktuelle Zeit),
2. Watchdog: getbestblockhash jede Sekunde; weicht der Hash von der Vorlage ab, wird sofort neu geholt.

Ereignisart fuer den Stratum-Server (clean_jobs):
- "new_block": previousblockhash hat sich geaendert (alle alten Jobs verwerfen)
- "update":    gleicher Tip, geaenderte Transaktionen
Vorlagen mit niedrigerer Hoehe als die aktuelle werden verworfen (verspaetete Antworten).
"""
from __future__ import annotations

import asyncio
import inspect
import threading
import time
from typing import Any, Awaitable, Callable

from demcommon.rpc import RpcAuthError, RpcClient, RpcConnectionError, RpcError, RpcTimeout

from .target import POW_LIMIT
from .template import BlockTemplate, TemplateError, TemplateNotReady, fetch_template

Callback = Callable[[BlockTemplate, str], Awaitable[None] | None]


async def run_blocking(fn: Callable[[], Any]) -> Any:
    """Fuehrt fn in einem Daemon-Thread aus (haelt den Prozess-Shutdown nicht auf)."""
    loop = asyncio.get_running_loop()
    fut: asyncio.Future = loop.create_future()

    def deliver(setter: Callable[[], None]) -> None:
        try:
            loop.call_soon_threadsafe(setter)
        except RuntimeError:
            pass  # Loop schon geschlossen (Shutdown waehrend einer laufenden Abfrage): Ergebnis verwerfen

    def runner() -> None:
        try:
            res = fn()
        except BaseException as exc:  # noqa: BLE001 - wird an den Aufrufer weitergereicht
            # exc explizit binden: Python loescht die except-Variable nach dem Block.
            deliver(lambda e=exc: fut.done() or fut.set_exception(e))
        else:
            deliver(lambda r=res: fut.done() or fut.set_result(r))

    threading.Thread(target=runner, daemon=True).start()
    return await fut


class TemplateManager:
    def __init__(self, rpc: RpcClient, chain: str = "main", on_template: Callback | None = None, *,
                 watch_interval: float = 1.0, retry_delay: float = 2.0, rpc_timeout: float = 15.0,
                 refresh_interval: float = 30.0):
        if chain not in POW_LIMIT:
            raise ValueError(f"unknown chain {chain!r}")
        self.rpc = rpc
        self.chain = chain
        self.pow_limit = POW_LIMIT[chain]
        self.on_template = on_template
        self.watch_interval = watch_interval
        self.retry_delay = retry_delay
        self.rpc_timeout = rpc_timeout
        self.refresh_interval = refresh_interval
        self.current: BlockTemplate | None = None
        self.last_update: float | None = None
        self.last_error: str | None = None
        self.not_ready_reason: str | None = None
        self.stats = {"templates": 0, "new_blocks": 0, "updates": 0, "errors": 0,
                      "not_ready": 0, "stale_ignored": 0, "watchdog_triggers": 0}
        self._tasks: list[asyncio.Task] = []
        self._running = False

    # -- Steuerung ---------------------------------------------------------
    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._tasks = [asyncio.create_task(self._refresh_loop()), asyncio.create_task(self._watch_loop())]

    async def stop(self) -> None:
        self._running = False
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

    def status(self) -> dict:
        cur = self.current
        return {
            "running": self._running, "chain": self.chain,
            "height": cur.height if cur else None, "prev_hash": cur.prev_hash if cur else None,
            "template_id": cur.template_id if cur else None, "bits": cur.bits_hex if cur else None,
            "target": cur.target_hex if cur else None, "coinbase_value": cur.coinbase_value if cur else None,
            "age_seconds": None if self.last_update is None else round(time.time() - self.last_update, 1),
            "not_ready_reason": self.not_ready_reason, "last_error": self.last_error, "stats": dict(self.stats),
        }

    # -- Kern --------------------------------------------------------------
    async def _fetch(self) -> BlockTemplate:
        return await run_blocking(lambda: fetch_template(self.rpc, timeout=self.rpc_timeout, pow_limit=self.pow_limit))

    async def refresh(self, reason: str = "manual") -> str | None:
        """Holt sofort eine frische Vorlage. Liefert die Ereignisart oder None."""
        return await self._install(await self._fetch(), reason)

    async def _install(self, tpl: BlockTemplate, source: str) -> str | None:
        cur = self.current
        if cur is not None:
            if tpl.height < cur.height:
                self.stats["stale_ignored"] += 1
                return None
            if tpl.prev_hash == cur.prev_hash and tpl.template_id == cur.template_id:
                return None
        kind = "new_block" if cur is None or tpl.prev_hash != cur.prev_hash else "update"
        self.current = tpl
        self.last_update = time.time()
        self.last_error = None
        self.not_ready_reason = None
        self.stats["templates"] += 1
        self.stats["new_blocks" if kind == "new_block" else "updates"] += 1
        if self.on_template is not None:
            res = self.on_template(tpl, kind)
            if inspect.isawaitable(res):
                await res
        return kind

    def _record_error(self, exc: Exception) -> None:
        self.stats["errors"] += 1
        self.last_error = f"{type(exc).__name__}: {exc}"

    async def _refresh_loop(self) -> None:
        while self._running:
            try:
                if self.current is not None:
                    await asyncio.sleep(self.refresh_interval)
                await self._install(await self._fetch(), "refresh")
            except asyncio.CancelledError:
                raise
            except TemplateNotReady as exc:
                self.stats["not_ready"] += 1
                self.not_ready_reason = str(exc)
                await asyncio.sleep(self.retry_delay)
            except (RpcConnectionError, RpcError, RpcAuthError, TemplateError) as exc:
                self._record_error(exc)
                await asyncio.sleep(self.retry_delay)

    async def _watch_loop(self) -> None:
        while self._running:
            await asyncio.sleep(self.watch_interval)
            cur = self.current
            if cur is None:
                continue
            try:
                best = await run_blocking(lambda: self.rpc.call("getbestblockhash", timeout=self.rpc_timeout))
                if isinstance(best, str) and best != cur.prev_hash:
                    self.stats["watchdog_triggers"] += 1
                    await self.refresh("watchdog")
            except asyncio.CancelledError:
                raise
            except TemplateNotReady as exc:
                self.not_ready_reason = str(exc)
            except (RpcConnectionError, RpcError, RpcAuthError, TemplateError) as exc:
                self._record_error(exc)
