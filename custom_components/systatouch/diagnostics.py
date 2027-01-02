"""Minimal diagnostics. Do not export host, identifiers, network or session data."""

from . import DEFAULTS


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    values = coordinator.data or {}
    options = DEFAULTS | dict(entry.options)
    reports = coordinator.reports
    return {
        "installation": {
            "boiler_read_status": coordinator.access.boiler_status,
            "boiler_sampled_at": coordinator.access.config.get("boiler_sample", {}).get(
                "sampled_at"
            ),
            "enabled": coordinator.access.enabled,
            "restore_pending": coordinator.access.needs_restore,
            "diagnosis_active": bool(coordinator.access.expires),
            "status": coordinator.access.status
            if coordinator.access.enabled
            else "disabled",
            "last_read": coordinator.access.config.get("when"),
            "last_failure": coordinator.access.last_failure,
            "retry_pending": coordinator.access.retry_pending,
        },
        "fault_check": {
            "status": coordinator.faults.status,
            "source_configured": bool(coordinator.faults.cfg.get("source")),
            "last_checked": str(coordinator.faults.checked or ""),
        },
        "startup": coordinator.startup,
        "settings": {key: options[key] for key in DEFAULTS},
        **(
            {
                "attempts": reports.get(reports.get("latest"), []),
                "last_failure": reports.get("last_failure"),
                "previous_full": reports.get("full", [])
                if reports.get("latest") == "boiler"
                else [],
                "missing": values.get("missing", []),
            }
            if options["diagnostic_mode"]
            else {}
        ),
        "last_update_success": coordinator.last_update_success,
        "full_retry_pending": coordinator.full_retry_pending,
        "last_complete_full": coordinator.last_complete_full,
        "last_error": type(coordinator.last_exception).__name__
        if not coordinator.last_update_success and coordinator.last_exception
        else None,
        "last_read": str(values.get("last_read", "")),
        "scope": values.get("scope"),
        "last_full": str(values.get("last_full", "")),
        "full_complete": values.get("full_complete"),
        "incomplete_page": values.get("incomplete_page")
        or values.get("full_incomplete_page"),
        "found": sorted(values.keys()),
    }
