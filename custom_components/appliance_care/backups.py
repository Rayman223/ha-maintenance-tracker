"""Rotate private snapshots without touching user-supplied files."""

import asyncio
import logging
from datetime import datetime, timedelta
from uuid import uuid4

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import transfer
from .const import DOMAIN

KEY = DOMAIN + "_backups"


class Backups:
    """One schedule per Home Assistant instance."""

    def __init__(self, hass, entries):
        """Keep a private manifest of owned snapshot IDs."""
        self.hass = hass
        self.entries = entries
        self.store = Store(hass, 1, KEY, private=True, atomic_writes=True)
        self.lock = asyncio.Lock()
        self.status = {"days": 0, "keep": 5, "files": [], "failed": False}
        self.active = set()
        self.cancel = None

    async def load(self):
        """Restore the schedule."""
        self.status.update(await self.store.async_load() or {})

    def attach(self, entry):
        """Run one timer only while appliances are loaded."""
        if not self.active:
            self.cancel = async_track_time_interval(
                self.hass, self.tick, timedelta(minutes=15)
            )
        self.active.add(entry.entry_id)

        def detach():
            self.active.discard(entry.entry_id)
            if not self.active:
                self.cancel()

        entry.async_on_unload(detach)

    async def configure(self, days, keep):
        """Set the interval and retention without removing existing backups."""
        async with self.lock:
            await self._save({**self.status, "days": days, "keep": keep})

    async def _save(self, status):
        await self.store.async_save(status)
        if await self.store.async_load() != status:
            raise OSError("Backup manifest write failed")
        self.status = status

    def _file(self, key):
        return Store(self.hass, 1, f"{KEY}.{key}", private=True, atomic_writes=True)

    async def read(self, key):
        """Only open snapshots in the private manifest."""
        if not any(item["id"] == key for item in self.status["files"]):
            raise ValueError("Unknown snapshot")
        data = await self._file(key).async_load()
        transfer.unpack(data, "General")
        return data

    async def tick(self, _now):
        """Publish verified data before retiring any prior snapshot."""
        async with self.lock:
            days = self.status["days"]
            entries = self.entries(self.hass)
            now = dt_util.utcnow()
            files = self.status["files"]
            if (
                not days
                or not entries
                or (
                    files
                    and now - datetime.fromisoformat(files[0]["date"])
                    < timedelta(days=days)
                )
            ):
                return
            try:
                key = uuid4().hex
                target = self._file(key)
                data = transfer.snapshot(entries)
                await target.async_save(data)
                saved = await target.async_load()
                if saved != data:
                    raise OSError("Snapshot verification failed")
                for item in transfer.unpack(saved, "General"):
                    transfer.parse_state(item)
                updated = [{"id": key, "date": now.isoformat()}, *files]
                keep = self.status["keep"]
                await self._save(
                    {**self.status, "files": updated[:keep], "failed": False}
                )
                for old in updated[keep:]:
                    await self._file(old["id"]).async_remove()
            except (
                HomeAssistantError,
                OSError,
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
            ):
                self.status["failed"] = True
                logging.getLogger(__name__).exception("Automatic backup failed")
