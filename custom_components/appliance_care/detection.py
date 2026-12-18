"""Interpret source readings and advance active intervals."""

from math import isfinite

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN

from .const import (
    CONF_ACTIVE_STATES,
    CONF_DETECTION_MODE,
    CONF_POWER_THRESHOLD,
    DEFAULT_POWER_THRESHOLD,
    DETECTION_MODE_STATE,
    DETECTION_MODE_THRESHOLD,
)

IGNORED_STATES = {STATE_UNAVAILABLE, STATE_UNKNOWN, None}


def is_active(state, options):
    """Return activity or None for an unusable sample."""
    if state is None or state.state in IGNORED_STATES:
        return None

    if options.get(CONF_DETECTION_MODE) == DETECTION_MODE_STATE:
        active_states = options.get(CONF_ACTIVE_STATES) or []
        return state.state in active_states

    if options.get(CONF_DETECTION_MODE) == DETECTION_MODE_THRESHOLD:
        try:
            value = float(state.state)
        except (TypeError, ValueError):
            return None
        if not isfinite(value):
            return None
        threshold = float(options.get(CONF_POWER_THRESHOLD, DEFAULT_POWER_THRESHOLD))
        return value > threshold

    return None


def accumulate_runtime(appliance, now):
    """Credit only positive elapsed time within an active interval."""
    elapsed = (now - appliance.last_tick).total_seconds()
    appliance.last_tick = now
    if elapsed <= 0:
        return

    appliance.runtime += elapsed
    appliance.cycle_runtime += elapsed
