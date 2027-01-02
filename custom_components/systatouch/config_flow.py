"""Configure by private IPv4 address. Session data is never persisted."""

import json
from time import monotonic
from urllib.parse import urlencode

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import DEFAULTS, DOMAIN, LIMITS, installer, protocol
from .curve import LIMITS as CHANGE_LIMITS
from .curve import Change, number

# Keep local tests distinct from user reports. Both suppress the advisory.
DEVICE_TESTED = frozenset({"V2.20 25.01.22"})
COMMUNITY_CONFIRMED = frozenset()
CONFIRMED_SOFTWARE = DEVICE_TESTED | COMMUNITY_CONFIRMED


class SystaTouchFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SystaOptionsFlow()

    async def async_step_systacomfort_ii(self, user_input=None):
        return await self.async_step_user()

    async def async_step_unknown_controller(self, user_input=None):
        return await self.async_step_user()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                host = protocol.local_ip(user_input[CONF_HOST].strip())
                identity = await protocol.identify(host)
            except ValueError:
                errors[CONF_HOST] = "invalid_host"
            except protocol.UnsupportedController as exc:
                report = json.dumps(exc.report, indent=2)
                query = urlencode(
                    {
                        "template": "regler.md",
                        "title": "[Controller] " + exc.report["controller"],
                        "body": "Model / Modell (optional): \n\n```json\n"
                        + report
                        + "\n```\n\nNo personal data or credentials / Keine persönlichen Daten oder Zugangscodes.",
                    }
                )
                return self.async_show_form(
                    step_id=exc.step,
                    data_schema=vol.Schema({}),
                    description_placeholders={
                        "report": report,
                        "issue": "https://github.com/captnrexx-ro/SystaTouch/issues/new?"
                        + query,
                    },
                )
            except (OSError, protocol.DisplayError):
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(identity)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="Compact C", data={CONF_HOST: host}
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
        )


class SystaOptionsFlow(config_entries.OptionsFlowWithReload):
    """Keep one-off changes separate from persistent polling options."""

    async def async_step_init(self, user_input=None):
        errors = {}
        values = DEFAULTS | dict(self.config_entry.options)
        if user_input is not None:
            if user_input.get("fault_setup"):
                return await self.async_step_faults()
            if user_input.get("adjust"):
                access = self.config_entry.runtime_data.access
                if (
                    not access.enabled
                    or access.status != "complete"
                    or not user_input.get("installer_enabled")
                ):
                    return self.async_abort(reason="blocked")
                return await self.async_step_adjust()
            values.update(
                {
                    k: v
                    for k, v in user_input.items()
                    if k not in ("adjust", "fault_setup")
                }
            )
            if values["full_hours"] * 60 < values["boiler_minutes"]:
                errors["full_hours"] = "interval_order"
            else:
                if values.get("installer_enabled"):
                    if not self.config_entry.options.get(
                        "installer_enabled"
                    ) or not self.config_entry.runtime_data.access.config.get(
                        "password"
                    ):
                        self.pending_options = values
                        return await self.async_step_installer()
                else:
                    values.pop("installer_enabled", None)
                return self.async_create_entry(title="", data=values)
        fields = {
            vol.Required(key, default=values[key]): vol.All(
                vol.Coerce(int), vol.Range(min=low, max=high)
            )
            for key, (_, low, high) in LIMITS.items()
        }
        fields[vol.Required("diagnostic_mode", default=values["diagnostic_mode"])] = (
            bool
        )
        fields[
            vol.Optional(
                "installer_enabled", default=values.get("installer_enabled", False)
            )
        ] = bool
        fields[vol.Optional("fault_setup", default=False)] = bool
        if self.config_entry.options.get("installer_enabled"):
            fields[vol.Optional("adjust", default=False)] = bool
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(fields), errors=errors
        )

    async def async_step_faults(self, user_input=None):
        values = dict(self.config_entry.options)
        cfg = values.get("fault_monitor", {})
        if user_input is not None:
            values["fault_monitor"] = dict(user_input)
            return self.async_create_entry(title="", data=values)
        fields = {}
        for key, domain in (("source", "sensor"), ("notify", "notify")):
            fields[
                vol.Optional(
                    key,
                    description={"suggested_value": cfg[key]} if cfg.get(key) else {},
                )
            ] = EntitySelector(EntitySelectorConfig(domain=domain))
        fields[vol.Required("interval", default=cfg.get("interval", 0))] = vol.All(
            vol.Coerce(int), vol.Any(0, vol.Range(min=15, max=1440))
        )
        fields[vol.Required("remind", default=cfg.get("remind", 0))] = vol.All(
            vol.Coerce(int), vol.Range(min=0, max=168)
        )
        for key in ("nt", "recovery", "measurements"):
            fields[vol.Required(key, default=cfg.get(key, False))] = bool
        return self.async_show_form(step_id="faults", data_schema=vol.Schema(fields))

    async def async_step_installer(self, user_input=None):
        errors = {}
        if user_input is not None:
            code = user_input["password"]
            if installer.valid_code(code):
                self.code = code
                self.check = self.hass.async_create_task(self._verify())
                return await self.async_step_check()
            errors["password"] = "invalid_format"
        elif getattr(self, "failure", None):
            errors["base"] = self.failure
        return self.async_show_form(
            step_id="installer",
            data_schema=vol.Schema(
                {
                    vol.Required("password"): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
        )

    async def _verify(self):
        try:
            self.snapshot = await self.config_entry.runtime_data.access.verify(
                self.code
            )
        except installer.AccessError:
            self.failure = "not_verified"
        except installer.RestoreError:
            self.failure = "restore"
        except (protocol.DisplayError, OSError):
            self.failure = "cannot_connect"
        else:
            self.failure = None
        if self.failure:
            self.code = None

    async def async_step_check(self, user_input=None):
        if not self.check.done():
            return self.async_show_progress(
                step_id="check", progress_action="reading", progress_task=self.check
            )
        self.check.result()
        return self.async_show_progress_done(
            next_step_id="installer" if self.failure else "finish"
        )

    async def async_step_finish(self, user_input=None):
        await self.config_entry.runtime_data.access.authorize(self.code, self.snapshot)
        self.code = None
        return self.async_create_entry(title="", data=self.pending_options)

    def version_notice(self):
        """Use the latest system reading without opening another display session."""
        coordinator = self.config_entry.runtime_data
        data = coordinator.data or {}
        version = data.get("software")
        if (
            coordinator.last_update_success
            and "software" not in data.get("restored", ())
            and isinstance(version, str)
            and version in CONFIRMED_SOFTWARE
        ):
            return ""
        if self.hass.config.language.startswith("de"):
            return (
                "**Warnung: Reglerversion nicht bestätigt.** Tasten und Schrittweiten "
                "können abweichen. Ausgangswert notieren und das Ergebnis direkt "
                "am Regler prüfen.\n\n"
            )
        return (
            "**Warning: Unverified controller software.** Buttons and step sizes "
            "may differ. Record the original value and check the result on the "
            "controller.\n\n"
        )

    async def async_step_adjust(self, user_input=None):
        errors = {}
        access = self.config_entry.runtime_data.access
        if not access.data or access.status != "complete":
            return self.async_abort(reason="blocked")
        if user_input is not None:
            field = user_input["field"]
            try:
                self.plan = Change(
                    field, access.data[field], number(user_input["target"])
                )
            except (ValueError, KeyError):
                errors["target"] = "invalid_target"
            else:
                self.expires = monotonic() + 120
                return await self.async_step_confirm_change()
        names = self.labels()
        return self.async_show_form(
            step_id="adjust",
            description_placeholders={"version_notice": self.version_notice()},
            data_schema=vol.Schema(
                {
                    vol.Required("field"): vol.In(
                        {
                            k: f"{names[k]} ({access.data[k]:g} {self.unit(k)})"
                            for k in CHANGE_LIMITS
                        }
                    ),
                    vol.Required("target"): str,
                }
            ),
            errors=errors,
        )

    def labels(self):
        return dict(
            zip(
                CHANGE_LIMITS,
                [
                    "Fußpunkt",
                    "Steilheit",
                    "Heizgrenze Heizbetrieb",
                    "Heizgrenze Absenken",
                    "Vorhaltezeit",
                ]
                if self.hass.config.language.startswith("de")
                else ["Base", "Slope", "Heating limit", "Reduced limit", "Preheat"],
                strict=True,
            )
        )

    def unit(self, key):
        return next(v[3] for v in installer.FIELDS if v[0] == key)

    async def async_step_confirm_change(self, user_input=None):
        plan = self.plan
        if user_input is not None:
            if user_input.get("confirm") is not True or monotonic() > self.expires:
                return self.async_abort(reason="cancelled")
            # A previously confirmed build can become unknown while the form is open.
            if not self.notice_shown and self.version_notice():
                return await self.async_step_confirm_change()
            self.expires = 0
            access = self.config_entry.runtime_data.access
            self.write_task = self.hass.async_create_task(access.apply_change(plan))
            return await self.async_step_writing()
        notice = self.version_notice()
        self.notice_shown = bool(notice)
        return self.async_show_form(
            step_id="confirm_change",
            description_placeholders={
                "version_notice": notice,
                "field": self.labels()[plan.field],
                "old": f"{plan.old:g}",
                "target": f"{plan.target:g}",
                "unit": self.unit(plan.field),
            },
            data_schema=vol.Schema({vol.Required("confirm", default=False): bool}),
        )

    async def async_step_writing(self, user_input=None):
        if not self.write_task.done():
            return self.async_show_progress(
                step_id="writing",
                progress_action="writing",
                progress_task=self.write_task,
            )
        return self.async_show_progress_done(next_step_id="change_result")

    async def async_step_change_result(self, user_input=None):
        return self.async_abort(reason=self.write_task.result())
