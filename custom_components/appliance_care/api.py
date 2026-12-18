"""Management commands for Appliance Care dashboards and automations."""

import asyncio
from datetime import timedelta
from types import MappingProxyType

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import websocket_api
from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntryState, ConfigSubentry
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from . import backups, reminders, transfer
from .const import CONF_DETECTION_MODE, DETECTION_MODE_NONE, DOMAIN, GENERAL_GROUP_ID


def invalid():
    """Report a localized configuration error."""
    return ServiceValidationError(
        translation_domain=DOMAIN, translation_key="invalid_task"
    )


def past_date(value):
    """Use Home Assistant local time for date-only values."""
    parsed = cv.date(value)
    if parsed > dt_util.now().date():
        raise vol.Invalid("future date")
    return parsed.isoformat()


TEXT = vol.All(str, str.strip, vol.Length(min=1, max=150))
NUMBER = vol.All(vol.Coerce(float), vol.Range(min=0, max=1000000))


def whole_limit(value):
    """Do not truncate fractional day or cycle limits on import or update."""
    amount = NUMBER(value)
    if not amount.is_integer():
        raise vol.Invalid("expected a whole number")
    return int(amount)


FIELDS = {
    vol.Optional("name"): TEXT,
    vol.Optional("category"): str,
    vol.Optional("instructions"): str,
    vol.Optional("icon"): cv.icon,
    vol.Optional("limit_cycles"): whole_limit,
    vol.Optional("limit_hours"): NUMBER,
    vol.Optional("limit_days"): whole_limit,
    vol.Optional("warn_ratio"): vol.All(vol.Coerce(int), vol.Range(min=50, max=100)),
    vol.Optional("warn_days"): vol.Any(None, whole_limit),
    vol.Optional("notify"): bool,
}
CREATE_FIELDS = {**FIELDS, vol.Optional("initial_date"): past_date}
TASK = vol.Schema(CREATE_FIELDS)
APPLIANCE = vol.Schema(
    {
        vol.Required("name"): TEXT,
        vol.Optional("detection_mode", default="none"): vol.In(
            ["none", "state", "threshold", "counter"]
        ),
        vol.Optional("source_entity"): cv.entity_id,
        vol.Optional("power_threshold"): NUMBER,
        vol.Optional("active_states"): [TEXT],
        vol.Optional("min_active_duration"): NUMBER,
        vol.Optional("idle_debounce"): NUMBER,
    }
)
SETTINGS = vol.Schema(
    {
        vol.Optional("frequency"): vol.In(["instant", "daily", "weekly"]),
        vol.Optional("weekday"): vol.All(int, vol.Range(min=0, max=6)),
        vol.Optional("enabled"): bool,
        vol.Optional("vacation_until"): vol.Any(
            None, vol.All(cv.date, lambda d: d.isoformat())
        ),
        vol.Optional("persistent"): bool,
        vol.Optional("prealert"): bool,
        vol.Optional("hour"): vol.Any(None, vol.All(int, vol.Range(min=0, max=23))),
        vol.Optional("source_timeout"): vol.All(int, vol.Range(min=0, max=525600)),
        vol.Optional("targets"): [cv.slug],
    }
)


def entries(hass):
    """Return only this integration's loaded appliances."""
    return [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state == ConfigEntryState.LOADED
    ]


def handle(entry, task):
    """Use a stable handle even after renaming a task."""
    return task.unique_id or task.subentry_id


def validate_task(data):
    """Reject missing names or empty limits at every management entry point."""
    config = TASK(data)
    if not config.get("name") or not any(
        config.get("limit_" + key) for key in ("cycles", "hours", "days")
    ):
        raise invalid()
    return config


def new_task(name, data, used, preferred=None):
    """Allocate a globally unique, human-readable reference."""
    config = validate_task(data)
    base = slugify(name + " " + config["name"]) or "task"
    ref = preferred if preferred and preferred not in used else base
    i = 1
    while ref in used:
        i += 1
        ref = f"{base}_{i}"
    used.add(ref)
    return {
        "title": config["name"],
        "data": config,
        "unique_id": ref,
        "subentry_type": "task",
    }


def refs(hass):
    """Reserve handles even for disabled appliances."""
    return {
        handle(e, t)
        for e in hass.config_entries.async_entries(DOMAIN)
        for t in e.subentries.values()
    }


def resolve(hass, ref):
    """Resolve a public handle or the status sensor ID."""
    registry = er.async_get(hass)
    matches = []
    for entry in entries(hass):
        for key, task in entry.subentries.items():
            sensor = registry.async_get_entity_id(
                "sensor", DOMAIN, f"{entry.entry_id}_{key}_task_status"
            )
            if ref and ref in (sensor, key, handle(entry, task)):
                matches.append((entry, task, sensor))
    if len(matches) != 1:
        raise invalid()
    return matches[0]


def general_entry(hass):
    """Include disabled groups when reserving the singleton identity."""
    return hass.config_entries.async_entry_for_domain_unique_id(
        DOMAIN, GENERAL_GROUP_ID
    )


def can_link_general(entry):
    """Only explicitly selected manual entries may become the general group."""
    return (
        entry.unique_id is None
        and entry.options.get(
            CONF_DETECTION_MODE,
            entry.data.get(CONF_DETECTION_MODE, DETECTION_MODE_NONE),
        )
        == DETECTION_MODE_NONE
    )


def appliance_names(hass):
    """Include both current titles and names reserved by the import flow."""
    return {
        name.strip().casefold()
        for e in hass.config_entries.async_entries(DOMAIN)
        for name in (e.title, e.data["name"])
    }


def describe(hass, entry):
    """Resolve registry IDs without relying on localized names."""
    registry = er.async_get(hass)
    counter = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_cycles")
    device = registry.async_get(counter) if counter else None
    return {
        "id": entry.entry_id,
        "name": entry.title,
        "general": entry.unique_id == GENERAL_GROUP_ID,
        "can_link_general": can_link_general(entry),
        "counter": counter,
        "device": device.device_id if device else None,
        "archived": entry.runtime_data.data.appliance.archived,
        "settings": entry.runtime_data.reminders,
        "tasks": [
            {
                "key": k,
                "archived": k in entry.runtime_data.data.tasks
                and entry.runtime_data.data.tasks[k].archived,
                "ref": handle(entry, t),
                "config": dict(t.data),
                "sensor": registry.async_get_entity_id(
                    "sensor", DOMAIN, f"{entry.entry_id}_{k}_task_status"
                ),
            }
            for k, t in entry.subentries.items()
        ],
    }


def validate_appliance(config):
    """Validate detection prerequisites before starting an import."""
    appliance = APPLIANCE(config)
    mode = appliance["detection_mode"]
    if (mode != "none" and not appliance.get("source_entity")) or (
        mode == "state" and not appliance.get("active_states")
    ):
        raise invalid()
    if mode == "counter" and not appliance["source_entity"].startswith("sensor."):
        raise invalid()
    return appliance


async def create_appliance(hass, config, tasks, references=None, *, general=False):
    """Create one entry with its initial tasks through the integration flow."""
    appliance = validate_appliance(config)
    used = refs(hass)
    subentries = [
        new_task(appliance["name"], task, used, references[i] if references else None)
        for i, task in enumerate(tasks)
    ]
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_IMPORT},
        data={"config": appliance, "subentries": subentries, "general": general},
    )
    if (
        result["type"] != "create_entry"
        or result["result"].state != ConfigEntryState.LOADED
    ):
        raise invalid()
    return result["result"]


async def manage(hass, action, data):
    """Share the validated mutations between admin services and WebSocket."""
    if action == "create_task":
        entry = next((e for e in entries(hass) if e.entry_id == data["entry_id"]), None)
        if not entry:
            raise invalid()
        config = {k: v for k, v in data.items() if k != "entry_id"}
    else:
        entry, task, _ = resolve(hass, data["task"])
        if action == "delete_task":
            hass.config_entries.async_remove_subentry(entry, task.subentry_id)
            return
        config = {**task.data, **{k: v for k, v in data.items() if k != "task"}}
        if action == "update_task":
            config = validate_task(config)
            hass.config_entries.async_update_subentry(
                entry, task, title=config["name"], data=config
            )
            return
        config.pop("initial_date", None)
    info = new_task(entry.title, config, refs(hass))
    info["data"] = MappingProxyType(info["data"])
    hass.config_entries.async_add_subentry(entry, ConfigSubentry(**info))


async def templates(hass, data):
    """Manage a private collection of reusable task configurations."""
    async with hass.data.setdefault(DOMAIN + "_template_lock", asyncio.Lock()):
        store = Store(hass, 1, DOMAIN + ".templates", private=True, atomic_writes=True)
        items = dict(await store.async_load() or {})
        if not data:
            return list(items.values())
        if "remove" in data:
            del items[TEXT(data["remove"]).casefold()]
        else:
            incoming = vol.Schema([vol.Schema(FIELDS)])(data["templates"])
            if "replace" in data:
                if len(incoming) != 1:
                    raise invalid()
                del items[TEXT(data["replace"]).casefold()]
            for raw in incoming:
                config = validate_task(raw)
                name = config["name"].casefold()
                if name in items:
                    raise invalid()
                items[name] = config
        await store.async_save(items)
        if await store.async_load() != items:
            raise HomeAssistantError("Template storage write failed")
        return list(items.values())


async def query(hass, op, data):
    """Serve the admin dashboard."""
    if op == "templates":
        return await templates(hass, data)
    if op == "backups":
        manager = hass.data[backups.KEY]
        if "id" in data:
            return await manager.read(data["id"])
        if "days" in data:
            await manager.configure(
                vol.In([0, 1, 7, 30])(data["days"]),
                vol.All(int, vol.Range(min=1, max=30))(data["keep"]),
            )
        return manager.status
    if op == "comparisons":
        period = vol.In(["monthly", "yearly"])(data["period"])
        return [e.runtime_data.comparisons(period == "yearly") for e in entries(hass)]
    if op == "export":
        return transfer.snapshot(entries(hass))
    if op in ("preview", "restore"):
        items = transfer.unpack(data["document"], TEXT(data.get("group", "General")))
        selected = vol.Schema([str])(data.get("selected", []))
        known = appliance_names(hass)
        has_general = general_entry(hass) is not None
        prepared = []
        preview = []
        for item in items:
            config = validate_appliance({**item["config"], "name": item["name"]})
            name = config["name"].casefold()
            general = vol.Schema(bool)(item.get("general", False))
            duplicate = name in known or (general and has_general)
            has_general |= general
            known.add(name)
            tasks = [validate_task(t["config"]) for t in item["tasks"]]
            references = [
                cv.slug(t["ref"]) if t.get("ref") is not None else None
                for t in item["tasks"]
            ]
            state, saved = transfer.parse_state(item)
            options = SETTINGS(item.get("settings", {}))
            preview.append(
                {"name": config["name"], "count": len(tasks), "duplicate": duplicate}
            )
            if not duplicate and config["name"] in selected:
                # The flow runs a first refresh before installing the snapshot.
                # A stale creation date must not fire an automation at that point.
                for task, prior in zip(tasks, saved, strict=True):
                    if prior is not None:
                        task.pop("initial_date", None)
                prepared.append(
                    (config, tasks, state, saved, options, references, general)
                )
        if op == "preview":
            return preview
        for config, tasks, state, saved, options, references, general in prepared:
            entry = await create_appliance(
                hass, config, tasks, references, general=general
            )
            await entry.runtime_data.async_restore(state, saved, options)
        return len(prepared)
    if op == "list":
        return [describe(hass, e) for e in entries(hass)]
    if op == "create":
        config = data["config"]
        general = data.get("general") is True
        if general:
            # An unrelated appliance may already use the localized group name.
            name = TEXT(config["name"])
            known = appliance_names(hass)
            title = name
            number = 1
            while title.casefold() in known:
                number += 1
                title = f"{name} ({number})"
            config = {"name": title}
        entry = await create_appliance(hass, config, data["tasks"], general=general)
        return entry.entry_id
    entry = next((e for e in entries(hass) if e.entry_id == data["entry_id"]), None)
    if not entry:
        raise invalid()
    coordinator = entry.runtime_data
    if op == "archive":
        return await coordinator.async_archive(
            data.get("key"), vol.Schema(bool)(data["archived"])
        )
    if op == "batch":
        used = refs(hass)
        tasks = [new_task(entry.title, t, used) for t in data["tasks"]]
        if data.get("general") is True:
            if not tasks or not can_link_general(entry) or general_entry(hass):
                raise invalid()
            hass.config_entries.async_update_entry(entry, unique_id=GENERAL_GROUP_ID)
        for info in tasks:
            info["data"] = MappingProxyType(info["data"])
            hass.config_entries.async_add_subentry(entry, ConfigSubentry(**info))
        return len(tasks)
    if op == "settings":
        options = SETTINGS(data["settings"])
        for target in entries(hass) if data.get("all") else [entry]:
            await target.runtime_data.async_settings(options)
        return None
    if op == "journal":
        return coordinator.journal(
            str(data.get("query", "")), max(0, int(data.get("offset", 0)))
        )
    if op == "correct_record":
        changes = None
        if not vol.Schema(bool)(data.get("remove", False)):
            changes = vol.Schema(
                {
                    vol.Optional("date"): past_date,
                    vol.Optional("note"): str,
                    vol.Optional("part"): str,
                    vol.Optional("cost"): NUMBER,
                }
            )(data["changes"])
            if "date" in changes:
                changes["date"] = dt_util.as_utc(
                    dt_util.start_of_local_day(cv.date(changes["date"]))
                ).isoformat()
            if "cost" in changes:
                changes["cost"] = round(changes["cost"], 2)
        return await coordinator.async_correct_record(
            data["subentry_id"], data["record_id"], changes
        )
    if op == "statistics":
        return coordinator.statistics(vol.In([7, 30, 365])(data["days"]))
    raise invalid()


@websocket_api.websocket_command(
    {
        "type": f"{DOMAIN}/manage",
        vol.Required("op"): str,
        vol.Optional("data", default=dict): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def dashboard(hass, connection, msg):
    """Require admin privileges for configuration, costs and exports."""
    try:
        result = await query(hass, msg["op"], msg["data"])
    except (
        AttributeError,
        ValueError,
        TypeError,
        KeyError,
        vol.Invalid,
        HomeAssistantError,
        OverflowError,
    ):
        code = (
            "invalid_backup" if msg["op"] in ("preview", "restore") else "invalid_data"
        )
        connection.send_error(msg["id"], code, code)
        return
    connection.send_result(msg["id"], result)


def register(hass):
    """Install commands once per instance, resolving entries on every call."""
    websocket_api.async_register_command(hass, dashboard)
    lock = asyncio.Lock()

    async def digest_timer(_now):
        if not lock.locked():
            async with lock:
                await reminders.send_digests(hass, entries(hass))

    cancel = None
    active = set()

    def subscribe(entry):
        nonlocal cancel
        if not active:
            cancel = async_track_time_interval(hass, digest_timer, timedelta(minutes=1))
        active.add(entry.entry_id)

        def unsubscribe():
            nonlocal cancel
            active.discard(entry.entry_id)
            if not active and cancel:
                cancel()
                cancel = None

        entry.async_on_unload(unsubscribe)

    hass.data[DOMAIN + "_subscribe_digest"] = subscribe

    async def admin(call):
        if call.service == "reload":
            for entry in entries(hass):
                await hass.config_entries.async_reload(entry.entry_id)
        else:
            await manage(hass, call.service, call.data)

    for name, schema in {
        "create_task": {vol.Required("entry_id"): str, **CREATE_FIELDS},
        "update_task": {vol.Required("task"): str, **FIELDS},
        "duplicate_task": {vol.Required("task"): str, vol.Required("name"): TEXT},
        "delete_task": {vol.Required("task"): str},
        "reload": {},
    }.items():
        async_register_admin_service(hass, DOMAIN, name, admin, vol.Schema(schema))

    async def perform(call):
        user_id = call.context.user_id
        user = await hass.auth.async_get_user(user_id) if user_id else None
        targets = call.data.get("entity_id") or [call.data.get("task")]
        resolved = [resolve(hass, ref) for ref in dict.fromkeys(targets)]
        if user_id and any(
            not user
            or not sensor
            or not user.permissions.check_entity(sensor, POLICY_CONTROL)
            for _, _, sensor in resolved
        ):
            raise Unauthorized
        for entry, task, _ in resolved:
            if call.service == "snooze":
                await entry.runtime_data.async_snooze(
                    task.subentry_id, call.data.get("until")
                )
            else:
                await entry.runtime_data.async_mark_serviced(
                    task.subentry_id,
                    **{
                        k: v
                        for k, v in call.data.items()
                        if k not in ("task", "entity_id")
                    },
                )

    target = {
        vol.Exclusive("task", "target"): str,
        vol.Exclusive("entity_id", "target"): cv.entity_ids,
    }
    hass.services.async_register(
        DOMAIN,
        "snooze",
        perform,
        vol.Schema({**target, vol.Optional("until"): cv.datetime}),
    )
    hass.services.async_register(
        DOMAIN,
        "mark_serviced",
        perform,
        vol.Schema(
            {
                **target,
                vol.Optional("note"): str,
                vol.Optional("serviced_at"): cv.datetime,
                vol.Optional("part"): str,
                vol.Optional("cost"): NUMBER,
            }
        ),
    )
