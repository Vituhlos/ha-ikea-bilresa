# Home Assistant 2027.1: what it changes for this integration

Written 2027-01-02 from Home Assistant 2027.1.0b0 (its code, draft release notes and
frontend 20261230.0). The final release is planned for 2027-01-06. Proposal: only the
part marked *done* is decided.

## What changes

| Area | In 2027.1 | Effect here |
|---|---|---|
| Matter, rotation | Core adds a *Rotary* event entity per wheel group: event `rotation` with `direction` and `steps`, first notch at once ([core #200571](https://github.com/home-assistant/core/pull/200571)). Contributors confirmed it on a real wheel. | Users can automate the wheel without us. Bindings, smoothing, ramps, covers and the panel have no counterpart in core. |
| Matter, buttons | Core adds a standard button entity per button. The old one, *Button (deprecated)*, starts disabled and goes away in 2027.7. | Ours would be a second one on the same device. An automation aimed at the device ran twice (reproduced on 2026.12.4 and 2027.1.0b0). |
| Constants | `ATTR_*` of `light` and `event` are deprecated, removed in 2028.2. | Each use logged a warning naming this integration. |
| Marketplace | Filter by `connectivity` in the manifest; the README is shown in the user's language. | The first is set; the file name for the second is not known yet. |
| Frontend | Dashboards update only affected cards. Custom panels still get a new `hass` on every state change, now through a class called *legacy*. `ha-selector` and the page loader our action editor uses still exist. | Nothing breaks by reading the code. Not opened in a browser. |
| Config entries | Setup errors and unload failures are reported more strictly; `Store` can have an `owner` and is flushed on unload. | Tests pass. `owner` is optional and does not exist in older versions. |
| Matter Server 1.6.2 | Client 1.6.1 to 1.6.2 changes cluster descriptions and log redaction. | Nothing we use. A contributor ran core's wheel test on it. |

## Done in 0.7.0

- Our *press* entities on a Matter device start disabled and are diagnostic from
  2027.1, so a device, area or label target reaches only core's entity. Existing ones
  keep working for automations that name them.
- No deprecated constants; `tests/test_core_constants.py` guards it.
- `"connectivity": ["matter"]` in the manifest.
- The full test suite passes on 2026.8.0, 2026.12.4 and 2027.1.0b0.

## Proposed next, in this order

1. **Check against the final 2027.1** in an isolated Home Assistant with the real core
   Matter integration and a virtual wheel: both sets of entities side by side, one run
   per device automation, upgrade from 0.6.1 and rc.8, and the panel and its action
   editor in a browser. Then pin 2027.1 in CI and update `.github/compat-baseline.json`.
2. **Tell core about the group switch.** When the wheel changes group within 0.5 s of a
   turn, it reports the end of that turn on the new group. Core's handler, run on the
   sequence recorded from a real wheel, counts 18 notches on the old group and 18 more
   on the new one. We fixed the same fault in 0.7.0. *Done:* reported
   2027-01-02 as [core #201163](https://github.com/home-assistant/core/issues/201163).
3. **Explain the choice to users**: core's entity for a simple automation, a binding
   for smooth control, never both for one gesture. Consider a hint in the panel when
   core's entities exist.
4. **Translated README** for the Marketplace once its file naming is documented.
5. **Forms that hide fields** that do not apply (`visible` on a form field, from
   2026.12) for the native binding form; the panel already does it.
6. **Raise the minimum version** when few users are left on old ones. 2027.1 as the
   minimum lets us drop our press entities, with a Repairs notice for automations that
   still name them, and use `Store(owner=...)`. Not before core's entities have been
   in a stable release for a while.

## Not proposed

- Driving bindings from core's rotary entity. It has the group-switch fault, no raw
  press data for holds, and adds a step between the remote and the light.
- Renaming our events to core's `direction` and `steps`. It would break automations.
