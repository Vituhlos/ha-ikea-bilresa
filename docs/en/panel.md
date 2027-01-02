# The BILRESA panel

[README](../../README.md) · [All guides](../README.md) · **English** · [Čeština](../cs/panel.md)

This guide describes the current panel. Version 0.7.0 differs in small things;
for example, a channel with no binding yet offers **Edit binding** there instead of
**Add binding**.

Home Assistant adds an **IKEA BILRESA** entry to the sidebar by default
(administrators only). You can turn the sidebar entry off under **Settings →
Devices & Services → IKEA BILRESA → Configure** while keeping the panel
reachable directly at `/ikea-bilresa`, or hide it per user like any other
panel. It is where you see and set up everything without YAML.

- **Overview.** Every wheel and dual button the integration found, with its
  name, area and the time of its last activity. A banner says when Matter is
  disconnected, when live updates have stopped, or when a binding points to an
  entity that no longer exists.
- **A device's page** has three tabs. *Channels* (a dual button has *Buttons*)
  lists each channel with what every gesture does and on what, and an **Edit
  binding** button (**Add binding** while it has none); a switch on the channel turns it off, and a channel that is
  off does nothing until you turn it back on. *Live test* shows each gesture as
  it is recognised and the action it sent to its target, but only while the tab
  is open. The list of recent gestures gives the result of each. "Home Assistant
  accepted the action" means that it was sent, not that the device carried it
  out. Turning right is the "rotated up" event of the automation triggers,
  turning left is "rotated down". *Diagnostics* is a read-only view of availability, the Matter
  connection, the event source in use and the device link; private Matter
  identifiers are not shown. Wheel diagnostics also offer **Rotation trace**.
  Start recording, reproduce the problem, stop and download the JSON. The
  shared recorder stops accepting rows after five minutes, even if you leave
  the panel; a new recording replaces the old one, so
  while there is one the button asks first. It records activity across
  configured bindings, not only the selected wheel. Stop before changing
  settings; use separate files for different settings. The download replaces
  entity and node identifiers with aliases, but review it before sharing. No
  data are uploaded automatically. A restart or reload of the integration
  discards the in-memory recording. Each `command` row gives the requested
  target and transition. `service_dispatch` and `service_accepted` use
  `command_seq` to identify the original request. A `state` row records what
  Home Assistant received from the entity.
- **The editor** has one section for each gesture: rotation (a wheel only),
  short press, double press, triple press (a wheel only) and hold. Each shows its
  action and its target. The short press also holds the **response**: wait for
  single/double/triple press, run after the first short release, or run on the
  initial press (see [Control bindings](bindings.md#gui-control-bindings-turnkey-control)).
  A response that rules a gesture out says so in that gesture's section instead
  of failing on save. **Save binding** checks the fields and marks any it
  refuses; **Discard** closes an untouched editor at once and asks for a second
  press when there are unsaved changes; **Delete binding** asks to confirm. If
  the binding was changed elsewhere in the meantime, the panel says so instead of
  overwriting it.
- **Handled outside this panel.** If an automation or a script drives a wheel
  channel instead of a binding, turn on this switch on the channel. The panel
  then stops presenting the channel as unfinished. It is a note only: nothing
  is detected or changed, and the channel's events work as before. Turn it off
  to add a binding in the panel.
- **Dial.** Each wheel channel has a number entity (1 to 100) that scrolling
  moves. The *Dial* section sets how far one notch moves it and how much
  turning faster adds; it does not affect the binding.
- **Language and theme.** The panel follows the language chosen in each user's
  own profile (English, Czech or German). A theme that makes the primary buttons
  unreadable can set two variables; see [Troubleshooting](troubleshooting.md).

The panel can be used instead of, or together with, the native flow described in
[control bindings](bindings.md#gui-control-bindings-turnkey-control); both write
the same bindings.
