/**
 * BILRESA panel — device overview, live activity and binding editor.
 *
 * The landing view is a grid of every wheel. An opened wheel is a Home
 * Assistant subpage: the header carries a back arrow and the device's name, and
 * the page shows Channels (one card per channel or button), Live test and
 * Diagnostics. Two-column content collapses on the width of its own card or
 * page (container queries), not on the window width.
 *
 * This file deliberately stays dependency-free. It uses Home Assistant tokens,
 * authenticated WebSocket commands and textContent only. Binding mutations are
 * narrow, admin-only and revision-checked; the browser never connects to Matter.
 *
 * Accent carries state, never words. Home Assistant's default accent tokens do
 * not pass WCAG AA as normal text on a light card, so labels stay on the primary
 * text colour and state is paired with dots, borders, weight and explicit copy.
 */

const OVERVIEW = "ikea_bilresa/overview";
const OVERVIEW_SUBSCRIBE = "ikea_bilresa/overview/subscribe";
const ACTIVITY_SUBSCRIBE = "ikea_bilresa/activity/subscribe";
const BINDING_SAVE = "ikea_bilresa/binding/save";
const BINDING_DELETE = "ikea_bilresa/binding/delete";
const BINDING_TEST = "ikea_bilresa/binding/test";
const SETTINGS_SAVE = "ikea_bilresa/settings/save";
const TRACE = "ikea_bilresa/trace";
const ACTIVITY_LIMIT = 8;
// The version this script was loaded for (`?v=` of the module URL). A page left
// open across an update keeps running its old script until it is reloaded.
// Why a binding did nothing, for the reasons a person can act on. The first group
// is not a fault: the gesture has no action, and the Live test says just that.
const NO_ACTION_REASONS = new Set([
  "gesture_not_configured",
  "hold_not_configured",
  "short_press_not_configured",
  "target_not_configured",
]);
const SKIP_REASONS = {
  light_is_off: "dispatch_light_is_off",
  light_already_off: "dispatch_light_is_off",
  target_unavailable: "dispatch_target_unavailable",
  invalid_target_range: "dispatch_invalid_range",
};
const SCRIPT_VERSION = new URL(import.meta.url).searchParams.get("v");

const MODE_DOMAINS = {
  brightness: ["light"],
  color_temp: ["light"],
  color: ["light"],
  volume: ["media_player"],
  cover_position: ["cover"],
  cover_tilt: ["cover"],
  temperature: ["climate"],
  fan_speed: ["fan"],
  number: ["number", "input_number"],
};

const DEFAULT_BINDING = {
  mode: "brightness",
  step: 3,
  step_curve: "linear",
  acceleration: 0,
  min_brightness: 1,
  max_brightness: 100,
  max_volume: 100,
  transition: 1,
  click_action: "toggle",
  button_response: "multi_press",
  hold_action: "toggle",
  scenes: [],
};

const DEFAULT_BUTTON_BINDING = {
  click_action: "toggle",
  button_response: "multi_press",
  hold_action: "toggle",
  ramp_direction: "alternate",
};

// The server sends these in the panel config (panel_schema.py), from the same
// table it validates against. This copy only serves a backend older than that.
const FALLBACK_SCHEMA = {
  binding_numbers: {
    step: { min: 1, max: 25, step: 1, unit: "%" },
    acceleration: { min: 0, max: 100, step: 5, unit: "%" },
    min_brightness: { min: 0, max: 50, step: 1, unit: "%" },
    max_brightness: { min: 1, max: 100, step: 1, unit: "%" },
    max_volume: { min: 0, max: 100, step: 1, unit: "%" },
    transition: { min: 0, max: 5, step: 0.1, unit: "s" },
    first_notch_transition: { min: 0, max: 2, step: 0.1, unit: "s" },
    ramp_interval: { min: 0.2, max: 2, step: 0.1, unit: "s" },
    ramp_notches: { min: 1, max: 10, step: 1, unit: null },
    saturation: { min: 0, max: 100, step: 1, unit: "%" },
    on_brightness: { min: 1, max: 100, step: 1, unit: "%" },
    on_kelvin: { min: 1500, max: 9000, step: 50, unit: "K" },
    on_hue: { min: 0, max: 360, step: 1, unit: "°" },
    on_saturation: { min: 0, max: 100, step: 1, unit: "%" },
    on_transition: { min: 0, max: 10, step: 0.1, unit: "s" },
  },
  settings_numbers: {
    step: { min: 1, max: 25, step: 1, unit: null },
    acceleration: { min: 0, max: 100, step: 5, unit: "%" },
  },
  mode_domains: MODE_DOMAINS,
  press_target_domains: ["light", "switch", "script", "scene"],
  gesture_verbs: {
    light: ["toggle", "on", "off"],
    switch: ["toggle", "on", "off"],
    script: ["on", "off", "toggle"],
    scene: ["on"],
  },
  ramp_target_domains: ["light"],
  // A backend older than multi-light bindings stores one target only.
  multi_target_modes: [],
};

// A rotation target is one entity id or, for a multi-light binding, a list.
const targetList = (value) =>
  (Array.isArray(value) ? value : value ? [value] : []).filter(Boolean);

// Material Design Icons remain the standard chrome. Product identity and
// gestures use the separately approved BILRESA / Material Rounded geometry.
const ICON = {
  menu: "M3,6H21V8H3V6M3,11H21V13H3V11M3,16H21V18H3V16Z",
  chevron: "M8.59,16.58L13.17,12L8.59,7.41L10,6L16,12L10,18L8.59,16.58Z",
  back: "M20,11H7.83L13.42,5.41L12,4L4,12L12,20L13.42,18.59L7.83,13H20V11Z",
  check: "M21,7L9,19L3.5,13.5L4.91,12.09L9,16.17L19.59,5.59L21,7Z",
  alert:
    "M13,13H11V7H13M13,17H11V15H13M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2Z",
  arrowUp: "M13,20H11V8L5.5,13.5L4.08,12.08L12,4.16L19.92,12.08L18.5,13.5L13,8V20Z",
  plus: "M19,13H13V19H11V13H5V11H11V5H13V11H19V13Z",
  label:
    "M16,17H5V7H16L19.55,12M17.63,5.84C17.27,5.33 16.67,5 16,5H5A2,2 0 0,0 3,7V17A2,2 0 0,0 5,19H16C16.67,19 17.27,18.66 17.63,18.15L22,12L17.63,5.84Z",
  external: "M5,17.59L15.59,7H9V5H19V15H17V8.41L6.41,19L5,17.59Z",
  arrowDown:
    "M11,4H13V16L18.5,10.5L19.92,11.92L12,19.84L4.08,11.92L5.5,10.5L11,16V4Z",
  trash:
    "M19,4H15.5L14.5,3H9.5L8.5,4H5V6H19M6,19A2,2 0 0,0 8,21H16A2,2 0 0,0 18,19V7H6V19Z",
  remove:
    "M19,6.41L17.59,5L12,10.59L6.41,5L5,6.41L10.59,12L5,17.59L6.41,19L12,13.41L17.59,19L19,17.59L13.41,12L19,6.41Z",
  refresh:
    "M17.65,6.35C16.2,4.9 14.21,4 12,4A8,8 0 0,0 4,12A8,8 0 0,0 12,20C15.73,20 18.84,17.45 19.73,14H17.65C16.83,16.33 14.61,18 12,18A6,6 0 0,1 6,12A6,6 0 0,1 12,6C13.66,6 15.14,6.69 16.22,7.78L13,11H20V4L17.65,6.35Z",
};

const BILRESA_ICON = Object.freeze({
  viewBox: "0 0 24 24",
  path: `M11.3 1.4
    C15.05 1.4 17.65 4.18 17.65 7.9
    V15.5
    C17.65 19.72 15.02 22.35 11.3 22.35
    C7.58 22.35 4.95 19.72 4.95 15.5
    V7.9
    C4.95 4.18 7.55 1.4 11.3 1.4Z
    M11.3 2.65
    C8.27 2.65 6.2 4.95 6.2 7.98
    V15.38
    C6.2 18.85 8.38 21.1 11.3 21.1
    C14.22 21.1 16.4 18.85 16.4 15.38
    V7.98
    C16.4 4.95 14.33 2.65 11.3 2.65Z
    M11 2.1
    A5.2 5.8 0 1 1 11 13.7
    A5.2 5.8 0 1 1 11 2.1Z
    M11 3.2
    A4.1 4.7 0 1 0 11 12.6
    A4.1 4.7 0 1 0 11 3.2Z
    M10.23 16.08
    A0.58 0.58 0 1 1 9.07 16.08
    A0.58 0.58 0 1 1 10.23 16.08Z
    M11.63 16.08
    A0.58 0.58 0 1 1 10.47 16.08
    A0.58 0.58 0 1 1 11.63 16.08Z
    M13.03 16.08
    A0.58 0.58 0 1 1 11.87 16.08
    A0.58 0.58 0 1 1 13.03 16.08Z`,
  secondaryPath: `M13.05 1.35
    C16.45 1.85 18.65 4.55 18.65 8.15
    V15.48
    C18.65 19.28 16.3 21.9 12.95 22.55
    L12.68 21.22
    C14.95 20.75 16.42 18.62 16.42 15.36
    V8
    C16.42 5.1 15.2 2.75 13.05 1.35Z`,
});

const BILRESA_DUAL_BUTTON_ICON = Object.freeze({
  viewBox: "0 0 24 24",
  path: `M11.3 1.4 C15.05 1.4 17.65 4.18 17.65 7.9 V15.5
    C17.65 19.72 15.02 22.35 11.3 22.35 C7.58 22.35 4.95 19.72
    4.95 15.5 V7.9 C4.95 4.18 7.55 1.4 11.3 1.4Z M11.3 2.65
    C8.27 2.65 6.2 4.95 6.2 7.98 V15.38 C6.2 18.85 8.38 21.1
    11.3 21.1 C14.22 21.1 16.4 18.85 16.4 15.38 V7.98 C16.4
    4.95 14.33 2.65 11.3 2.65Z M11.3 4.35 A1.8 1.9 0 1 1
    11.3 8.15 A1.8 1.9 0 1 1 11.3 4.35Z M11.3 5.05 A1.13 1.2
    0 1 0 11.3 7.45 A1.13 1.2 0 1 0 11.3 5.05Z M11.3 12.23
    A0.42 0.42 0 1 1 11.3 13.07 A0.42 0.42 0 1 1 11.3 12.23Z
    M11.3 17.05 A1.23 1.37 0 1 1 11.3 19.79 A1.23 1.37 0 1 1
    11.3 17.05Z M11.3 17.69 A0.64 0.73 0 1 0 11.3 19.15 A0.64
    0.73 0 1 0 11.3 17.69Z`,
  secondaryPath: `M13.05 1.35 C16.45 1.85 18.65 4.55 18.65 8.15
    V15.48 C18.65 19.28 16.3 21.9 12.95 22.55 L12.68 21.22
    C14.95 20.75 16.42 18.62 16.42 15.36 V8 C16.42 5.1 15.2
    2.75 13.05 1.35Z`,
});

const MATERIAL_VIEWBOX = "0 -960 960 960";

// Official Material Symbols Rounded paths. Counts are part of the glyph, so a
// triple press cannot be mistaken for a normal press when labels are skimmed.
const GESTURE_ICON = {
  rotate_left: {
    viewBox: MATERIAL_VIEWBOX,
    path: "M170-478q-21 0-33.5-15t-7.5-35q6-25 16-48t23-45q10-17 29.5-19t34.5 12q9 9 11 22.5t-5 24.5q-10 17-17.5 35.5T208-508q-3 13-14.5 21.5T170-478Zm268 348q0 22-15 34t-35 7q-24-7-47-16.5T295-128q-17-10-19-29.5t12-34.5q9-9 22.5-11t24.5 5q17 10 35.5 17.5T408-168q13 3 21.5 14.5T438-130ZM232-248q-15 14-34.5 12T168-255q-13-23-22.5-46T129-348q-5-20 7-35t34-15q13 0 24 8.5t14 21.5q5 19 12.5 37.5T238-295q7 11 5 25t-11 22ZM567-90q-20 5-34.5-7T518-130q0-13 8.5-24t21.5-14q92-24 151-98.5T758-438q0-117-81.5-198.5T478-718h-8l36 36q11 11 11 28t-11 28q-11 11-28 11t-28-11L346-730q-6-6-8.5-13t-2.5-15q0-8 2.5-15t8.5-13l103-104q12-11 29-11t28 11q12 12 12 29t-11 28l-35 35h6q150 0 255 105t105 255q0 124-76 220T567-90Z",
  },
  rotate_right: {
    viewBox: MATERIAL_VIEWBOX,
    path: "M790-478q-12 0-23.5-8.5T752-508q-5-19-12.5-37.5T722-581q-7-11-5-24.5t11-22.5q15-14 34.5-12t29.5 19q13 22 23 45t16 48q5 20-7.5 35T790-478ZM522-130q0-12 8.5-23.5T552-168q19-5 37.5-12.5T625-198q11-7 24.5-5t22.5 11q14 15 12 34.5T665-128q-23 13-46 22.5T572-89q-20 5-35-7t-15-34Zm206-118q-9-8-11-22t5-25q10-17 17.5-35.5T752-368q3-13 14-21.5t24-8.5q22 0 34 15t7 35q-7 24-16.5 47T792-255q-10 17-29.5 19T728-248ZM393-90q-119-32-195-128t-76-220q0-150 105-255t255-105h6l-35-35q-11-11-11-28t12-29q11-11 28-11t29 11l103 104q6 6 8.5 13t2.5 15q0 8-2.5 15t-8.5 13L510-626q-11 11-28 11t-28-11q-11-11-11-28t11-28l36-36h-8q-117 0-198.5 81.5T202-438q0 97 59 171.5T412-168q13 3 21.5 14t8.5 24q0 21-14.5 33T393-90Z",
  },
  short_press: {
    viewBox: MATERIAL_VIEWBOX,
    path: "M419-80q-28 0-52.5-12T325-126L124-381q-8-9-7-21.5t9-20.5q20-21 48-25t52 11l74 45v-328q0-17 11.5-28.5T340-760q17 0 29 11.5t12 28.5v400q0 23-20.5 34.5T320-286l-36-22 104 133q6 7 14 11t17 4h221q33 0 56.5-23.5T720-240v-160q0-17-11.5-28.5T680-440H501q-17 0-28.5-11.5T461-480q0-17 11.5-28.5T501-520h179q50 0 85 35t35 85v160q0 66-47 113T640-80H419Zm83-260Zm-23-260q-17 0-28.5-11.5T439-640q0-2 5-20 8-14 12-28.5t4-31.5q0-50-35-85t-85-35q-50 0-85 35t-35 85q0 17 4 31.5t12 28.5q3 5 4 10t1 10q0 17-11 28.5T202-600q-11 0-20.5-6T167-621q-13-22-20-47t-7-52q0-83 58.5-141.5T340-920q83 0 141.5 58.5T540-720q0 27-7 52t-20 47q-5 9-14 15t-20 6Z",
  },
  double_press: {
    viewBox: MATERIAL_VIEWBOX,
    path: "M638-600q-17 0-28-11.5T599-640q0-4 5-20 8-14 12-29t4-31q0-20-5.5-39.5T595-794q-6-7-10-15.5t-4-17.5q0-15 10.5-26t25.5-11q13 0 23.5 6.5T659-841q22 25 31.5 56.5T700-720q0 26-6.5 51.5T673-620q-5 9-14.5 14.5T638-600ZM419-80q-28 0-52.5-12T325-126L124-381q-8-9-7-21.5t9-20.5q20-21 48-25t52 11l74 45v-328q0-17 11.5-28.5T340-760q17 0 29 11.5t12 28.5v400q0 23-20.5 34.5T320-286l-36-22 104 133q6 7 14 11t17 4h221q33 0 56.5-23.5T720-240v-160q0-17-11.5-28.5T680-440H501q-17 0-28.5-11.5T461-480q0-17 11.5-28.5T501-520h179q50 0 85 35t35 85v160q0 66-47 113T640-80H419Zm83-260Zm-23-260q-17 0-28.5-11.5T439-640q0-2 5-20 8-14 12-28.5t4-31.5q0-50-35-85t-85-35q-50 0-85 35t-35 85q0 17 4 31.5t12 28.5q3 5 4 10t1 10q0 17-11 28.5T202-600q-11 0-20.5-6T167-621q-13-22-20-47t-7-52q0-83 58.5-141.5T340-920q83 0 141.5 58.5T540-720q0 27-7 52t-20 47q-5 9-14 15t-20 6Z",
  },
  triple_press: {
    viewBox: MATERIAL_VIEWBOX,
    path: "M798-600q-17 0-28-11.5T759-640q0-4 5-20 8-14 12-29t4-31q0-20-5.5-39.5T755-794q-6-7-10-15.5t-4-17.5q0-15 10.5-26t25.5-11q13 0 23.5 6.5T819-841q22 25 31.5 56.5T860-720q0 26-6.5 51.5T833-620q-5 9-14.5 14.5T798-600Zm-160 0q-17 0-28-11.5T599-640q0-4 5-20 8-14 12-29t4-31q0-20-5.5-39.5T595-794q-6-7-10-15.5t-4-17.5q0-15 10.5-26t25.5-11q13 0 23.5 6.5T659-841q22 25 31.5 56.5T700-720q0 26-6.5 51.5T673-620q-5 9-14.5 14.5T638-600ZM419-80q-28 0-52.5-12T325-126L124-381q-8-9-7-21.5t9-20.5q20-21 48-25t52 11l74 45v-328q0-17 11.5-28.5T340-760q17 0 29 11.5t12 28.5v400q0 23-20.5 34.5T320-286l-36-22 104 133q6 7 14 11t17 4h221q33 0 56.5-23.5T720-240v-160q0-17-11.5-28.5T680-440H501q-17 0-28.5-11.5T461-480q0-17 11.5-28.5T501-520h179q50 0 85 35t35 85v160q0 66-47 113T640-80H419Zm83-260Zm-23-260q-17 0-28.5-11.5T439-640q0-2 5-20 8-14 12-28.5t4-31.5q0-50-35-85t-85-35q-50 0-85 35t-35 85q0 17 4 31.5t12 28.5q3 5 4 10t1 10q0 17-11 28.5T202-600q-11 0-20.5-6T167-621q-13-22-20-47t-7-52q0-83 58.5-141.5T340-920q83 0 141.5 58.5T540-720q0 27-7 52t-20 47q-5 9-14 15t-20 6Z",
  },
  hold: {
    viewBox: MATERIAL_VIEWBOX,
    path: "M419-80q-28 0-52.5-12T325-126L124-381q-8-9-7-21.5t9-20.5q20-21 48-25t52 11l74 45v-328q0-17 11.5-28.5T340-760q17 0 29 11.5t12 28.5v400q0 23-20.5 34.5T320-286l-36-22 104 133q6 7 14 11t17 4h221q33 0 56.5-23.5T720-240v-160q0-17-11.5-28.5T680-440H501q-17 0-28.5-11.5T461-480q0-17 11.5-28.5T501-520h179q50 0 85 35t35 85v160q0 66-47 113T640-80H419Zm83-260ZM340-820q-42 0-71 29t-29 71v136q0 12-11 17.5t-20-2.5q-32-28-50.5-67T140-720q0-83 58.5-141.5T340-920q83 0 141.5 58.5T540-720q0 45-18 83.5T472-570q-9 8-20 3t-11-18v-135q0-42-30-71t-71-29Z",
  },
};

const STYLES = `
  :host {
    display: block;
    --_bg: var(--primary-background-color, #fafafa);
    --_card: var(--ha-card-background, var(--card-background-color, #fff));
    --_border: var(--ha-card-border-color, var(--divider-color, #e0e0e0));
    --_radius: var(--ha-card-border-radius, var(--ha-border-radius-lg, 12px));
    --_ink: var(--primary-text-color, #212121);
    --_ink-dim: var(--secondary-text-color, #727272);
    --_divider: var(--divider-color, rgba(0, 0, 0, 0.12));
    --_surface-subtle: var(
      --secondary-background-color,
      color-mix(in srgb, var(--_ink) 4%, var(--_card))
    );
    --_selected: var(
      --secondary-background-color,
      color-mix(in srgb, var(--_ink) 8%, var(--_card))
    );
    --_space-1: var(--ha-space-1, 4px);
    --_space-2: var(--ha-space-2, 8px);
    --_space-3: var(--ha-space-3, 12px);
    --_space-4: var(--ha-space-4, 16px);
    --_space-5: var(--ha-space-5, 20px);
    --_space-6: var(--ha-space-6, 24px);
    --_space-8: var(--ha-space-8, 32px);
    --_space-10: var(--ha-space-10, 40px);
    --_font: var(--ha-font-family-body, Roboto, Noto, sans-serif);
    --_fast: var(--ha-animation-duration-fast, 120ms);
    --_ease-out: cubic-bezier(0.16, 1, 0.3, 1);
    --_overview-max: 1120px;
    /* The detail needs the same ceiling as the overview. Without it a 1650px
       window drags a fact's label and value ~600px apart. */
    --_detail-max: 880px;
    /* The icon colour clears the 3:1 non-text bar where a word would not.
       A theme that sets the icon colour and the primary text colour to one
       colour (visionOS does) leaves a filled control with a label the colour
       of its fill, and cannot change either variable without recolouring the
       rest of Home Assistant, so the panel has two of its own. */
    --_accent: var(--bilresa-accent, var(--state-icon-color, #44739e));
    /* The label on a control filled with the accent. Where the theme's pair
       would be unreadable, the panel picks black or white itself (see
       _readableLabel); the panel's own variable still wins. */
    --_on-accent: var(
      --bilresa-on-accent,
      var(--_on-accent-auto, var(--text-primary-color, #fff))
    );

    /* A theme may inset the whole panel (padding on the element that hosts
       it). Measured in _fitFrame, so the header sticks where it already sits
       instead of travelling across the inset first. */
    --_frame-start: 0px;
    --_frame-end: 0px;
    /* The bar starts below the larger of the theme's inset and the notch. */
    --_top: calc(56px + max(env(safe-area-inset-top, 0px), var(--_frame-start)));
    min-block-size: calc(100vh - var(--_frame-start) - var(--_frame-end));
    min-block-size: calc(100dvh - var(--_frame-start) - var(--_frame-end));
    background: var(--_bg);
    color: var(--_ink);
    font-family: var(--_font);
  }

  *, *::before, *::after { box-sizing: border-box; }

  /* The 56px bar sits below the notch. The theme's inset above the panel
     already clears part of it, so only the rest is added: summing both put
     the bar a notch too low. A border-box header would consume the
     clearance and put the exit control under the notch. */
  header {
    position: sticky;
    inset-block-start: var(--_frame-start);
    z-index: 2;
    display: flex;
    align-items: center;
    gap: var(--_space-2);
    box-sizing: content-box;
    block-size: 56px;
    padding-block: max(0px, calc(env(safe-area-inset-top, 0px) - var(--_frame-start))) 0;
    padding-inline:
      max(var(--_space-1), env(safe-area-inset-left, 0px))
      max(var(--_space-4), env(safe-area-inset-right, 0px));
    background: var(--app-header-background-color, var(--primary-color, #03a9f4));
    color: var(--app-header-text-color, var(--text-primary-color, #fff));
  }
  /* Paints the theme's inset above the bar in the bar's own colour, so the
     header reaches the top edge instead of showing the page colour above it,
     and the page does not scroll through that strip. Zero height when the
     panel is not inset. */
  header::before {
    content: "";
    position: absolute;
    inset-inline: 0;
    inset-block-end: 100%;
    block-size: var(--_frame-start);
    background: inherit;
  }
  header h1 {
    margin: 0;
    font-size: var(--ha-font-size-xl, 20px);
    font-weight: var(--ha-font-weight-normal, 400);
    line-height: var(--ha-line-height-condensed, 1.2);
  }
  header h1:first-child { padding-inline-start: var(--_space-3); }

  button { font-family: inherit; }
  button:focus-visible {
    outline: 2px solid var(--_ink);
    outline-offset: 2px;
  }
  summary:focus-visible {
    outline: 2px solid var(--_ink);
    outline-offset: -3px;
  }

  .icon-button {
    flex: 0 0 auto;
    inline-size: 48px;
    block-size: 48px;
    display: grid;
    place-items: center;
    padding: 0;
    border: 0;
    border-radius: 50%;
    background: transparent;
    color: inherit;
    cursor: pointer;
  }
  .icon-button:hover { background: rgba(255, 255, 255, 0.12); }
  .icon-button:focus-visible {
    outline-color: var(--_ink);
    outline-offset: -4px;
    background: var(--_card);
    color: var(--_ink);
  }
  .icon-button svg { inline-size: 24px; block-size: 24px; fill: currentColor; }

  main {
    padding-block: var(--_space-6) max(var(--_space-6), env(safe-area-inset-bottom, 0px));
    padding-inline:
      max(var(--_space-6), env(safe-area-inset-left, 0px))
      max(var(--_space-6), env(safe-area-inset-right, 0px));
  }
  @media (max-width: 600px) {
    main {
      padding-inline:
        max(var(--_space-4), env(safe-area-inset-left, 0px))
        max(var(--_space-4), env(safe-area-inset-right, 0px));
    }
  }

  .overview-head { margin-block-end: var(--_space-6); }
  .overview-head h1 {
    margin: 0;
    font-size: var(--ha-font-size-3xl, 30px);
    font-weight: var(--ha-font-weight-normal, 400);
    line-height: var(--ha-line-height-condensed, 1.2);
  }
  .summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--_space-3) var(--_space-5);
    margin-block-end: var(--_space-4);
    font-size: var(--ha-font-size-m, 14px);
  }
  .summary-item {
    display: inline-flex;
    align-items: center;
    gap: var(--_space-2);
    color: var(--_ink);
    white-space: nowrap;
  }

  .overview {
    max-inline-size: var(--_overview-max);
    margin-inline: auto;
  }

  .banner {
    display: flex;
    align-items: flex-start;
    gap: var(--_space-3);
    margin-block-end: var(--_space-4);
    padding: var(--_space-3) var(--_space-4);
    border: var(--ha-card-border-width, 1px) solid var(--_border);
    border-radius: var(--_radius);
    background: var(--_card);
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
    line-height: var(--ha-line-height-normal, 1.6);
  }
  .banner svg {
    flex: 0 0 auto;
    inline-size: 20px;
    block-size: 20px;
    margin-block-start: 2px;
    fill: currentColor;
  }

  .grid {
    display: grid;
    gap: var(--_space-4);
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 400px), 1fr));
  }

  .wheel {
    display: flex;
    flex-direction: column;
    inline-size: 100%;
    overflow: hidden;
    padding: 0;
    border: var(--ha-card-border-width, 1px) solid var(--_border);
    border-radius: var(--_radius);
    background: var(--_card);
    box-shadow: var(--ha-card-box-shadow, none);
    color: inherit;
    font: inherit;
    text-align: start;
    cursor: pointer;
    transition: border-color var(--_fast) var(--_ease-out);
  }
  /* One signal per element. The old rule swung the hairline to full ink and
     shifted the surface at the same time, which reads as a flash. */
  @media (hover: hover) {
    .wheel:hover { border-color: var(--_accent); }
  }

  .wheel-head {
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    min-block-size: 88px;
    padding: var(--_space-5) var(--_space-6);
  }
  .wheel-names { flex: 1 1 auto; min-inline-size: 0; }
  /* The BILRESA glyph draws with currentColor (outline + dots), so it is
     coloured via the color property, not fill. */
  .device-glyph {
    flex: 0 0 auto;
    inline-size: 32px;
    block-size: 32px;
    color: var(--_accent);
    fill: currentColor;
  }
  .device-glyph .secondary-path { opacity: 0.32; }
  .wheel-name {
    display: block;
    min-inline-size: 0;
    overflow-wrap: anywhere;
    font-size: var(--ha-font-size-xl, 20px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: var(--ha-line-height-condensed, 1.2);
  }
  .wheel-sub {
    display: block;
    margin-block-start: var(--_space-2);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }

  .status {
    display: inline-flex;
    align-items: center;
    gap: var(--_space-2);
    margin-inline-start: auto;
    flex: 0 0 auto;
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
  }
  .dot {
    inline-size: 8px;
    block-size: 8px;
    flex: 0 0 auto;
    border-radius: 50%;
    background: var(--_ink-dim);
  }
  .dot[data-state="connected"],
  .dot[data-state="success"] { background: var(--success-color, #43a047); }
  .dot[data-state="unavailable"],
  .dot[data-state="failed"] { background: var(--_ink-dim); }
  .dot[data-state="unknown"] {
    border: 2px solid var(--_ink-dim);
    background: transparent;
  }

  .channels {
    display: block;
    border-block-start: 1px solid var(--_divider);
  }
  .channel {
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    min-block-size: 64px;
    padding: var(--_space-3) var(--_space-6);
    border-block-end: 1px solid var(--_divider);
    background: var(--_card);
  }
  .channel:last-child { border-block-end: 0; }
  .channel-n {
    flex: 0 0 auto;
    inline-size: 28px;
    block-size: 28px;
    display: grid;
    place-items: center;
    border-radius: 50%;
    background: color-mix(in srgb, var(--_ink) 16%, var(--_card));
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .channel-text { min-inline-size: 0; flex: 1; }
  .channel-primary,
  .channel-secondary {
    display: block;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .channel-primary {
    font-size: var(--ha-font-size-l, 16px);
    line-height: var(--ha-line-height-condensed, 1.2);
  }
  .channel-secondary {
    margin-block-start: var(--_space-1);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }
  /* Dimmed, not italic: HA never italicises a state, and an italic label is a
     reliable generated-UI tell. --_ink-dim clears AA; --disabled-text-color
     does not (2.8:1) and must not be used to say "empty". */
  .channel[data-state="empty"] .channel-primary { color: var(--_ink-dim); }
  .channel-warn,
  .wheel-open {
    flex: 0 0 auto;
    inline-size: 20px;
    block-size: 20px;
    fill: var(--_ink);
  }
  .channel-warn { fill: var(--error-color, var(--_ink)); }


  .detail-inner { inline-size: min(100%, var(--_detail-max)); }
  /* The container the live test and diagnostics measure; each channel card is
     its own, nearer container. */
  .detail-inner.subpage { margin-inline: auto; container-type: inline-size; }
  .subpage-meta {
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    margin-block-end: var(--_space-2);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }
  .subpage-glyph {
    flex: 0 0 auto;
    inline-size: 32px;
    block-size: 32px;
    color: var(--_accent);
    fill: currentColor;
  }
  .subpage-meta-copy { flex: 1 1 auto; min-inline-size: 0; }
  .control-stack { display: grid; gap: var(--_space-4); }
  /* A link to a tool by someone else, in the device's info row above the tabs.
     Outlined, not filled, so it does not read as one more control: a tinted
     round icon, two lines and an arrow out, all one link. It sits at the right
     end of the row and drops under the info text, full width, in a narrow pane. */
  .resource-link {
    display: grid;
    flex: 0 1 auto;
    grid-template-columns: auto minmax(0, 1fr) auto;
    align-items: center;
    gap: var(--_space-3);
    max-inline-size: 380px;
    padding: var(--_space-2) var(--_space-4);
    border: var(--ha-card-border-width, 1px) solid
      color-mix(in srgb, var(--_ink) 18%, transparent);
    border-radius: var(--_radius);
    background: transparent;
    color: var(--_ink);
    text-decoration: none;
    transition:
      background var(--_fast) var(--_ease-out),
      border-color var(--_fast) var(--_ease-out);
  }
  .resource-badge {
    inline-size: 32px;
    block-size: 32px;
    display: grid;
    place-items: center;
    border-radius: 50%;
    background: color-mix(in srgb, var(--_accent) 14%, transparent);
  }
  .resource-icon { inline-size: 20px; block-size: 20px; fill: var(--_accent); }
  .resource-open { inline-size: 20px; block-size: 20px; fill: var(--_ink-dim); }
  .resource-copy { display: grid; gap: 2px; min-inline-size: 0; }
  .resource-title { font-weight: var(--ha-font-weight-medium, 500); }
  .resource-note { color: var(--_ink-dim); font-size: var(--ha-font-size-s, 13px); }
  @media (hover: hover) {
    .resource-link:hover { background: var(--_selected); border-color: var(--_ink-dim); }
    .resource-link:hover .resource-open { fill: var(--_ink); }
  }
  .resource-link:active { background: var(--_selected); }
  .resource-link:focus-visible {
    outline: 2px solid var(--_ink);
    outline-offset: 2px;
  }
  @media (prefers-reduced-motion: reduce) {
    .resource-link { transition: none; }
  }
  /* A narrow pane: the info text keeps its line and the card becomes a slim row
     under it. "Opens in a new window" stays for a screen reader but is not
     drawn, so the row is one title and one short line. */
  @container (max-width: 560px) {
    .subpage-meta { flex-wrap: wrap; }
    .resource-link { flex: 1 1 100%; max-inline-size: none; }
    .resource-new {
      position: absolute;
      inline-size: 1px;
      block-size: 1px;
      overflow: hidden;
      clip-path: inset(50%);
      white-space: nowrap;
    }
  }
  .control-card {
    --_card-pad: var(--_space-6);
    /* Scrolled to, the card's title clears the sticky header. */
    scroll-margin-block-start: calc(var(--_top) + var(--_space-4));
    min-inline-size: 0;
    container-type: inline-size;
    padding: var(--_card-pad);
    border: var(--ha-card-border-width, 1px) solid var(--_border);
    border-radius: var(--_radius);
    background: var(--_card);
    box-shadow: var(--ha-card-box-shadow, none);
  }
  .channel-detail-tools {
    display: flex;
    flex: 0 0 auto;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: var(--_space-3);
  }
  .channel-switch {
    display: inline-flex;
    align-items: center;
    gap: var(--_space-2);
  }
  .channel-switch ha-selector { display: block; }
  .channel-leds { display: inline-flex; gap: var(--_space-1); }
  .channel-led {
    inline-size: 8px;
    block-size: 8px;
    border-radius: 50%;
    background: color-mix(in srgb, var(--_ink) 22%, transparent);
  }
  .channel-led[data-on="true"] { background: var(--_accent); }
  .button-halves { flex: 0 0 auto; block-size: 22px; inline-size: auto; }
  .button-dot { fill: var(--_accent); }
  .button-line {
    fill: none;
    stroke: var(--_ink-dim);
    stroke-width: 1.5px;
    vector-effect: non-scaling-stroke;
  }
  .header-actions { display: grid; }
  /* Both states fill the cell, so the two read as one control of one width. */
  .header-actions > * { grid-area: 1 / 1; }
  .header-editing .action-button { flex: 1 1 auto; }
  .header-actions > [data-hidden="true"] { visibility: hidden; }
  .header-editing { display: flex; align-items: center; gap: var(--_space-1); }
  .channel-detail[data-state="empty"] .channel-detail-summary { color: var(--_ink-dim); }
  /* A card with nothing configured is one line high, not a poster. */
  .channel-detail[data-state="empty"]:not([data-editing="true"]) .channel-detail-head {
    margin-block-end: 0;
  }
  .channel-action:last-child { border-block-end: 0; }
  .detail-meta {
    margin-block-start: var(--_space-2);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }
  .detail-meta-part + .detail-meta-part::before { content: " · "; }

  /* overflow-x: auto keeps a long translation from pushing the page sideways,
     but it costs more than it looks: the moment one axis is not visible, the
     other's visible computes to auto too, so this box scrolls in BOTH axes
     whether or not we asked for it. Anything that overhangs it vertically then
     becomes a scrollbar or gets clipped. Hence the rule below is painted inside
     as a shadow rather than hung off the border edge, the underline sits at 0
     rather than -1px, and the tabs' focus ring is inset. */
  .tabs {
    display: flex;
    gap: var(--_space-6);
    overflow-x: auto;
    margin-block: var(--_space-5) var(--_space-6);
    box-shadow: inset 0 -1px 0 var(--_divider);
  }
  .tab {
    position: relative;
    min-block-size: 48px;
    flex: 0 0 auto;
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    white-space: nowrap;
    cursor: pointer;
    transition: color var(--_fast) var(--_ease-out);
  }
  /* A tab fills the scroll container's height exactly, so an outset ring would
     be clipped top and bottom. Inset, it is whole. */
  .tab:focus-visible { outline-offset: -2px; }
  .tab[aria-selected="true"] { color: var(--_ink); }
  .tab[aria-selected="true"]::after {
    content: "";
    position: absolute;
    inset-inline: 0;
    inset-block-end: 0;
    block-size: 3px;
    background: var(--_accent);
  }
  .tab-panel { min-inline-size: 0; }

  /* The tab IS the heading. A second heading repeating it is a wasted storey,
     so only the explanatory line survives here. */
  .section-head { margin-block-end: var(--_space-5); }
  .section-head p {
    max-inline-size: 56ch;
    margin: 0;
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
    line-height: var(--ha-line-height-normal, 1.6);
  }

  .diagnostic-grid,
  .live-layout {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--_space-4);
  }

  /* A sibling card to the channel cards, not a form floating on the page
     background, and never nested inside one (PANEL_DESIGN.md). */
  .settings-section {
    margin-block-start: var(--_space-4);
    padding: var(--_space-6);
    border: var(--ha-card-border-width, 1px) solid var(--_border);
    border-radius: var(--_radius);
    background: var(--_card);
    box-shadow: var(--ha-card-box-shadow, none);
  }
  .settings-title {
    margin: 0;
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: var(--ha-line-height-condensed, 1.2);
  }
  .settings-intro {
    max-inline-size: 70ch;
    margin: var(--_space-2) 0 var(--_space-4);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
    line-height: var(--ha-line-height-normal, 1.6);
  }
  .settings-toggles {
    display: flex;
    flex-wrap: wrap;
    gap: 0 var(--_space-8);
  }
  .settings-toggles ha-selector { min-inline-size: 200px; }
  .settings-toggle {
    display: flex;
    align-items: center;
    gap: var(--_space-2);
    min-block-size: 44px;
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
    cursor: pointer;
  }
  .settings-toggle input {
    inline-size: 18px;
    block-size: 18px;
    margin: 0;
    accent-color: var(--_accent);
    cursor: pointer;
  }
  /* A setting of its own, below the channel's facts: the switch sits beside
     its action label and the explanation directly under it, left-aligned, so
     it reads as one control and not as another status line. */
  .channel-external {
    margin-block-start: var(--_space-4);
    padding-block-start: var(--_space-3);
    border-block-start: 1px solid var(--_border);
  }
  /* A note, so smaller than the channel's own switch above it. */
  .channel-external .switch-row {
    --ha-switch-size: 18px;
    --ha-switch-width: 36px;
    --ha-switch-thumb-size: 12px;
  }
  .channel-external .switch-row > span { color: var(--_ink-dim); }
  .channel-external .field-help { margin-block: 0; }
  .switch-row {
    display: inline-flex;
    align-items: center;
    gap: var(--_space-3);
    min-block-size: 44px;
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
    cursor: pointer;
  }
  .switch-row input {
    inline-size: 18px;
    block-size: 18px;
    margin: 0;
    accent-color: var(--_accent);
    cursor: pointer;
  }
  .switch-row input:focus-visible {
    outline: 2px solid var(--_accent);
    outline-offset: 2px;
  }
  /* Home Assistant's switch stacks its row over an unused hint. */
  ha-switch.switch-row {
    flex-direction: column;
    align-items: flex-start;
    justify-content: center;
  }
  .switch-row::part(base) { align-items: center; gap: var(--_space-3); }
  .switch-row::part(label) { margin: 0; line-height: var(--ha-line-height-normal, 1.6); }
  /* "Active" reads before its switch, and a detail only a screen reader gets. */
  .switch-row[data-label-first="true"] { color: var(--_ink-dim); }
  .switch-row[data-label-first="true"]:not(ha-switch),
  .switch-row[data-label-first="true"]::part(base) { flex-direction: row-reverse; }
  .switch-detail {
    position: absolute;
    inline-size: 1px;
    block-size: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
  .binding-form:focus { outline: none; }
  .settings-toggle input:focus-visible {
    outline: 2px solid var(--_accent);
    outline-offset: 2px;
  }
  /* Stacked and bounded: two sliders side by side stretched across the card
     read as one long bar each. */
  .settings-grid {
    max-inline-size: 520px;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: var(--_space-6);
  }
  .settings-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--_space-4);
    margin-block-start: var(--_space-6);
  }
  .settings-message {
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }
  .channel-detail-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: var(--_space-6);
    margin-block-end: var(--_space-6);
  }
  .channel-detail-copy { min-inline-size: 0; }
  .channel-detail-title {
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    font-size: var(--ha-font-size-xl, 20px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: var(--ha-line-height-condensed, 1.2);
  }
  .channel-detail-summary {
    margin-block-start: var(--_space-2);
    overflow-wrap: anywhere;
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }
  .channel-detail[data-state="warning"] .channel-detail-summary {
    color: var(--_ink);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  /* A ledger, not a stack of cards: hairlines carry the rhythm. */
  /* Edge to edge, as the editor's lines. */
  .channel-action-list {
    margin: 0 calc(-1 * var(--_card-pad, 0px));
    padding: 0;
    border-block-start: 1px solid var(--_divider);
    list-style: none;
  }
  /* Fixed shares of the card, not content-sized tracks: every card is as wide
     as the next, so the dots between action and target line up across all
     channels, and a card without targets keeps the same columns. */
  .channel-action {
    display: grid;
    grid-template-columns: minmax(180px, 0.65fr) minmax(0, 0.5fr) 1.5em minmax(0, 1fr);
    column-gap: 0;
    align-items: center;
    min-inline-size: 0;
    padding: var(--_space-4) var(--_card-pad, 0px);
    border-block-end: 1px solid var(--_divider);
  }
  /* Action against the dot, target from it: one phrase, the dot its axis. */
  .channel-action-value:not(.channel-action-target) { text-align: end; }
  .channel-action-dot {
    text-align: center;
    color: var(--_ink-dim);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .channel-action-label {
    padding-inline-end: var(--_space-6);
    min-inline-size: 0;
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
    line-height: var(--ha-line-height-normal, 1.4);
  }
  .gesture-glyph {
    flex: 0 0 auto;
    inline-size: 24px;
    block-size: 24px;
    color: var(--_accent);
    fill: currentColor;
  }
  .gesture-glyph-pair {
    display: inline-flex;
    flex: 0 0 auto;
    align-items: center;
    gap: var(--_space-1);
  }
  /* The mark for a release: where a hold ends. */
  .gesture-sequence-end {
    flex: 0 0 auto;
    inline-size: 8px;
    block-size: 8px;
    border: 2px solid var(--_accent);
    border-radius: 50%;
    background: var(--_card);
  }
  .channel-action-value {
    min-inline-size: 0;
    overflow-wrap: anywhere;
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    line-height: var(--ha-line-height-normal, 1.45);
  }
  .channel-action[data-state="empty"] .channel-action-value {
    color: var(--_ink-dim);
    font-weight: var(--ha-font-weight-normal, 400);
  }
  .control-off-note { color: var(--_ink); }
  .control-off-note strong {
    color: var(--_ink);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  /* What the channel would do fades and loses its colour; the note saying it
     is off, the switch and the editor stay as they are. */
  .control-card[data-state="off"] .channel-detail-title,
  .control-card[data-state="off"] .channel-action-list {
    opacity: 0.4;
    filter: grayscale(1);
  }
  .channel-action-target .channel-warn {
    inline-size: 18px;
    block-size: 18px;
    margin-inline-end: var(--_space-1);
    vertical-align: text-bottom;
  }
  /* The footer's line spans the card like every other line in the editor. */
  .channel-detail .form-actions,
  .channel-detail .binding-form > .delete-confirm {
    margin-inline: calc(-1 * var(--_card-pad));
    padding-inline: var(--_card-pad);
  }
  .channel-detail .binding-form {
    margin-inline: calc(-1 * var(--_card-pad));
    padding: var(--_space-4) var(--_card-pad) 0;
    border-block-start: 1px solid var(--_divider);
  }
  .detail-card {
    min-inline-size: 0;
    border: var(--ha-card-border-width, 1px) solid var(--_border);
    border-radius: var(--_radius);
    background: var(--_card);
    box-shadow: var(--ha-card-box-shadow, none);
  }
  .detail-card h4 {
    margin: 0;
    padding: var(--_space-4);
    border-block-end: 1px solid var(--_divider);
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  /* A group of facts is a section, not a card: heading on the page, hairlines
     between rows. The bordered-box-per-group was the card-in-card tell. */
  .diagnostic-section {
    min-inline-size: 0;
    margin-block-start: var(--_space-6);
  }
  .diagnostic-section h4 {
    margin: 0 0 var(--_space-2);
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  /* A running trace must not look like a stopped one. */
  .facts dd[data-state="recording"] {
    font-weight: 600;
  }
  .facts dd[data-state="recording"]::before {
    content: "\\25CF\\00a0";
    color: var(--error-color, #db4437);
  }
  .facts {
    margin: 0;
    padding: 0;
    border-block-start: 1px solid var(--_divider);
  }
  .fact {
    display: grid;
    grid-template-columns: minmax(180px, 0.6fr) minmax(0, 1.4fr);
    gap: var(--_space-6);
    padding-block: var(--_space-3);
    border-block-end: 1px solid var(--_divider);
  }
  .fact dt { color: var(--_ink-dim); font-size: var(--ha-font-size-m, 14px); }
  .fact dd {
    min-inline-size: 0;
    margin: 0;
    justify-self: end;
    overflow-wrap: anywhere;
    text-align: end;
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    font-variant-numeric: tabular-nums;
  }
  .fact dd[data-state="warning"] { font-weight: var(--ha-font-weight-medium, 500); }

  .card-actions,
  .form-actions,
  .test-actions,
  .delete-confirm {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--_space-2);
    padding: var(--_space-3) var(--_space-4);
    border-block-start: 1px solid var(--_divider);
  }
  .action-button {
    min-block-size: 44px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: var(--_space-2);
    padding-inline: var(--_space-4);
    border: 1px solid var(--_border);
    border-radius: var(--ha-border-radius-md, 8px);
    background: transparent;
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    white-space: nowrap;
    cursor: pointer;
    transition:
      background-color var(--_fast) var(--_ease-out),
      border-color var(--_fast) var(--_ease-out);
  }
  @media (hover: hover) {
    .action-button:hover { border-color: var(--_ink-dim); background: var(--_selected); }
  }
  /* The press is the one animation the panel owes a user: without it a click
     has no acknowledgement until the network answers. */
  .action-button:active { transform: translateY(1px); }
  .action-button svg { inline-size: 18px; block-size: 18px; fill: currentColor; }
  .action-button[data-primary="true"] {
    border-color: var(--_accent);
    background: var(--_accent);
    color: var(--_on-accent);
  }
  .action-button[data-danger="true"] {
    border-color: var(--error-color, var(--_ink));
  }
  .action-button[data-danger="true"] svg { fill: var(--error-color, currentColor); }
  .action-button[data-apart="true"] {
    margin-inline-start: auto;
    border-color: transparent;
  }
  .action-button:disabled { cursor: wait; opacity: 0.65; }
  .action-button:disabled:active { transform: none; }

  .binding-form {
    display: grid;
    gap: var(--_space-4);
    padding: var(--_space-4);
  }
  .form-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--_space-4);
  }
  .form-sections {
    display: grid;
    gap: var(--_space-4);
  }
  /* A hairline between groups, never a box around each one: the editor already
     sits on a card, and nesting cards is what made this panel read as a form
     builder rather than a control surface. The line runs from card edge to
     card edge, as between Home Assistant's blueprint input sections, so it
     outranks the shorter lines of a scene list inside one group. */
  .form-section + .form-section {
    margin-inline: calc(-1 * var(--_card-pad, 0px));
    padding-inline: var(--_card-pad, 0px);
    border-block-start: 1px solid var(--_divider);
    padding-block-start: var(--_space-4);
  }
  .form-section-title {
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    margin: 0 0 var(--_space-3);
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
    color: var(--_ink);
  }
  .field {
    min-inline-size: 0;
    display: grid;
    align-content: start;
    gap: var(--_space-1);
  }
  .field[data-wide="true"] { grid-column: 1 / -1; }
  .field-stack {
    display: grid;
    align-content: start;
    gap: var(--_space-4);
    min-inline-size: 0;
  }
  .field label,
  .field-label {
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  [data-actions] ha-selector { display: block; }
  .actions-form { display: grid; gap: 12px; }
  .actions-row {
    display: grid;
    gap: 8px;
    padding: 12px;
    border: 1px solid var(--divider-color, #ddd);
    border-radius: 8px;
  }
  .actions-fields { display: grid; gap: 8px; }
  .actions-form input,
  .actions-form textarea {
    box-sizing: border-box;
    inline-size: 100%;
    font: inherit;
  }
  .actions-form textarea {
    min-block-size: 72px;
    font-family: var(--code-font-family, monospace);
  }
  .field ha-selector { display: block; }
  /* Matches the label Home Assistant's entity picker and slider draw above
     their box: same type, same 8 px to the box (4 px here plus the gap). */
  .selector-label {
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-normal, 400);
    line-height: 16px;
    margin-block-end: var(--_space-1);
  }
  .number-input {
    display: flex;
    align-items: center;
    gap: var(--_space-2);
  }
  .number-unit {
    flex: 0 0 auto;
    min-inline-size: 2ch;
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }
  .scene-list {
    margin: var(--_space-1) 0 var(--_space-2);
    padding: 0;
    border-block-start: 1px solid var(--_divider);
    list-style: none;
  }
  .scene-item {
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    min-block-size: 48px;
    border-block-end: 1px solid var(--_divider);
  }
  .scene-order {
    flex: 0 0 auto;
    min-inline-size: 2ch;
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
    font-variant-numeric: tabular-nums;
    text-align: end;
  }
  .scene-name {
    flex: 1 1 auto;
    min-inline-size: 0;
    overflow-wrap: anywhere;
    font-size: var(--ha-font-size-m, 14px);
  }
  .scene-controls { display: inline-flex; flex: 0 0 auto; }
  .scene-button {
    inline-size: 44px;
    block-size: 44px;
    color: var(--_ink-dim);
  }
  @media (hover: hover) {
    .scene-button:not(:disabled):hover { background: var(--_selected); }
  }
  .scene-button svg { inline-size: 20px; block-size: 20px; fill: currentColor; }
  .discard-button { display: inline-grid; }
  .discard-button > span { grid-area: 1 / 1; }
  .discard-button > [data-hidden="true"] { visibility: hidden; }
  /* Armed: one more press throws the changes away. White on the error colour
     is short of 4.5:1, so the colour is a tint and a ring, not the ground. */
  .discard-button[data-armed="true"] {
    border-color: var(--error-color, #db4437);
    background: color-mix(in srgb, var(--error-color, #db4437) 16%, var(--_card));
    box-shadow: inset 0 0 0 1px var(--error-color, #db4437);
  }
  .scene-button:disabled { opacity: 0.35; cursor: default; }
  .scene-add { display: grid; gap: var(--_space-1); }
  .scene-add-row { padding-block: var(--_space-2) 0; border-block-end: 0; }
  .scene-add-row > * { flex: 1 1 auto; }
  .field input,
  .field select {
    min-inline-size: 0;
    inline-size: 100%;
    min-block-size: 44px;
    padding: var(--_space-2) var(--_space-3);
    border: 1px solid var(--_border);
    border-radius: var(--ha-border-radius-md, 8px);
    background: var(--_card);
    color: var(--_ink);
    font: inherit;
  }
  .field input:focus-visible,
  .field select:focus-visible {
    outline: 2px solid var(--_ink);
    outline-offset: 2px;
  }
  .field-help,
  .field-error,
  .form-message {
    font-size: var(--ha-font-size-s, 12px);
    line-height: var(--ha-line-height-normal, 1.6);
  }
  .field-help { color: var(--_ink-dim); }
  .field-checklist {
    display: grid;
    gap: var(--_space-1, 4px);
    margin: 0;
    padding: 0;
    border: 0;
    max-height: 16rem;
    overflow-y: auto;
  }
  .field-check { display: flex; align-items: center; gap: var(--_space-2, 8px); }
  .field-error {
    color: var(--_ink);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .field-error::before {
    content: "\\25CF\\00a0";
    color: var(--error-color, currentColor);
  }
  .form-message {
    margin: 0;
    padding: var(--_space-3);
    border: 1px solid var(--_border);
    border-radius: var(--ha-border-radius-md, 8px);
  }
  .more-toggle {
    grid-column: 1 / -1;
    justify-self: start;
    min-block-size: 40px;
    display: inline-flex;
    align-items: center;
    gap: var(--_space-1);
    margin-inline-start: calc(-1 * var(--_space-2));
    padding-inline: var(--_space-2);
    border: 0;
    border-radius: var(--ha-border-radius-md, 8px);
    background: none;
    color: var(--_ink);
    font: inherit;
    font-weight: var(--ha-font-weight-medium, 500);
    cursor: pointer;
  }
  @media (hover: hover) {
    .more-toggle:hover { background: var(--_selected); }
  }
  .more-chevron {
    inline-size: 20px;
    block-size: 20px;
    fill: currentColor;
    transform: rotate(90deg);
    transition: transform var(--_fast) var(--_ease-out);
  }
  details[open] > summary .more-chevron,
  .more-toggle[aria-expanded="true"] .more-chevron { transform: rotate(-90deg); }
  @media (prefers-reduced-motion: reduce) {
    .more-chevron { transition: none; }
  }
  /* A gesture the short-press response rules out: named, faded, and why. */
  .form-section[data-unavailable="true"] .form-section-title {
    opacity: 0.4;
    filter: grayscale(1);
  }
  .gesture-unavailable {
    grid-column: 1 / -1;
    margin: 0;
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
  }
  .delete-confirm { color: var(--_ink); }
  .delete-confirm span { flex: 1 1 220px; }
  .test-panel {
    grid-column: 1 / -1;
    overflow: hidden;
  }
  .test-panel > summary {
    min-block-size: 56px;
    display: flex;
    align-items: center;
    gap: var(--_space-1);
    padding: var(--_space-3) var(--_space-4);
    cursor: pointer;
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .test-panel > summary:hover { background: var(--_surface-subtle); }
  .test-panel p {
    margin: 0;
    padding: var(--_space-4);
    border-block-start: 1px solid var(--_divider);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
    line-height: var(--ha-line-height-normal, 1.6);
  }

  .live-layout {
    grid-template-columns: minmax(0, 1fr) minmax(280px, 340px);
    gap: var(--_space-8);
    align-items: start;
  }
  .live-output {
    min-block-size: 420px;
    display: flex;
    flex-direction: column;
    padding: var(--_space-8);
  }
  .live-status {
    display: inline-flex;
    align-items: center;
    gap: var(--_space-2);
    color: var(--_ink);
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .live-body { margin-block: auto; padding-block: var(--_space-8); }
  .live-result-label {
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-s, 12px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .live-result {
    margin-block-start: var(--_space-3);
    overflow-wrap: anywhere;
    font-size: clamp(32px, 5cqi, 56px);
    font-weight: var(--ha-font-weight-medium, 500);
    letter-spacing: -0.02em;
    line-height: 1.05;
    font-variant-numeric: tabular-nums;
  }
  .live-explanation {
    max-inline-size: 62ch;
    margin-block-start: var(--_space-2);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
    line-height: var(--ha-line-height-normal, 1.6);
  }
  .dispatch {
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    margin-block-start: var(--_space-5);
    font-size: var(--ha-font-size-l, 16px);
  }
  .live-setup-action { margin-block-start: var(--_space-5); }
  .gesture-caption {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--_space-2);
    margin-block-start: var(--_space-5);
    padding-block-start: var(--_space-5);
    border-block-start: 1px solid var(--_divider);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }
  .gesture-caption + .gesture-caption {
    margin-block-start: var(--_space-2);
    padding-block-start: 0;
    border-block-start: 0;
  }
  /* Eighteen detents because eighteen is the highest rotary count
     DEVICE_REFERENCE.md has ever observed. The strip is a measured scale, not
     decoration; do not change the count without a new observation. */
  .detent-strip {
    display: flex;
    align-items: flex-end;
    gap: var(--_space-2);
    block-size: 32px;
    margin-block-start: var(--_space-5);
  }
  .detent {
    inline-size: 2px;
    block-size: 14px;
    background: var(--_divider);
  }
  .detent[data-active="true"] {
    block-size: 28px;
    background: var(--_accent);
  }
  .waiting-title {
    font-size: var(--ha-font-size-2xl, 24px);
    font-weight: var(--ha-font-weight-medium, 500);
  }

  .live-side {
    display: grid;
    gap: var(--_space-4);
  }
  .live-channels { overflow: hidden; }
  .live-channel {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: var(--_space-3);
    min-block-size: 64px;
    padding: var(--_space-3) var(--_space-4);
  }
  .live-channel + .live-channel { border-block-start: 1px solid var(--_divider); }
  .live-channel-copy { min-inline-size: 0; }
  .live-channel-title {
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .live-channel-summary {
    margin-block-start: var(--_space-1);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-s, 12px);
  }
  .recent h4 { padding-block-end: var(--_space-3); }
  .recent ol {
    max-block-size: 320px;
    margin: 0;
    padding: 0;
    overflow-y: auto;
    overscroll-behavior: contain;
    scrollbar-gutter: stable;
    list-style: none;
  }
  .recent ol:focus-visible {
    outline: 2px solid var(--_ink);
    outline-offset: -2px;
  }
  .recent li {
    padding: var(--_space-3) var(--_space-4);
    font-size: var(--ha-font-size-m, 14px);
  }
  .recent li + li { border-block-start: 1px solid var(--_divider); }
  .recent-head {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    column-gap: var(--_space-3);
  }
  .recent time,
  .recent .dispatch,
  .recent-note {
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-s, 12px);
  }
  .recent .dispatch { margin-block-start: var(--_space-1); }
  .recent-result {
    margin-block-start: var(--_space-1);
    overflow-wrap: anywhere;
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .recent-note {
    margin: 0;
    padding: var(--_space-3) var(--_space-4);
    border-block-start: 1px solid var(--_divider);
  }

  .health-hero {
    grid-column: 1 / -1;
    display: flex;
    align-items: center;
    gap: var(--_space-3);
    padding: var(--_space-5);
  }
  .health-hero .dot {
    inline-size: 12px;
    block-size: 12px;
  }
  .health-copy { min-inline-size: 0; }
  .health-title {
    font-size: var(--ha-font-size-xl, 20px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .health-body {
    margin-block-start: var(--_space-1);
    color: var(--_ink-dim);
    font-size: var(--ha-font-size-m, 14px);
  }
  .recovery { grid-column: 1 / -1; }
  .recovery p {
    margin: 0;
    padding: var(--_space-4);
    font-size: var(--ha-font-size-m, 14px);
    line-height: var(--ha-line-height-normal, 1.6);
  }
  .technical-details {
    grid-column: 1 / -1;
    overflow: hidden;
  }
  .technical-details > summary {
    min-block-size: 52px;
    display: flex;
    align-items: center;
    gap: var(--_space-1);
    padding-inline: var(--_space-4);
    cursor: pointer;
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .technical-details > summary:hover { background: var(--_surface-subtle); }

  .placeholder {
    display: grid;
    place-items: center;
    gap: var(--_space-3);
    padding: var(--_space-6) var(--_space-4);
    color: var(--_ink-dim);
    text-align: center;
    font-size: var(--ha-font-size-m, 14px);
    line-height: var(--ha-line-height-normal, 1.6);
  }
  .placeholder .title {
    color: var(--_ink);
    font-size: var(--ha-font-size-l, 16px);
    font-weight: var(--ha-font-weight-medium, 500);
  }
  .placeholder button {
    min-block-size: 44px;
    display: inline-flex;
    align-items: center;
    gap: var(--_space-2);
    padding-inline: var(--_space-4);
    border: 1px solid var(--_border);
    border-radius: var(--ha-border-radius-md, 8px);
    background: transparent;
    color: var(--_ink);
    font-size: var(--ha-font-size-m, 14px);
    font-weight: var(--ha-font-weight-medium, 500);
    cursor: pointer;
  }
  .placeholder button:hover { background: var(--_divider); }
  .placeholder button svg { inline-size: 18px; block-size: 18px; fill: currentColor; }

  .skeleton {
    block-size: 168px;
    border: var(--ha-card-border-width, 1px) solid var(--_border);
    border-radius: var(--_radius);
    background: var(--_card);
    opacity: 0.5;
  }

  /* These measure the card or page they sit in, not the window: a channel
     card is narrower than the window, and a window-width breakpoint would keep
     two columns where they no longer fit. */
  @container (max-width: 700px) {
    .diagnostic-grid,
    .live-layout,
    .form-grid { grid-template-columns: minmax(0, 1fr); }
    .field[data-wide="true"] { grid-column: auto; }
    .channel-detail-head { display: grid; grid-template-columns: minmax(0, 1fr); }
    .channel-detail-tools { justify-content: flex-start; }
    .channel-action {
      grid-template-columns: fit-content(50%) 1.5em minmax(0, 1fr);
      row-gap: var(--_space-1);
      /* Under the gesture's name, past its glyph. */
      padding-inline-start: calc(var(--_card-pad, 0px) + 24px + var(--_space-3));
    }
    .channel-action-label {
      grid-column: 1 / -1;
      margin-inline-start: calc(-24px - var(--_space-3));
    }
    .channel-action-value:not(.channel-action-target) { text-align: start; }
    .fact {
      grid-template-columns: minmax(0, 1fr);
      gap: var(--_space-1);
    }
    .fact dd { justify-self: start; text-align: start; }
  }

  @media (max-width: 619px) {
    .detail-meta-part { display: block; }
    .detail-meta-part + .detail-meta-part::before { content: none; }
    .wheel-head { padding-inline: var(--_space-4); }
    .channel { padding-inline: var(--_space-4); }
    .live-output {
      min-block-size: 340px;
      padding: var(--_space-6) var(--_space-4);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
      animation-duration: 0.01ms !important;
      animation-iteration-count: 1 !important;
      transition-duration: 0.01ms !important;
      scroll-behavior: auto !important;
    }
  }
`;

const SVG_NS = "http://www.w3.org/2000/svg";

const svg = (icon, cls) => {
  const data =
    typeof icon === "string"
      ? { path: icon, viewBox: "0 0 24 24" }
      : icon;
  const node = document.createElementNS(SVG_NS, "svg");
  node.setAttribute("viewBox", data.viewBox || "0 0 24 24");
  node.setAttribute("aria-hidden", "true");
  node.setAttribute("focusable", "false");
  if (cls) node.setAttribute("class", cls);
  const primary = document.createElementNS(SVG_NS, "path");
  primary.setAttribute("d", data.path);
  primary.setAttribute("class", "primary-path");
  node.appendChild(primary);
  if (data.secondaryPath) {
    const secondary = document.createElementNS(SVG_NS, "path");
    secondary.setAttribute("d", data.secondaryPath);
    secondary.setAttribute("class", "secondary-path");
    node.appendChild(secondary);
  }
  return node;
};

// ha-icon does not reliably render inside a custom panel's shadow root (the
// element is not always upgraded there), so icons are inline SVG with real paths,
// which always render.

// The panel uses the exact same V2 geometry as bilresa:scroll-wheel in the
// global provider. Inline SVG remains intentional: it renders reliably inside
// this dependency-free custom panel's shadow root.
const bilresaIcon = (cls) => svg(BILRESA_ICON, cls);
const deviceIcon = (device, cls) =>
  svg(
    device?.variant === "dual_button"
      ? BILRESA_DUAL_BUTTON_ICON
      : BILRESA_ICON,
    cls,
  );

// The gestures a short-press response rules out. Answering on the first
// touch or release cannot wait for a second press, and answering on the
// first touch cannot tell a press from a hold (binding_config.py).
const RESPONSE_EXCLUDES = {
  multi_press: [],
  fast: ["double_press", "triple_press"],
  instant: ["double_press", "triple_press", "hold"],
};

// The fields behind "More rotation settings". A rejected save that marks
// one of them opens the disclosure, or the message would point at nothing
// the user can see.
const ROTATION_MORE_FIELDS = [
  "step_curve",
  "min_brightness",
  "max_brightness",
  "max_volume",
  "acceleration",
  "first_notch_transition",
  "rotate_off_switch",
];

// What a press does to its target is the same few words for every gesture,
// but they mean different things per kind of target (gesture_actions.py): a
// scene can only be run, a script is run, stopped or toggled, anything else
// is toggled, turned on or turned off.
const GESTURE_FIELDS = {
  click: { action: "click_action", target: "click_target", sequence: "click_sequence" },
  double_press: {
    action: "double_press_action",
    target: "double_press_target",
    sequence: "double_press_sequence",
  },
  triple_press: {
    action: "triple_press_action",
    target: "triple_press_target",
    sequence: "triple_press_sequence",
  },
  hold: { action: "hold_target_action", target: "hold_target", sequence: "hold_sequence" },
};

// Home Assistant's own action editor, the one an automation uses, is a custom
// element that only exists once the frontend has loaded the automation editor.
// The frontend offers no documented way to ask for it, so this drives the same
// route loaders it uses itself (private: they may change with a release), with a
// time limit at every step, and says whether the editor is there. The panel
// works without it: see _actionsForm. Loaded once, only when someone opens an
// editor of actions, never on opening the panel.
const ACTION_EDITOR_TIMEOUT_MS = 8000;
let actionEditorLoad;

const loadActionEditor = (hass) => {
  actionEditorLoad ??= (async () => {
    const within = (promise) =>
      Promise.race([
        promise,
        new Promise((_, reject) =>
          setTimeout(() => reject(new Error("timeout")), ACTION_EDITOR_TIMEOUT_MS),
        ),
      ]);
    try {
      if (!customElements.get("ha-selector")) {
        await within(customElements.whenDefined("partial-panel-resolver"));
        const resolver = document.createElement("partial-panel-resolver");
        const tmp = resolver._getRoutes?.([
          { url_path: "tmp", component_name: "config" },
        ])?.routes?.tmp;
        await within(tmp.load());
        await within(customElements.whenDefined("ha-panel-config"));
        const config = document.createElement("ha-panel-config");
        await within(config.routerOptions.routes.automation.load());
      }
      if (!customElements.get("ha-selector")) {
        actionEditorLoad = undefined;
        return false;
      }
      // Labels of services, targets and selectors come from these.
      // Labels only: if they stall, the editor still works.
      await within(
        Promise.allSettled([
          hass?.loadBackendTranslation?.("services"),
          hass?.loadBackendTranslation?.("selector"),
          hass?.loadBackendTranslation?.("entity_component"),
          hass?.loadFragmentTranslation?.("config"),
        ]),
      ).catch(() => undefined);
      return true;
    } catch (err) {
      console.warn("ikea_bilresa: the action editor of Home Assistant is not available", err);
      // Not remembered: a slow start should not cost the editor until the page
      // is reloaded. The next time an editor of actions is opened it asks again.
      actionEditorLoad = undefined;
      return false;
    }
  })();
  return actionEditorLoad;
};

// An action the simple list can show and write back unchanged.
const SIMPLE_ACTION_KEYS = ["action", "service", "target", "data", "alias", "enabled", "continue_on_error"];
// Entity ids written out, not a template that happens to contain commas.
const plainEntityIds = (value) =>
  value === undefined ||
  [].concat(value).every((id) => typeof id === "string" && !id.includes("{"));
const isPlainObject = (value) =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const isSimpleAction = (item) =>
  isPlainObject(item) &&
  typeof (item.action ?? item.service) === "string" &&
  (item.target === undefined ||
    (isPlainObject(item.target) && plainEntityIds(item.target.entity_id))) &&
  (item.data === undefined || isPlainObject(item.data)) &&
  Object.keys(item).every((key) => SIMPLE_ACTION_KEYS.includes(key));

const domainOf = (entityId) => String(entityId || "").split(".", 1)[0];

const targetKind = (entityId) => {
  const domain = domainOf(entityId);
  return domain === "scene" || domain === "script" ? domain : "other";
};

// Garage doors, gates and doors open when the button is pressed, with nobody
// watching; the panel says so beside the choice.
const OPENING_COVERS = ["garage", "gate", "door"];
// CoverEntityFeature.STOP
const COVER_STOP = 8;

// A scene has no toggle and no off: both read as "run".
const actionFor = (kind, action) =>
  kind === "scene" && !["none", "run"].includes(action) ? "on" : action;

const DISCARD_DOUBLE_CLICK_MS = 500;
const DISCARD_ARMED_MS = 4000;

// A community tool by another author (BILRESA-5). It is only ever linked, in
// one place, with no query string: nothing about this installation, its
// devices or its entities is passed to it, and nothing is embedded.
const COMMUNITY_TOOL_URL = "https://bilresa.marcel1.com/";

const channelLeds = (active, count) => {
  const leds = el("span", "channel-leds");
  leds.setAttribute("aria-hidden", "true");
  for (let index = 1; index <= count; index += 1) {
    const led = el("span", "channel-led");
    if (index === active) led.dataset.on = "true";
    leds.appendChild(led);
  }
  return leds;
};

// The dual button's face, in its real proportions: a 36.3 x 63.3 mm stadium
// split across the middle (the same outline as the SOMRIG/BILRESA inlay sheet
// builder). Button 1 is the top half, button 2 the bottom; a dot marks the
// half this card configures, as the channel LEDs do on the wheel.
const BUTTON_FACE = {
  outline: "M0 18.15A18.15 18.15 0 0 1 36.3 18.15V45.15A18.15 18.15 0 0 1 0 45.15Z",
  divider: "M0 31.65H36.3",
  dots: { 1: 17, 2: 46.3 },
};

const buttonHalves = (active) => {
  const node = document.createElementNS(SVG_NS, "svg");
  node.setAttribute("viewBox", "-1.5 -1.5 39.3 66.3");
  node.setAttribute("class", "button-halves");
  node.setAttribute("aria-hidden", "true");
  node.setAttribute("focusable", "false");
  const path = (d, cls) => {
    const item = document.createElementNS(SVG_NS, "path");
    item.setAttribute("d", d);
    item.setAttribute("class", cls);
    node.appendChild(item);
  };
  path(BUTTON_FACE.outline, "button-line");
  path(BUTTON_FACE.divider, "button-line");
  if (BUTTON_FACE.dots[active]) {
    const dot = document.createElementNS(SVG_NS, "circle");
    dot.setAttribute("cx", "18.15");
    dot.setAttribute("cy", String(BUTTON_FACE.dots[active]));
    dot.setAttribute("r", "6.5");
    dot.setAttribute("class", "button-dot");
    node.appendChild(dot);
  }
  return node;
};

const gestureGlyph = (gesture) => {
  if (gesture === "rotation") {
    const pair = el("span", "gesture-glyph-pair");
    pair.setAttribute("aria-hidden", "true");
    pair.appendChild(svg(GESTURE_ICON.rotate_left, "gesture-glyph"));
    pair.appendChild(svg(GESTURE_ICON.rotate_right, "gesture-glyph"));
    return pair;
  }
  if (gesture === "release") {
    const endpoint = el("span", "gesture-sequence-end");
    endpoint.setAttribute("aria-hidden", "true");
    return endpoint;
  }
  return svg(GESTURE_ICON[gesture] || GESTURE_ICON.short_press, "gesture-glyph");
};

// "unavailable" is a bulb switched off at the wall; "missing" is an entity
// Home Assistant no longer has. Only the second is a fault to repair. A
// backend from before contract 6 sends target_missing alone, and meant both.
const targetState = (item) =>
  item?.target_state || (item?.target_missing ? "missing" : "ok");

// Relative luminance (WCAG) of a computed "rgb()", "rgba()" or
// "color(srgb ...)" colour; a browser may keep the last form as it was written.
const luminance = (color) => {
  const rgb = /^rgba?\(([\d.]+)[, ]+([\d.]+)[, ]+([\d.]+)/.exec(color);
  // A translucent colour shows what is behind it, which is not known here. The
  // alpha is the one after "/", or for rgb() also the fourth component; never
  // the third. Both colour forms are checked.
  const inner = /^(rgba?|color)\(([^)]*)\)$/.exec(color);
  if (inner) {
    const [colours, slashed] = inner[2].split("/");
    const parts = colours.trim().split(/[\s,]+/);
    const raw = (slashed ?? (inner[1] === "color" ? "" : parts[3] ?? "")).trim();
    const alpha = raw.endsWith("%") ? Number.parseFloat(raw) / 100 : Number.parseFloat(raw);
    if (raw !== "" && !(alpha >= 1)) return null;
  }
  const srgb = /^color\(srgb ([\d.]+) ([\d.]+) ([\d.]+)/.exec(color);
  if (!rgb && !srgb) return null;
  const [r, g, b] = (rgb || srgb).slice(1, 4).map((value) => {
    const c = rgb ? Number(value) / 255 : Number(value);
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

// The black or white to write on `fill` when `label` cannot be read on it
// (below 4.5:1, the bar for normal-size text); null leaves the theme's.
const readableLabel = (fill, label) => {
  const back = luminance(fill);
  const front = luminance(label);
  if (back === null || front === null) return null;
  const ratio = (Math.max(back, front) + 0.05) / (Math.min(back, front) + 0.05);
  if (ratio >= 4.5) return null;
  // Where black and white contrast equally with the fill is 0.179.
  return back > 0.179 ? "#000" : "#fff";
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  // Names, areas and targets are user-controlled. Never interpret them as HTML.
  if (text !== undefined) node.textContent = text;
  return node;
};

class IkeaBilresaPanel extends HTMLElement {
  // The loader is memoised for the life of the page; a test needs to ask again.
  static _loadActionEditor(hass) {
    return loadActionEditor(hass);
  }

  static _forgetActionEditor() {
    actionEditorLoad = undefined;
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._snapshot = null;
    this._error = null;
    this._unsub = null;
    this._started = false;
    this._open = null;
    this._view = "channels";
    this._pendingFocus = null;
    this._activities = [];
    this._activityUnsub = null;
    this._activityPending = false;
    this._activityError = false;
    this._activityEpoch = 0;
    this._editingChannel = null;
    this._editingKind = null;
    this._editorData = null;
    this._editorChoices = {};
    this._editorBaseline = null;
    this._discardArmed = null;
    this._afterBusy = null;
    this._traceArmed = null;
    this._discardTimer = null;
    this._editorBinding = null;
    this._editorErrors = {};
    this._editorBusy = false;
    // Per-wheel settings draft, keyed by wheel so opening another wheel cannot
    // carry one wheel's unsaved edits onto another.
    this._settingsDraft = null;
    this._settingsDraftKey = null;
    // The fields the owner really changed. Only these survive a refresh; every
    // other field takes what the server now stores.
    this._settingsDirty = new Set();
    // The external channels the owner switched, so another client's change to
    // a channel nobody here touched is not written back from an older copy.
    this._externalDirty = new Set();
    this._enabledDirty = new Set();
    // The wheel whose stored settings must be loaded again before it is saved:
    // a save went through but the reload after it failed.
    this._settingsReload = null;
    this._settingsBusy = false;
    this._settingsMessage = null;
    this._editorMessage = null;
    this._deleteConfirm = false;
    // A re-render builds a new <details>; without this it would close itself
    // every time a field inside it changed.
    this._advancedOpen = false;
    // A snapshot that arrived while a form control held focus.
    this._renderDeferred = false;
    this._settingsMessageScope = null;
    // Which channel's switch shows the "Saved" note.
    this._settingsMessageChannel = null;
    this._testBusy = false;
    this._testMessage = null;
    this._traceStatus = null;
    this._traceBusy = false;
    this._traceReadPending = null;
    this._traceEpoch = 0;
    this._traceError = false;
    this._traceTimer = null;
  }

  set hass(hass) {
    const previous = this._lang();
    const themed = this._hass?.themes;
    this._hass = hass;
    // A theme chosen while the panel is open changes its colours in place.
    if (this._started && hass?.themes !== themed) {
      globalThis.requestAnimationFrame?.(() => this._readableLabel());
    }
    if (this._started && this._lang() !== previous) {
      // The user switched language in their profile: labels change at once, and
      // the snapshot (whose labels the server builds) is fetched again.
      this._retry();
      return;
    }
    if (!this._started) {
      this._started = true;
      this._render();
      this._connect();
      if (this._view === "live" && this._open) this._startActivity();
    }
  }

  set narrow(narrow) {
    const changed = this._narrow !== narrow;
    this._narrow = narrow;
    if (changed && this._started) this._render();
  }

  set panel(panel) {
    this._panel = panel;
  }

  // The viewing user's language, matched to one the panel speaks: "en-GB"
  // falls back to "en", and a language it does not speak to the instance's.
  _lang() {
    const config = this._panel?.config || {};
    const available = Object.keys(config.labels_by_language || {});
    const wanted = String(this._hass?.language || "").toLowerCase();
    if (available.includes(wanted)) return wanted;
    const base = wanted.split("-", 1)[0];
    if (available.includes(base)) return base;
    return config.language || "en";
  }

  // What the live activity calls what was done: the service words it always
  // had, and the verb's own name for the rest.
  _serviceLabel(action) {
    const config = this._panel?.config || {};
    const labels = config.labels_by_language?.[this._lang()] || config.labels || {};
    return this._t(labels[`service_${action}`] === undefined ? `action_${action}` : `service_${action}`);
  }

  _t(key, placeholders) {
    const config = this._panel?.config || {};
    const labels = config.labels_by_language?.[this._lang()] || config.labels || {};
    let value = labels[key];
    if (value === undefined) return key;
    if (placeholders) {
      for (const [name, replacement] of Object.entries(placeholders)) {
        value = value.replace(`{${name}}`, String(replacement));
      }
    }
    return value;
  }

  // The target's name, with its state appended when it is not simply there.
  _targetText(item) {
    const state = targetState(item);
    if (state === "ok" || !item.target_label) return item.target_label || null;
    return this._t(
      state === "missing" ? "target_missing" : "target_unavailable",
      { target: item.target_label },
    );
  }

  // A channel or button carries the worst state of all its targets, while its
  // label names one of them (or "2 targets"). Appending the state to that label
  // would blame the wrong entity, so name the target the state belongs to.
  _controlTargetText(control) {
    const state = targetState(control);
    if (state === "ok") return control.target_label || null;
    const culprit = (control.actions || []).find(
      (action) => action.target_label && targetState(action) === state,
    );
    return this._targetText(culprit || control);
  }

  async _connect() {
    // A language switch reconnects while an earlier connect may still be in
    // flight. Each connect takes a number; one that is no longer the latest
    // drops its result and closes its own subscription, so an answer in the old
    // language never overwrites the new one and no subscription is orphaned.
    const epoch = (this._connectEpoch = (this._connectEpoch || 0) + 1);
    const stale = () => epoch !== this._connectEpoch;
    this._error = null;
    try {
      const snapshot = await this._hass.callWS({
        type: OVERVIEW,
        language: this._lang(),
      });
      if (stale()) return;
      this._snapshot = snapshot;
      this._render();
      if (this._view === "diagnostics" && this._open) this._startTraceStatus();
    } catch (err) {
      if (!stale()) this._fail(err);
      return;
    }
    try {
      const unsub = await this._hass.connection.subscribeMessage(
        (snapshot) => {
          this._snapshot = snapshot;
          if (
            this._open &&
            !snapshot.wheels.some((wheel) => wheel.key === this._open)
          ) {
            this._stopActivity();
            this._stopTraceStatus();
          }
          if (this._editingChannel !== null && this._formHasFocus()) {
            this._renderDeferred = true;
            return;
          }
          this._render();
        },
        { type: OVERVIEW_SUBSCRIBE, language: this._lang() },
      );
      if (stale()) {
        unsub();
        return;
      }
      this._unsub = unsub;
    } catch (err) {
      if (stale()) return;
      // The existing snapshot remains useful; only its automatic updates stopped.
      this._error = this._message(err);
      this._render();
    }
  }

  _fail(err) {
    this._error = this._message(err);
    this._snapshot = null;
    this._render();
  }

  _message(err) {
    return String(err && err.message ? err.message : err);
  }

  async _retry() {
    if (this._unsub) {
      this._unsub();
      this._unsub = null;
    }
    this._stopActivity();
    this._snapshot = null;
    this._error = null;
    this._render();
    await this._connect();
    // A language switch reconnects with the Live test open; without this the
    // view kept saying it was listening while no gesture arrived.
    if (this._view === "live" && this._open && this._snapshot) this._startActivity();
  }

  connectedCallback() {
    this._fitFrame();
  }

  // Read the inset a theme put around the panel. Home Assistant itself adds
  // none; without a browser (tests) or a parent there is nothing to measure.
  _fitFrame() {
    const frame = this.parentElement;
    if (!frame || typeof getComputedStyle !== "function") return;
    const style = getComputedStyle(frame);
    const start = Number.parseFloat(style.paddingTop) || 0;
    const end = Number.parseFloat(style.paddingBottom) || 0;
    this.style.setProperty("--_frame-start", `${start}px`);
    this.style.setProperty("--_frame-end", `${end}px`);
  }

  disconnectedCallback() {
    if (this._unsub) {
      this._unsub();
      this._unsub = null;
    }
    this._stopActivity();
    this._stopTraceStatus();
    this._started = false;
  }

  async _startActivity() {
    if (
      this._activityUnsub ||
      this._activityPending ||
      this._view !== "live" ||
      !this._open
    ) {
      return;
    }

    const epoch = ++this._activityEpoch;
    this._activityPending = true;
    this._activityError = false;
    this._render();
    try {
      const unsub = await this._hass.connection.subscribeMessage(
        (activity) => {
          if (
            epoch !== this._activityEpoch ||
            this._view !== "live" ||
            activity.wheel !== this._open
          ) {
            return;
          }
          const receivedAt = new Date().toISOString();
          const index = activity.action_id
            ? this._activities.findIndex(
                (item) => item.action_id === activity.action_id,
              )
            : -1;
          if (index >= 0) {
            const current = this._activities[index];
            this._activities = [
              {
                ...current,
                ...activity,
                received_at: current.received_at || receivedAt,
                updated_at: receivedAt,
              },
              ...this._activities.filter((_, itemIndex) => itemIndex !== index),
            ].slice(0, ACTIVITY_LIMIT);
          } else {
            this._activities = [
              { ...activity, received_at: receivedAt, updated_at: receivedAt },
              ...this._activities,
            ].slice(0, ACTIVITY_LIMIT);
          }
          this._render();
        },
        { type: ACTIVITY_SUBSCRIBE },
      );

      if (
        epoch !== this._activityEpoch ||
        this._view !== "live" ||
        !this._open
      ) {
        unsub();
        return;
      }
      this._activityUnsub = unsub;
    } catch (_err) {
      if (epoch === this._activityEpoch) this._activityError = true;
    } finally {
      if (epoch === this._activityEpoch) {
        this._activityPending = false;
        this._render();
      }
    }
  }

  _stopActivity() {
    this._activityEpoch += 1;
    if (this._activityUnsub) {
      this._activityUnsub();
      this._activityUnsub = null;
    }
    this._activityPending = false;
  }

  _setView(view) {
    if (view === this._view) return;
    if (this._view === "live") this._stopActivity();
    this._stopTraceStatus();
    this._view = view;
    this._activityError = false;
    this._render();
    if (view === "live") this._startActivity();
    if (view === "diagnostics") this._startTraceStatus();
  }

  _openWheel(key) {
    if (key !== this._open) {
      this._activities = [];
      this._closeEditor();
    }
    const device = this._snapshot?.wheels.find((item) => item.key === key);
    const views = this._viewsFor(device);
    if (!views.includes(this._view)) {
      if (this._view === "live") this._stopActivity();
      this._view = views[0];
    }
    this._open = key;
    this._render();
    if (this._view === "diagnostics") this._startTraceStatus();
  }

  // Going elsewhere over unsaved changes first asks, the way switching to
  // another channel does: the editor's own Discard is armed, with the way out
  // to follow. It is brought into view, or nobody would see the question.
  _leaveEditor(then) {
    const device = this._openDevice();
    if (!device || !this._editorDirty()) {
      then();
      return;
    }
    this._setView(this._viewsFor(device)[0]);
    this._askToDiscard(then);
  }

  // Nothing can be thrown away while a save is under way: its outcome decides
  // whether there is still anything to ask about.
  _askToDiscard(then) {
    if (this._editorBusy) this._afterBusy = then;
    else this._armDiscard(then);
    this._showEditor();
  }

  // A save or delete has ended: go where the person asked to go meanwhile.
  _leaveAfterBusy() {
    const then = this._afterBusy;
    this._afterBusy = null;
    if (!then) return false;
    if (this._editorDirty()) {
      this._askToDiscard(then);
    } else {
      this._closeEditor();
      then();
    }
    return true;
  }

  _showEditor() {
    this.shadowRoot
      ?.getElementById(`control-${this._open}-${this._editingChannel}`)
      ?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }

  _backToOverview() {
    this._leaveEditor(() => this._showOverview());
  }

  _showOverview() {
    const left = this._open;
    this._stopTraceStatus();
    this._stopActivity();
    this._view = "channels";
    this._open = null;
    this._activities = [];
    this._closeEditor();
    this._render();
    this._focusById(`device-${left}`);
  }

  _viewsFor(device) {
    return device?.variant === "dual_button"
      ? ["buttons", "live", "diagnostics"]
      : ["channels", "live", "diagnostics"];
  }

  _controlsFor(device) {
    return device?.variant === "dual_button"
      ? device.buttons || []
      : device.channels || [];
  }

  _controlNumber(device, control) {
    return device?.variant === "dual_button" ? control.button : control.channel;
  }

  _isConfigured(control) {
    return control.configured ??
      (control.profile !== null && control.profile !== undefined);
  }

  _openDevice() {
    if (!this._open || !this._snapshot) return null;
    return this._snapshot.wheels.find((item) => item.key === this._open) || null;
  }

  _showMenuButton() {
    return Boolean(this._narrow) || this._hass?.dockedSidebar === "always_hidden";
  }

  _header() {
    const bar = el("header");
    const device = this._openDevice();
    if (device) {
      // A Home Assistant subpage: the way back sits where the menu button would,
      // and the bar names the page. No second "back" anywhere below.
      const back = el("button", "icon-button");
      back.id = "header-back";
      back.type = "button";
      back.setAttribute("aria-label", this._t("back"));
      back.title = this._t("back");
      back.appendChild(svg(ICON.back));
      back.addEventListener("click", () => this._backToOverview());
      bar.appendChild(back);
      bar.appendChild(el("h1", null, device.name));
      return bar;
    }
    if (this._showMenuButton()) {
      const menu = el("button", "icon-button");
      menu.type = "button";
      menu.setAttribute("aria-label", this._t("menu"));
      menu.appendChild(svg(ICON.menu));
      menu.addEventListener("click", () =>
        this.dispatchEvent(
          new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }),
        ),
      );
      bar.appendChild(menu);
    }
    bar.appendChild(el("h1", null, "IKEA BILRESA"));
    return bar;
  }

  _summaryItem(text, state) {
    const item = el("span", "summary-item");
    item.appendChild(this._statusDot(state));
    item.appendChild(el("span", null, text));
    return item;
  }

  // The bar already names the page, and a Matter outage has its own banner.
  // What is left to say here is only what is wrong: devices that are not
  // connected. A healthy home gets no line at all.
  _overviewHead() {
    const s = this._snapshot;
    const unknown = s.wheels.filter(
      (wheel) => wheel.availability === "unknown",
    ).length;
    const unavailable = s.wheels.filter(
      (wheel) => wheel.availability !== "connected" &&
        wheel.availability !== "unknown",
    ).length;
    if (!unavailable && !unknown) return null;
    const wrap = el("div", "summary");
    if (unavailable > 0) {
      wrap.appendChild(
        this._summaryItem(
          this._t("summary_unavailable", { count: unavailable }),
          "unavailable",
        ),
      );
    }
    if (unknown > 0) {
      wrap.appendChild(
        this._summaryItem(
          this._t("summary_unknown", { count: unknown }),
          "unknown",
        ),
      );
    }
    return wrap;
  }

  // An old script lacks the new settings and shows raw names for texts that
  // the updated integration no longer sends (issue #89).
  _outdatedBanner(loaded = SCRIPT_VERSION) {
    const installed = this._panel?.config?.version;
    if (!loaded || !installed || loaded === installed) return null;
    return this._banner(this._t("banner_reload_page"));
  }

  _banner(text) {
    const banner = el("div", "banner");
    banner.setAttribute("role", "status");
    banner.appendChild(svg(ICON.alert));
    banner.appendChild(el("span", null, text));
    return banner;
  }

  _status(availability) {
    const status = el("span", "status");
    const dot = el("span", "dot");
    dot.dataset.state = availability;
    status.appendChild(dot);
    status.appendChild(el("span", null, this._t(availability)));
    return status;
  }

  _overviewControl(device, control) {
    const configured = this._isConfigured(control);
    const external = !configured && device.variant !== "dual_button" &&
      device.settings?.channel_external?.[String(control.channel)] === true;
    const number = this._controlNumber(device, control);
    const row = el("span", "channel");
    row.dataset.state = configured ? "ok" : "empty";
    row.appendChild(el("span", "channel-n", String(number)));

    // The light is what a person recognises; "Smooth dimming" was the same on
    // every row of a typical home, so it no longer leads.
    const text = el("span", "channel-text");
    text.appendChild(
      el(
        "span",
        "channel-primary",
        configured
          ? this._controlTargetText(control) ||
              control.behaviour ||
              control.profile
          : this._t(external ? "channel_external" : "not_configured"),
      ),
    );
    text.appendChild(
      el(
        "span",
        "channel-secondary",
        configured
          ? control.behaviour || control.profile || ""
          : external
            ? ""
            : this._t("add_binding"),
      ),
    );
    row.appendChild(text);
    if (targetState(control) === "missing") {
      row.appendChild(svg(ICON.alert, "channel-warn"));
    }
    return row;
  }

  _wheel(wheel) {
    const card = el("button", "wheel");
    card.id = `device-${wheel.key}`;
    card.type = "button";
    card.setAttribute(
      "aria-label",
      `${wheel.name}${wheel.area ? `, ${wheel.area}` : ""}`,
    );
    card.addEventListener("click", () => this._openWheel(wheel.key));

    const head = el("span", "wheel-head");
    head.appendChild(deviceIcon(wheel, "device-glyph"));
    const names = el("span", "wheel-names");
    names.appendChild(el("span", "wheel-name", wheel.name));
    const meta = [wheel.area, this._activityLabel(wheel)].filter(Boolean);
    const sub = el("span", "wheel-sub", meta.join(" · "));
    // The relative time is for reading; the exact stamp stays one hover away.
    if (wheel.last_activity) sub.title = this._formatDate(wheel.last_activity);
    names.appendChild(sub);
    head.appendChild(names);
    // "Connected" on every card is the normal case said again and again; the
    // state earns a place only when it is not normal.
    if (wheel.availability !== "connected") {
      head.appendChild(this._status(wheel.availability));
    }
    head.appendChild(svg(ICON.chevron, "wheel-open"));
    card.appendChild(head);

    const channels = el("span", "channels");
    for (const control of this._controlsFor(wheel)) {
      channels.appendChild(this._overviewControl(wheel, control));
    }
    card.appendChild(channels);
    return card;
  }

  _activityLabel(wheel) {
    if (!wheel.last_activity) return this._t("no_activity");
    const when = new Date(wheel.last_activity);
    if (Number.isNaN(when.getTime())) return null;
    let suffix = "";
    if (
      wheel.variant === "dual_button" &&
      wheel.last_active_button !== null &&
      wheel.last_active_button !== undefined
    ) {
      suffix = ` · ${this._t("last_on_button", {
        button: wheel.last_active_button,
      })}`;
    } else if (
      wheel.last_active_channel !== null &&
      wheel.last_active_channel !== undefined
    ) {
      suffix = ` · ${this._t("last_on_channel", {
        channel: wheel.last_active_channel,
      })}`;
    }
    return `${this._formatRelative(when)}${suffix}`;
  }

  _formatDate(value) {
    const date = value instanceof Date ? value : new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return new Intl.DateTimeFormat(this._hass?.language || undefined, {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(date);
  }

  // "2 hours ago" is read at a glance; "16. 7. 2026 9:54" has to be subtracted
  // from now. Home Assistant tells time this way everywhere, and the exact
  // stamp stays one hover away in the title.
  _formatRelative(value) {
    const date = value instanceof Date ? value : new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    const seconds = (date.getTime() - Date.now()) / 1000;
    const units = [
      ["year", 31536000],
      ["month", 2592000],
      ["day", 86400],
      ["hour", 3600],
      ["minute", 60],
    ];
    const format = new Intl.RelativeTimeFormat(this._hass?.language || undefined, {
      numeric: "auto",
    });
    for (const [unit, size] of units) {
      if (Math.abs(seconds) >= size) {
        return format.format(Math.round(seconds / size), unit);
      }
    }
    return format.format(Math.round(seconds), "second");
  }

  _formatTime(value) {
    const date = value instanceof Date ? value : new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return new Intl.DateTimeFormat(this._hass?.language || undefined, {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }).format(date);
  }

  _statusDot(state) {
    const dot = el("span", "dot");
    dot.dataset.state = state;
    dot.setAttribute("aria-hidden", "true");
    return dot;
  }

  _tabs(wheel) {
    const views = this._viewsFor(wheel);
    const tabs = el("div", "tabs");
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", this._t("detail_views"));
    views.forEach((view, index) => {
      const tab = el("button", "tab", this._t(`tab_${view}`));
      tab.id = `tab-${wheel.key}-${view}`;
      tab.type = "button";
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-selected", String(this._view === view));
      tab.setAttribute("aria-controls", `panel-${wheel.key}-${view}`);
      tab.tabIndex = this._view === view ? 0 : -1;
      tab.addEventListener("click", () => this._setView(view));
      tab.addEventListener("keydown", (event) => {
        let next = null;
        if (event.key === "ArrowRight") next = (index + 1) % views.length;
        if (event.key === "ArrowLeft") {
          next = (index - 1 + views.length) % views.length;
        }
        if (event.key === "Home") next = 0;
        if (event.key === "End") next = views.length - 1;
        if (next === null) return;
        event.preventDefault();
        const all = tabs.querySelectorAll('[role="tab"]');
        all[next]?.focus();
      });
      tabs.appendChild(tab);
    });
    return tabs;
  }

  // The selected tab already names the view; a heading repeating it is a second
  // storey of hierarchy carrying no information. Only the explanation remains.
  _sectionHead(body) {
    const head = el("div", "section-head");
    head.appendChild(el("p", null, body));
    return head;
  }

  _fact(label, value, state) {
    const row = el("div", "fact");
    row.appendChild(el("dt", null, label));
    const description = el("dd", null, value);
    if (state) description.dataset.state = state;
    row.appendChild(description);
    return row;
  }

  // Turning the wheel pushes a snapshot. Rebuilding the form at that moment
  // would close an open entity picker and drop the caret from a number field.
  _formHasFocus() {
    const active = this.shadowRoot?.activeElement;
    return Boolean(active?.closest?.(".binding-form"));
  }

  _closeEditor() {
    this._advancedOpen = false;
    this._renderDeferred = false;
    this._editingChannel = null;
    this._editingKind = null;
    this._editorData = null;
    this._editorChoices = {};
    this._editorBaseline = null;
    this._disarmDiscard();
    this._editorBinding = null;
    this._editorErrors = {};
    this._editorBusy = false;
    this._editorMessage = null;
    this._deleteConfirm = false;
  }

  _startEditor(device, control) {
    this._editingChannel = this._controlNumber(device, control);
    this._editingKind =
      device.variant === "dual_button" ? "button" : "channel";
    this._editorBinding = control.binding || null;
    this._loadEditor(device.variant === "dual_button", control.binding?.data);
    this._editorErrors = {};
    this._editorMessage = null;
    this._deleteConfirm = false;
    this._render();
    this._focusEditor();
  }

  // The button that opened the editor is gone, and keyboard focus with it. The
  // form takes it: it is named after the channel, and Tab reaches its first
  // field, without a phone opening a keyboard or a list nobody asked for.
  _focusEditor() {
    const form = this.shadowRoot?.querySelector?.(".binding-form");
    if (!form) return;
    form.focus({ preventScroll: true });
  }

  _focusEdit(number) {
    this._focusById(`edit-${this._open}-${number}`);
  }

  // Home Assistant's controls have nothing inside to focus until they have
  // drawn once, and its switch throws when asked before. Until then the id is
  // remembered, so a second redraw in between does not lose it.
  _focusById(id) {
    const node = this.shadowRoot?.getElementById(id);
    if (!node?.updateComplete) {
      node?.focus?.({ preventScroll: true });
      return;
    }
    this._pendingFocus = id;
    node.updateComplete.then(() => {
      if (this._pendingFocus !== id || !node.isConnected) return;
      this._pendingFocus = null;
      if (!this.shadowRoot.activeElement) node.focus({ preventScroll: true });
    });
  }

  // Two press choices are not stored as such: "cycle scenes" is a short press
  // with scenes, and a double or triple press toggles exactly when it has a
  // target. The choice is kept beside the draft so a gesture can be switched
  // to either before its scene list or target is filled in.
  _loadEditor(isButton, data) {
    this._editorData = {
      ...(isButton ? DEFAULT_BUTTON_BINDING : DEFAULT_BINDING),
      ...(data || {}),
    };
    if (!isButton) this._editorData.scenes = [...(data?.scenes || [])];
    this._actionNodes = {};
    this._refusedText = new Map();
    if (this._actionEditor === "form") this._actionEditor = undefined;
    this._editorChoices = {
      click_action: this._editorData.scenes?.length
        ? "scenes"
        : this._editorData.click_action,
      double_press: this._storedAction("double_press"),
      triple_press: this._storedAction("triple_press"),
    };
    if (this._editorData.hold_target || this._editorData.hold_target_action) {
      this._editorData.hold_target_action = actionFor(
        targetKind(this._editorData.hold_target),
        this._editorData.hold_target_action || "toggle",
      );
    }
    if (this._editorChoices.click_action !== "scenes") {
      this._editorChoices.click_action = actionFor(
        targetKind(this._editorData.click_target),
        this._editorChoices.click_action,
      );
      // A binding saved when only toggle, on and off existed may hold one its
      // target cannot do (toggle on a number, which did nothing): it is shown,
      // and saved, as no action rather than as a choice the list lacks.
      const shortTarget = this._editorData.click_target || this._editorData.target;
      if (
        shortTarget &&
        !["none", "run"].includes(this._editorChoices.click_action) &&
        !this._verbsFor(shortTarget).includes(this._editorChoices.click_action)
      ) {
        this._editorChoices.click_action = "none";
      }
      this._editorData.click_action = this._editorChoices.click_action;
    }
    // Scene cycling and "no action" show no short-press target. A binding that
    // still stores one is shown without it, so the next save drops it and it
    // can no longer count as a missing target nobody can see.
    if (["scenes", "none"].includes(this._editorChoices.click_action)) {
      delete this._editorData.click_target;
    }
    this._editorBaseline = this._editorSnapshot();
  }

  // A double or triple press is off without a target, otherwise it does what
  // its stored action says; a binding saved before the choice existed has none
  // and toggled.
  _storedAction(press) {
    const { action, target } = GESTURE_FIELDS[press];
    const entity = this._editorData[target];
    if (this._editorData[action] === "run") return "run";
    if (!entity) return "none";
    const stored = actionFor(
      targetKind(entity),
      this._editorData[action] || "toggle",
    );
    this._editorData[action] = stored;
    return stored;
  }

  _editorSnapshot() {
    return JSON.stringify({
      data: this._editorData,
      choices: this._editorChoices,
      refused: [...(this._refusedText ?? [])],
    });
  }

  _editorDirty() {
    return (
      this._editorData !== null && this._editorSnapshot() !== this._editorBaseline
    );
  }

  // Discard closes an untouched editor at once. With unsaved changes the
  // first press arms it ("Discard?") and only a second press throws them
  // away: a press within half a second of arming is a double click, not a
  // decision, and an armed button falls back after four seconds.
  _discard() {
    const number = this._editingChannel;
    const armed = this._discardArmed;
    if (!this._editorDirty()) {
      // A save may have left nothing to throw away since the question came up.
      this._closeEditor();
      if (armed?.then) {
        armed.then();
        return;
      }
      this._render();
      this._focusEdit(number);
      return;
    }
    if (!armed) {
      this._armDiscard(null);
      return;
    }
    if (Date.now() - armed.at < DISCARD_DOUBLE_CLICK_MS) return;
    const then = armed.then;
    this._closeEditor();
    if (then) {
      then();
      return;
    }
    this._render();
    this._focusEdit(number);
  }

  _armDiscard(then) {
    this._disarmDiscard();
    this._discardArmed = { then, at: Date.now() };
    this._discardTimer = setTimeout(() => {
      this._disarmDiscard();
      this._render();
    }, DISCARD_ARMED_MS);
    this._render();
  }

  _disarmDiscard() {
    if (this._discardTimer) clearTimeout(this._discardTimer);
    this._discardTimer = null;
    this._discardArmed = null;
  }

  // Opening another channel over unsaved changes arms the open editor's
  // Discard, with the other channel to follow, and brings it into view.
  _requestEditor(device, control) {
    const number = this._controlNumber(device, control);
    if (this._editingChannel === number || !this._editorDirty()) {
      this._startEditor(device, control);
      return;
    }
    this._askToDiscard(() => this._startEditor(device, control));
  }

  // "Discard" and "Discard?" share one cell, so arming does not resize it.
  // The id is what _render() uses to give keyboard focus back, so it names
  // the device, the control and which of the two buttons this is.
  _discardButton(number, where) {
    const button = el("button", "action-button discard-button");
    button.id = `discard-${this._open}-${number}-${where}`;
    button.type = "button";
    button.disabled = this._editorBusy;
    const armed = Boolean(this._discardArmed);
    if (armed) button.dataset.armed = "true";
    for (const [key, shown] of [
      ["discard_changes", !armed],
      ["discard_armed", armed],
    ]) {
      const label = el("span", null, this._t(key));
      if (!shown) {
        label.dataset.hidden = "true";
        label.setAttribute("aria-hidden", "true");
      }
      button.appendChild(label);
    }
    button.addEventListener("click", () => this._discard());
    return button;
  }

  // What the server cannot check, because the draft it receives no longer
  // says it: a chosen scene cycle or toggle that was left empty.
  _choiceErrors() {
    const errors = {};
    const data = this._editorData;
    const choices = this._editorChoices;
    if (choices.click_action === "scenes" && !data.scenes?.length) {
      errors.scenes = "scenes_required";
    }
    const enabled = (press) =>
      choices[press] && choices[press] !== "none" && choices[press] !== "run";
    if (enabled("double_press") && !data.double_press_target) {
      errors.double_press_target = "target_required";
    }
    if (enabled("triple_press") && !data.triple_press_target) {
      errors.triple_press_target = "target_required";
    }
    // A gesture set to run needs something to run.
    for (const [choice, key, field] of [
      [choices.click_action, "click_sequence", "click_action"],
      [choices.double_press, "double_press_sequence", "double_press_action"],
      [choices.triple_press, "triple_press_sequence", "triple_press_action"],
      [data.hold_action, "hold_sequence", "hold_action"],
    ]) {
      if (choice !== "run") continue;
      const actions = data[key] || [];
      const refused = [...(this._refusedText?.keys() ?? [])].some((k) =>
        k.startsWith(`${key}|`),
      );
      if (refused) errors[field] = "actions_invalid";
      else if (!actions.length) errors[field] = "actions_required";
      // A row added and not yet given an action.
      else if (actions.some((item) => isSimpleAction(item) && !(item.action ?? item.service))) {
        errors[field] = "actions_incomplete";
      }
    }
    return errors;
  }

  // Leaving scenes or a toggle drops what only that choice used, so what is
  // saved is what the form shows. Choosing "cycle scenes" leaves the stored
  // short-press action alone: the runtime ignores it while scenes exist.
  _chooseGesture(name, next) {
    this._editorChoices[name] = next;
    if (name === "click_action") {
      this._editorChanged("scenes");
      // Neither choice shows the target picker, so the target goes with it.
      if (["scenes", "none", "run"].includes(next)) {
        delete this._editorData.click_target;
      }
      if (next === "scenes") {
        // Cycling scenes replaces the short press, which then cannot run actions.
        if (this._editorData.click_action === "run") this._editorData.click_action = "toggle";
        return;
      }
      this._editorData.click_action = next;
      if (this._editorData.scenes) this._editorData.scenes = [];
    } else {
      this._editorChanged(`${name}_target`);
      if (next === "none") {
        delete this._editorData[`${name}_target`];
        delete this._editorData[`${name}_action`];
      } else {
        this._editorData[`${name}_action`] = next;
        if (next === "run") delete this._editorData[`${name}_target`];
      }
    }
  }

  // The words for the actions of one gesture, per kind of target. Scene
  // cycling is a choice of the short press alone, and "no action" of every
  // gesture but the hold, which has its own mode for it.
  // The verbs come from the server's table (gesture_verbs.py), by the kind of
  // entity; a backend that predates it offers the three words it always had.
  _verbsFor(target) {
    const verbs = this._schema().gesture_verbs?.[domainOf(target)];
    return verbs || ["toggle", "on", "off"];
  }

  _verbLabel(target, verb) {
    const kind = targetKind(target);
    return this._t(kind === "other" ? `click_${verb}` : `click_${kind}_${verb}`);
  }

  _actionOptions(target, { scenes = false, none = true, run = true } = {}) {
    const options = this._verbsFor(target).map((action) => ({
      value: action,
      label: this._verbLabel(target, action),
    }));
    if (run) options.push({ value: "run", label: this._t("click_run") });
    if (scenes) options.push({ value: "scenes", label: this._t("click_scenes") });
    if (none) options.push({ value: "none", label: this._t("click_none") });
    return options;
  }

  // What running or toggling a script means for the script, said where the
  // choice is made: variables travel only with "run".
  _actionHelp(target, action) {
    if (domainOf(target) === "cover" && ["open", "toggle"].includes(action)) {
      const deviceClass = this._hass?.states?.[target]?.attributes?.device_class;
      if (OPENING_COVERS.includes(deviceClass)) return this._t("cover_open_warning");
    }
    if (targetKind(target) !== "script") return undefined;
    if (action === "on") return this._t("script_run_help");
    if (action === "toggle") return this._t("script_toggle_help");
    return undefined;
  }

  // A new kind of target brings its own sensible action: a scene or a script
  // is run, anything else is toggled. The same kind keeps what was chosen.
  _retarget(gesture, previous, next) {
    // A wheel's short press with no target of its own acts on the rotation
    // target, so clearing the target hands the choice to that one.
    const effective = next || (gesture === "click" ? this._editorData.target : undefined);
    if (!effective) return;
    const { action } = GESTURE_FIELDS[gesture];
    const verbs = this._verbsFor(effective);
    const current =
      gesture === "click"
        ? this._editorChoices.click_action
        : gesture === "hold"
          ? this._editorData[action]
          : this._editorChoices[gesture];
    // What was chosen stays while the new target is the same kind and can do
    // it; otherwise the new target brings its own: run for a scene or a script,
    // toggle where there is one, else its first verb.
    const sameKind = targetKind(previous) === targetKind(effective);
    if (sameKind && (current === "scenes" || current === "none" || verbs.includes(current))) return;
    const fresh =
      targetKind(effective) !== "other"
        ? "on"
        : verbs.includes("toggle")
          ? "toggle"
          : verbs[0];
    if (gesture === "double_press" || gesture === "triple_press") {
      this._editorChoices[gesture] = fresh;
    }
    if (gesture === "click" && this._editorChoices.click_action === "scenes") return;
    if (gesture === "click") this._editorChoices.click_action = fresh;
    this._editorData[action] = fresh;
  }

  // A response that rules a gesture out drops what that gesture had, as
  // leaving any choice does; the gesture's section then says why it is empty.
  _chooseResponse(next) {
    this._editorData.button_response = next;
    for (const gesture of RESPONSE_EXCLUDES[next] || []) {
      if (gesture === "hold") {
        this._editorData.hold_action = "none";
        this._editorChanged("hold_target");
      } else {
        this._chooseGesture(gesture, "none");
      }
    }
  }

  _entityRecords(domains) {
    const allowed = new Set(domains);
    return Object.values(this._hass?.states || {})
      .filter((state) => allowed.has(state.entity_id.split(".", 1)[0]))
      .sort((left, right) => {
        const leftName =
          left.attributes?.friendly_name || left.entity_id;
        const rightName =
          right.attributes?.friendly_name || right.entity_id;
        return leftName.localeCompare(rightName);
      });
  }

  _fieldError(name) {
    const code = this._editorErrors[name];
    return code ? this._t(`validation_${code}`) : null;
  }

  _schema() {
    return this._panel?.config?.schema || FALLBACK_SCHEMA;
  }

  _numberRange(group, name) {
    return this._schema()[group]?.[name] || FALLBACK_SCHEMA[group][name];
  }

  _fieldId(name) {
    return `binding-${this._open}-${this._editingChannel}-${name}`;
  }

  _editorChanged(name) {
    delete this._editorErrors[name];
    this._editorMessage = null;
  }

  // Home Assistant's own control for a selector: the same entity picker,
  // slider and dropdown its settings pages use. The frontend offers no loader
  // a custom panel may rely on, so this returns null when the element is not
  // registered and every caller falls back to the panel's own control.
  _haSelector({ id, selector, value, label, helper, required, onChange }) {
    if (!customElements.get("ha-selector")) return null;
    const node = document.createElement("ha-selector");
    node.id = id;
    node.hass = this._hass;
    node.selector = selector;
    node.value = value;
    node.label = label;
    if (helper) node.helper = helper;
    node.required = Boolean(required);
    node.addEventListener("value-changed", (event) => {
      event.stopPropagation();
      // The selector is a controlled element: it draws the value it was
      // given, not the one it just reported. A field that changes without a
      // re-render (a number) has to be handed its new value back, or the
      // slider moves while the number beside it stays put.
      node.value = event.detail?.value;
      onChange(event.detail?.value);
    });
    return node;
  }

  _selectSelector(options) {
    return { select: { options, mode: "dropdown" } };
  }

  _entitySelector(domains, exclude, multiple = false) {
    const entity = { domain: [...domains] };
    if (exclude?.length) entity.exclude_entities = [...exclude];
    if (multiple) entity.multiple = true;
    return { entity };
  }

  _numberSelector(range) {
    const number = {
      min: range.min,
      max: range.max,
      step: range.step,
      mode: "slider",
    };
    if (range.unit) number.unit_of_measurement = range.unit;
    return { number };
  }

  _field(wide) {
    const wrap = el("div", "field");
    if (wide) wrap.dataset.wide = "true";
    return wrap;
  }

  // -- the actions a gesture runs ---------------------------------------------
  // Written the way an automation writes its actions and stored as that list.
  // Home Assistant's own editor is used when it can be loaded; otherwise a
  // simple list and a JSON box edit the very same data.

  _sequenceOf(field) {
    const value = this._editorData[field];
    return Array.isArray(value) ? value : [];
  }

  // Text in a box of the simple list that was refused. The list it was meant to
  // replace is still in the draft, so saving would quietly keep the old one:
  // the text is kept and put back whenever the form is drawn, until it is
  // corrected, and saving is refused meanwhile.
  _refuse(key, text) {
    (this._refusedText ??= new Map()).set(key, text);
  }

  _shiftRefused(field, removed) {
    const prefix = `${field}|data|`;
    const kept = [...(this._refusedText ?? [])].filter(([key]) => !key.startsWith(prefix));
    const moved = [...(this._refusedText ?? [])]
      .filter(([key]) => key.startsWith(prefix))
      .map(([key, text]) => [Number(key.slice(prefix.length)), text])
      .filter(([at]) => at !== removed)
      .map(([at, text]) => [`${prefix}${at > removed ? at - 1 : at}`, text]);
    this._refusedText = new Map([...kept, ...moved]);
  }

  // Draws again a moment later, after a click that may be on its way.
  _renderLater() {
    clearTimeout(this._renderLaterTimer);
    this._renderLaterTimer = setTimeout(() => {
      // Someone already moved into another box: drawing now would take the text
      // typed there. The form draws when the focus leaves it.
      if (this._editingChannel !== null && this._formHasFocus()) {
        this._renderDeferred = true;
      } else {
        this._render();
      }
    }, 300);
  }

  _clearRefused(prefix) {
    for (const key of [...(this._refusedText?.keys() ?? [])]) {
      if (key.startsWith(prefix)) this._refusedText.delete(key);
    }
  }

  _setSequence(field, actionField, value) {
    // The editor of Home Assistant may answer after this one was closed.
    if (!this._editorData) return;
    // The server's verdict on the old list says nothing about the new one.
    this._editorChanged(field);
    // A copy: the editors change what they are given, and the data must only
    // change through here.
    this._editorData[field] = Array.isArray(value) ? JSON.parse(JSON.stringify(value)) : [];
    this._editorChanged(actionField);
  }

  // Starts loading Home Assistant's editor the first time someone needs it.
  _ensureActionEditor() {
    if (this._actionEditor) return;
    this._actionEditor = "loading";
    loadActionEditor(this._hass).then((loaded) => {
      this._actionEditor = loaded ? "ha" : "form";
      if (this._editingChannel !== null && this._formHasFocus()) {
        this._renderDeferred = true;
      } else {
        this._render();
      }
    });
  }

  _actionsEditor(field, actionField) {
    const wrap = this._field(true);
    wrap.dataset.actions = "true";
    wrap.appendChild(el("span", "selector-label", this._t("actions_label")));
    wrap.appendChild(el("p", "field-help", this._t("actions_help")));
    this._ensureActionEditor();
    let node = null;
    if (this._actionEditor === "ha") {
      // One editor per field, kept while the form is drawn again: Home Assistant's
      // "add an action" dialog lives outside this panel, and an answer from it
      // must find the editor it came from.
      this._actionNodes ??= {};
      node = this._actionNodes[field];
      if (!node) {
        node = this._haSelector({
          id: this._fieldId(field),
          selector: { action: {} },
          // The editor changes what it is given in place: it gets a copy. No
          // re-render on a change, or the editor would be rebuilt under the
          // person's hands.
          value: JSON.parse(JSON.stringify(this._sequenceOf(field))),
          required: false,
          onChange: (next) => this._setSequence(field, actionField, next),
        });
        if (node) this._actionNodes[field] = node;
      }
    }
    if (node) {
      wrap.appendChild(node);
    } else if (this._actionEditor === "loading") {
      wrap.appendChild(el("p", "field-help", this._t("actions_loading")));
    } else {
      wrap.appendChild(el("p", "field-help", this._t("actions_fallback")));
      wrap.appendChild(this._actionsForm(field, actionField));
    }
    // What the server refused about the list is said under the editor.
    this._fieldErrorNode(wrap, field, null);
    return wrap;
  }

  _serviceNames(current) {
    const names = Object.entries(this._hass?.services || {})
      .flatMap(([domain, services]) =>
        Object.keys(services).map((service) => `${domain}.${service}`),
      )
      .sort();
    if (current && !names.includes(current)) names.unshift(current);
    return names;
  }

  _actionsForm(field, actionField) {
    const box = el("div", "actions-form");
    const items = this._sequenceOf(field);
    // What the rows show is stale once the JSON box replaced the list: a click
    // on a row then only shows the real list and the person clicks again.
    let stale = false;
    // Everything below changes the list as it is now, never the list as it was
    // when this was drawn. A click on a button redraws at once. A change made by
    // leaving a box does not redraw at all (the box already shows it), and the
    // JSON box redraws a little later: leaving a box may be a click on Save, and
    // a redraw before that click arrives would take the button away.
    const commit = (next, { replace = false, removed = null, redraw = true } = {}) => {
      if (!replace && stale) {
        this._render();
        return;
      }
      if (replace) {
        this._clearRefused(`${field}|`);
        stale = true;
      }
      if (removed !== null) this._shiftRefused(field, removed);
      this._setSequence(field, actionField, next);
      if (!redraw) return;
      if (replace) this._renderLater();
      else this._render();
    };
    if (!items.length) box.appendChild(el("p", "field-help", this._t("actions_empty")));
    items.forEach((item, index) => {
      const row = el("div", "actions-row");
      if (isSimpleAction(item)) {
        row.appendChild(
          this._actionRow(
            field,
            item,
            index,
            (changed) =>
              commit(
                this._sequenceOf(field).map((other, at) =>
                  at === index ? changed : other,
                ),
                { redraw: false },
              ),
          ),
        );
      } else {
        row.appendChild(
          el(
            "p",
            "field-help",
            `${this._t("actions_complex")} ${JSON.stringify(item).slice(0, 160)}`,
          ),
        );
      }
      const remove = el("button", "action-button", this._t("actions_remove"));
      remove.type = "button";
      remove.addEventListener("click", () =>
        commit(
          this._sequenceOf(field).filter((_, at) => at !== index),
          { removed: index },
        ),
      );
      row.appendChild(remove);
      box.appendChild(row);
    });
    const add = el("button", "action-button", this._t("actions_add"));
    add.type = "button";
    add.addEventListener("click", () =>
      commit([...this._sequenceOf(field), { action: "" }]),
    );
    box.appendChild(add);
    box.appendChild(this._actionsJson(field, items, commit));
    return box;
  }

  // One plain action: which service, on which entities, with what data.
  _actionRow(field, drawnItem, index, change) {
    const fields = el("div", "actions-fields");
    // The row as it is now: an edit made in another box of the row before the
    // form was drawn again is part of it.
    const current = () => this._sequenceOf(field)[index] ?? drawnItem;
    const item = drawnItem;
    const id = `${this._fieldId(field)}-${index}`;
    const key = "action" in item ? "action" : "service";

    const pick = el("div", "field");
    this._nativeSelect(
      pick,
      `${id}-service`,
      this._t("actions_service"),
      undefined,
      this._serviceNames(item[key]).map((name) => ({ value: name, label: name })),
      {
        value: item[key],
        emptyLabel: this._t("actions_choose"),
        onChange: (next) => change({ ...current(), [key]: next }),
      },
    );
    fields.appendChild(pick);

    const target = el("div", "field");
    const targetLabel = el("label", null, this._t("actions_target_ids"));
    targetLabel.htmlFor = `${id}-target`;
    const targetInput = el("input");
    targetInput.id = `${id}-target`;
    targetInput.type = "text";
    targetInput.value = [].concat(item.target?.entity_id ?? []).join(", ");
    targetInput.addEventListener("change", () => {
      const ids = targetInput.value
        .split(",")
        .map((part) => part.trim())
        .filter(Boolean);
      // Areas, devices and labels in the target are kept as they are.
      const base = current();
      const next = { ...base };
      const kept = { ...(base.target || {}) };
      if (ids.length) kept.entity_id = ids;
      else delete kept.entity_id;
      if (Object.keys(kept).length) next.target = kept;
      else delete next.target;
      change(next);
    });
    target.append(targetLabel, targetInput);
    fields.appendChild(target);

    const data = el("div", "field");
    const dataLabel = el("label", null, this._t("actions_data"));
    dataLabel.htmlFor = `${id}-data`;
    const dataKey = `${field}|data|${index}`;
    const refusedData = this._refusedText?.get(dataKey);
    const dataNote = el("span", "field-error", this._t("actions_json_invalid"));
    dataNote.hidden = refusedData === undefined;
    const dataInput = el("textarea");
    dataInput.id = `${id}-data`;
    dataInput.value =
      refusedData ?? (item.data ? JSON.stringify(item.data, null, 2) : "");
    if (refusedData !== undefined) dataInput.setAttribute("aria-invalid", "true");
    dataInput.addEventListener("change", () => {
      const text = dataInput.value.trim();
      let parsed;
      try {
        parsed = text ? JSON.parse(text) : undefined;
        if (
          parsed !== undefined &&
          (parsed === null || typeof parsed !== "object" || Array.isArray(parsed))
        ) {
          throw new Error("not an object");
        }
      } catch {
        dataInput.setAttribute("aria-invalid", "true");
        dataNote.hidden = false;
        this._refuse(dataKey, dataInput.value);
        return;
      }
      this._refusedText?.delete(dataKey);
      const next = { ...current() };
      if (parsed && Object.keys(parsed).length) next.data = parsed;
      else delete next.data;
      change(next);
    });
    data.append(dataLabel, dataInput, dataNote);
    fields.appendChild(data);
    return fields;
  }

  // The whole list as JSON: the way to write what the simple list cannot (a
  // delay, a condition, a choice), and to paste actions from an automation.
  _actionsJson(field, items, commit) {
    const wrap = el("div", "field");
    const id = `${this._fieldId(field)}-json`;
    const label = el("label", null, this._t("actions_json"));
    label.htmlFor = id;
    const jsonKey = `${field}|json`;
    const refusedJson = this._refusedText?.get(jsonKey);
    const note = el("span", "field-error", this._t("actions_json_invalid"));
    note.hidden = refusedJson === undefined;
    const input = el("textarea");
    input.id = id;
    input.value = refusedJson ?? JSON.stringify(items, null, 2);
    if (refusedJson !== undefined) input.setAttribute("aria-invalid", "true");
    input.addEventListener("change", () => {
      let parsed;
      try {
        parsed = JSON.parse(input.value.trim() || "[]");
        if (!Array.isArray(parsed)) throw new Error("not a list");
      } catch {
        input.setAttribute("aria-invalid", "true");
        note.hidden = false;
        this._refuse(jsonKey, input.value);
        return;
      }
      commit(parsed, { replace: true });
    });
    wrap.append(label, input, note);
    return wrap;
  }

  _fieldErrorNode(wrap, name, control) {
    const error = this._fieldError(name);
    if (!error) return;
    const node = el("span", "field-error", error);
    node.id = `${this._fieldId(name)}-error`;
    if (control?.setAttribute) control.setAttribute("aria-describedby", node.id);
    wrap.appendChild(node);
  }

  // The panel's own dropdown, used when Home Assistant's is not available.
  _nativeSelect(
    wrap,
    id,
    label,
    help,
    options,
    { emptyLabel, value, onChange, hiddenLabel = false },
  ) {
    if (!hiddenLabel) {
      const labelNode = el("label", null, label);
      labelNode.htmlFor = id;
      wrap.appendChild(labelNode);
    }
    const select = el("select");
    select.id = id;
    if (hiddenLabel) select.setAttribute("aria-label", label);
    if (emptyLabel !== undefined) {
      // An empty optional target does not always mean "nothing happens", so the
      // placeholder must say what leaving it empty actually does.
      const empty = el("option", null, emptyLabel);
      empty.value = "";
      select.appendChild(empty);
    } else {
      select.required = true;
    }
    for (const option of options) {
      const item = el("option", null, option.label);
      item.value = option.value;
      select.appendChild(item);
    }
    select.value = value ?? "";
    select.addEventListener("change", () => onChange(select.value));
    wrap.appendChild(select);
    // Help under the control, where Home Assistant's own selector puts it, so
    // controls beside each other line up whatever their help text's length.
    if (help) wrap.appendChild(el("span", "field-help", help));
    return select;
  }

  // The panel's own several-entity picker, used when Home Assistant's is not
  // available: one checkbox per entity. Not a native multi-select, which
  // hides its selection behind a modifier key.
  _nativeChecklist(wrap, id, label, help, options, { value, onChange }) {
    const group = el("fieldset", "field-checklist");
    group.id = id;
    group.appendChild(el("legend", null, label));
    if (help) group.appendChild(el("span", "field-help", help));
    const chosen = new Set(targetList(value));
    const boxes = [];
    for (const option of options) {
      const row = el("label", "field-check");
      const box = el("input");
      box.type = "checkbox";
      box.value = option.value;
      box.checked = chosen.has(option.value);
      box.addEventListener("change", () =>
        onChange(boxes.filter((item) => item.checked).map((item) => item.value)),
      );
      boxes.push(box);
      row.appendChild(box);
      row.appendChild(document.createTextNode(` ${option.label}`));
      group.appendChild(row);
    }
    wrap.appendChild(group);
    return group;
  }

  _selectField(
    name,
    label,
    options,
    { help, wide = false, value = this._editorData[name] ?? "", onChoose } = {},
  ) {
    const wrap = this._field(wide);
    const id = this._fieldId(name);
    const onChange = (next) => {
      if (onChoose) onChoose(next);
      else this._editorData[name] = next || undefined;
      this._editorChanged(name);
      this._render();
    };
    // Home Assistant's dropdown floats its label inside the box, while its
    // entity picker and slider put theirs above. Beside each other the boxes
    // then start at different heights, so the dropdown's label goes above too.
    let control = this._haSelector({
      id,
      selector: this._selectSelector(options),
      value,
      helper: help,
      required: true,
      onChange,
    });
    if (control) {
      wrap.appendChild(el("span", "selector-label", label));
      wrap.appendChild(control);
    } else {
      control = this._nativeSelect(wrap, id, label, help, options, { value, onChange });
    }
    this._fieldErrorNode(wrap, name, control);
    return wrap;
  }

  // emptyLabel names what an empty optional target does. The native dropdown
  // shows it as its empty option; Home Assistant's picker has no such option,
  // so there the same fact goes under the field as emptyHelp.
  //
  // multiple lets the field hold several entities. The draft then stores one
  // entity as a plain string and several as a list, the same shapes the
  // server stores, so an untouched single-light binding saves unchanged.
  _entityField(
    name,
    label,
    domains,
    {
      optional = false,
      help,
      wide = false,
      emptyLabel,
      emptyHelp,
      multiple = false,
      onTarget,
    } = {},
  ) {
    const wrap = this._field(wide);
    const id = this._fieldId(name);
    const stored = this._editorData[name];
    // A list left over from a light mode shows its first entity in a
    // single-entity field; saving it as is lets the server explain why.
    const current = multiple
      ? targetList(stored)
      : Array.isArray(stored)
        ? stored[0]
        : stored;
    const onChange = (next) => {
      if (onTarget) onTarget(current, next);
      if (multiple) {
        const picked = [...new Set(targetList(next))];
        this._editorData[name] =
          picked.length > 1 ? picked : picked[0] || undefined;
      } else {
        this._editorData[name] = next || undefined;
      }
      this._editorChanged(name);
      this._render();
    };
    let control = this._haSelector({
      id,
      selector: this._entitySelector(domains, undefined, multiple),
      value: current,
      label,
      helper: help || (optional ? emptyHelp : undefined),
      required: !optional,
      onChange,
    });
    if (control) {
      wrap.appendChild(control);
    } else {
      const options = this._entityRecords(domains).map((state) => ({
        value: state.entity_id,
        label: `${state.attributes?.friendly_name || state.entity_id} · ${state.entity_id}`,
      }));
      for (const entityId of targetList(current).reverse()) {
        if (!options.some((option) => option.value === entityId)) {
          options.unshift({ value: entityId, label: entityId });
        }
      }
      control = multiple
        ? this._nativeChecklist(wrap, id, label, help, options, {
            value: current,
            onChange,
          })
        : this._nativeSelect(wrap, id, label, help, options, {
            emptyLabel: optional ? emptyLabel || this._t("target_none") : undefined,
            value: current,
            onChange,
          });
    }
    this._fieldErrorNode(wrap, name, control);
    return wrap;
  }

  // One number control for both forms. The caller owns what a change does:
  // a binding field updates the draft quietly, so typing keeps the caret.
  _numberControl({ id, label, help, range, value, onChange }) {
    const wrap = this._field(false);
    let control = this._haSelector({
      id,
      selector: this._numberSelector(range),
      value,
      label,
      helper: help,
      required: true,
      onChange: (next) => onChange(Number(next)),
    });
    if (control) {
      wrap.appendChild(control);
      return { wrap, control };
    }
    const labelNode = el("label", null, label);
    labelNode.htmlFor = id;
    wrap.appendChild(labelNode);
    const row = el("div", "number-input");
    control = el("input");
    control.id = id;
    control.type = "number";
    control.required = true;
    control.min = String(range.min);
    control.max = String(range.max);
    control.step = String(range.step);
    control.value = String(value ?? "");
    control.addEventListener("input", () => onChange(Number(control.value)));
    row.appendChild(control);
    // The unit sits beside the value it qualifies, not in a line of help text.
    if (range.unit) row.appendChild(el("span", "number-unit", range.unit));
    wrap.appendChild(row);
    if (help) wrap.appendChild(el("span", "field-help", help));
    return { wrap, control };
  }

  _numberField(name, label, { help, fallback } = {}) {
    const { wrap, control } = this._numberControl({
      id: this._fieldId(name),
      label,
      help,
      range: this._numberRange("binding_numbers", name),
      // A setting nobody changed is not stored; the field still shows it.
      value: this._editorData[name] ?? fallback,
      onChange: (next) => {
        this._editorData[name] = next;
        this._editorChanged(name);
      },
    });
    this._fieldErrorNode(wrap, name, control);
    return wrap;
  }

  // One section per gesture, in the order and with the glyphs of the
  // gesture ledger above, so the editor reads as that ledger opened up.
  _formSection(parent, gesture) {
    const section = el("section", "form-section");
    const title = el("h4", "form-section-title");
    title.id = `${this._fieldId(gesture)}-title`;
    title.appendChild(gestureGlyph(gesture));
    title.appendChild(
      el(
        "span",
        null,
        this._t(
          ["rotation", "turn_on"].includes(gesture)
            ? `section_${gesture}`
            : `binding_gesture_${gesture}`,
        ),
      ),
    );
    section.setAttribute("aria-labelledby", title.id);
    section.appendChild(title);
    const grid = el("div", "form-grid");
    section.appendChild(grid);
    parent.appendChild(section);
    return grid;
  }

  _sceneName(entityId) {
    return this._hass?.states?.[entityId]?.attributes?.friendly_name || entityId;
  }

  _sceneAdd(entityId) {
    const scenes = this._editorData.scenes || [];
    if (!entityId || scenes.includes(entityId)) return;
    this._editorData.scenes = [...scenes, entityId];
    this._editorChanged("scenes");
  }

  _sceneRemove(index) {
    this._editorData.scenes = (this._editorData.scenes || []).filter(
      (_scene, position) => position !== index,
    );
    this._editorChanged("scenes");
  }

  _sceneMove(index, delta) {
    const scenes = [...(this._editorData.scenes || [])];
    const to = index + delta;
    if (to < 0 || to >= scenes.length) return;
    [scenes[index], scenes[to]] = [scenes[to], scenes[index]];
    this._editorData.scenes = scenes;
    this._editorChanged("scenes");
  }

  _sceneButton(kind, path, labelKey, entityId, disabled, handler) {
    const button = el("button", "icon-button scene-button");
    button.type = "button";
    // Keyed by the scene, not its position, so focus follows the scene when
    // it moves and repeated presses keep moving the same one.
    button.id = `${this._fieldId("scenes")}-${kind}-${entityId}`;
    const label = this._t(labelKey, { scene: this._sceneName(entityId) });
    button.setAttribute("aria-label", label);
    button.title = label;
    button.disabled = disabled;
    button.appendChild(svg(path));
    button.addEventListener("click", () => {
      handler();
      this._render();
    });
    return button;
  }

  // Scene cycling follows the order of this list, so the list has to show an
  // order and let it be changed. A multi-select can do neither.
  _scenesField() {
    // In the target column: the scenes are what a cycling short press acts on.
    const wrap = this._field(false);
    wrap.appendChild(el("span", "field-label", this._t("field_scenes")));
    wrap.appendChild(el("span", "field-help", this._t("field_scenes_help")));
    const scenes = this._editorData.scenes || [];
    // "Add a scene" is the list's last row, so it reads as part of the list
    // rather than as a field of its own beside it.
    const list = el("ol", "scene-list");
    scenes.forEach((entityId, index) => {
      const item = el("li", "scene-item");
      item.appendChild(el("span", "scene-order", String(index + 1)));
      item.appendChild(el("span", "scene-name", this._sceneName(entityId)));
      const controls = el("span", "scene-controls");
      controls.appendChild(
        this._sceneButton("up", ICON.arrowUp, "scene_move_up", entityId, index === 0, () =>
          this._sceneMove(index, -1),
        ),
      );
      controls.appendChild(
        this._sceneButton(
          "down",
          ICON.arrowDown,
          "scene_move_down",
          entityId,
          index === scenes.length - 1,
          () => this._sceneMove(index, 1),
        ),
      );
      controls.appendChild(
        this._sceneButton("remove", ICON.remove, "scene_remove", entityId, false, () =>
          this._sceneRemove(index),
        ),
      );
      item.appendChild(controls);
      list.appendChild(item);
    });
    const addRow = el("li", "scene-item scene-add-row");
    list.appendChild(addRow);
    wrap.appendChild(list);
    const id = `${this._fieldId("scenes")}-add`;
    const onChange = (next) => {
      this._sceneAdd(next);
      this._render();
    };
    const add = this._haSelector({
      id,
      selector: this._entitySelector(["scene"], scenes),
      value: undefined,
      label: this._t("scene_add"),
      required: false,
      onChange,
    });
    if (add) {
      addRow.appendChild(add);
    } else {
      const options = this._entityRecords(["scene"])
        .filter((state) => !scenes.includes(state.entity_id))
        .map((state) => ({
          value: state.entity_id,
          label: `${state.attributes?.friendly_name || state.entity_id} · ${state.entity_id}`,
        }));
      const shell = el("div", "scene-add");
      this._nativeSelect(shell, id, this._t("scene_add"), null, options, {
        emptyLabel: this._t("scene_add_placeholder"),
        value: "",
        onChange,
        hiddenLabel: true,
      });
      addRow.appendChild(shell);
    }
    this._fieldErrorNode(wrap, "scenes", null);
    return wrap;
  }

  async _refreshSnapshot() {
    this._snapshot = await this._hass.callWS({
      type: OVERVIEW,
      language: this._lang(),
    });
  }

  async _saveBinding(wheel, control) {
    if (this._editorBusy) return;
    const choiceErrors = this._choiceErrors();
    if (Object.keys(choiceErrors).length) {
      this._editorErrors = choiceErrors;
      this._editorMessage = this._t("binding_validation_failed");
      this._render();
      return;
    }
    this._editorBusy = true;
    this._editorErrors = {};
    this._editorMessage = null;
    this._render();
    try {
      const number = this._controlNumber(wheel, control);
      const response = await this._hass.callWS({
        type: BINDING_SAVE,
        wheel: wheel.key,
        [wheel.variant === "dual_button" ? "button" : "channel"]: number,
        data: this._editorData,
        binding_id: this._editorBinding?.id,
        expected_revision: this._editorBinding?.revision,
      });
      if (!response.ok) {
        if (response.error === "validation") {
          this._editorErrors = response.fields || {};
          if (ROTATION_MORE_FIELDS.some((field) => field in this._editorErrors)) {
            this._advancedOpen = true;
          }
          this._editorMessage = this._t("binding_validation_failed");
        } else if (response.error === "conflict") {
          this._editorBinding = response.binding;
          this._loadEditor(
            wheel.variant === "dual_button",
            response.binding?.data,
          );
          this._editorMessage = this._t("binding_conflict");
        } else {
          this._editorMessage = this._t(`binding_error_${response.error}`);
        }
        return;
      }
      await this._refreshSnapshot();
      const refreshedWheel = this._snapshot.wheels.find(
        (item) => item.key === wheel.key,
      );
      const refreshedControl = this._controlsFor(refreshedWheel).find(
        (item) => this._controlNumber(refreshedWheel, item) === number,
      );
      this._editorBinding = refreshedControl?.binding || response.binding;
      this._loadEditor(
        wheel.variant === "dual_button",
        this._editorBinding?.data,
      );
      this._editorMessage = this._t("binding_saved");
    } catch (err) {
      this._editorMessage = this._t("binding_save_failed", {
        error: this._message(err),
      });
    } finally {
      this._editorBusy = false;
      if (!this._leaveAfterBusy()) this._render();
    }
  }

  async _deleteBinding() {
    if (this._editorBusy || !this._editorBinding) return;
    const number = this._editingChannel;
    this._editorBusy = true;
    this._editorMessage = null;
    this._render();
    try {
      const response = await this._hass.callWS({
        type: BINDING_DELETE,
        binding_id: this._editorBinding.id,
        expected_revision: this._editorBinding.revision,
      });
      if (!response.ok) {
        if (response.error === "conflict") {
          this._editorBinding = response.binding;
          this._loadEditor(
            this._editingKind === "button",
            response.binding?.data,
          );
          this._editorMessage = this._t("binding_conflict");
        } else {
          this._editorMessage = this._t(`binding_error_${response.error}`);
        }
        return;
      }
      await this._refreshSnapshot();
      this._closeEditor();
    } catch (err) {
      this._editorMessage = this._t("binding_delete_failed", {
        error: this._message(err),
      });
    } finally {
      this._editorBusy = false;
      if (!this._leaveAfterBusy()) {
        this._render();
        if (this._editingChannel === null) this._focusEdit(number);
      }
    }
  }

  _bindingForm(wheel, control) {
    const isButton = wheel.variant === "dual_button";
    const number = this._controlNumber(wheel, control);
    const form = el("form", "binding-form");
    form.tabIndex = -1;
    form.setAttribute(
      "aria-label",
      this._t(
        isButton ? "binding_editor_button_title" : "binding_editor_title",
        isButton ? { button: number } : { channel: number },
      ),
    );
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      this._saveBinding(wheel, control);
    });
    form.addEventListener("focusout", () => {
      if (!this._renderDeferred) return;
      setTimeout(() => {
        if (!this._renderDeferred || this._formHasFocus()) return;
        this._renderDeferred = false;
        this._render();
      }, 0);
    });

    if (this._editorMessage) {
      const message = el("p", "form-message", this._editorMessage);
      message.setAttribute("role", "status");
      form.appendChild(message);
    }

    // The gesture ledger above lists rotation, short, double, triple and hold
    // as one sequence. The editor follows that same order, and one grid row
    // carries one gesture: its action beside its target. Fields are grouped by
    // what they belong to, never by how advanced they are — a double press is
    // no more advanced than a short press.
    const sections = el("div", "form-sections");
    const pressDomains = this._schema().press_target_domains;

    if (!isButton) {
      const rotation = this._formSection(sections, "rotation");
      rotation.appendChild(
        this._selectField(
          "mode",
          this._t("field_mode"),
          Object.keys(this._schema().mode_domains).map((mode) => ({
            value: mode,
            label: this._t(`mode_${mode}`),
          })),
        ),
      );
      const multiTarget = (this._schema().multi_target_modes || []).includes(
        this._editorData.mode,
      );
      rotation.appendChild(
        this._entityField(
          "target",
          this._t("field_target"),
          this._schema().mode_domains[this._editorData.mode] || [],
          {
            multiple: multiTarget,
            // Without a target the channel is for its presses only.
            optional: true,
            emptyLabel: this._t("target_rotation_none"),
            help: [
              multiTarget ? this._t("field_target_help") : "",
              this._t("target_rotation_none_help"),
            ]
              .filter(Boolean)
              .join(" "),
          },
        ),
      );
      rotation.appendChild(
        this._numberField("step", this._t("field_step"), {
          help: this._t("field_step_help"),
        }),
      );
      rotation.appendChild(
        this._numberField("transition", this._t("field_transition"), {
          help: this._t("field_transition_help"),
        }),
      );
      if (this._editorData.mode === "color") this._saturationFields(rotation);
      // Set-once limits of the rotation range, inside the section they
      // belong to rather than in a catch-all "advanced" group at the foot.
      const more = el("button", "more-toggle");
      more.type = "button";
      more.id = this._fieldId("rotation-more");
      more.setAttribute("aria-expanded", String(this._advancedOpen));
      more.appendChild(el("span", null, this._t("rotation_more")));
      more.appendChild(svg(ICON.chevron, "more-chevron"));
      more.addEventListener("click", () => {
        this._advancedOpen = !this._advancedOpen;
        this._render();
      });
      rotation.appendChild(more);
      if (this._advancedOpen) {
        // Full width because its help text carries the one thing a reader
        // has to know: do not correct twice.
        rotation.appendChild(
          this._selectField(
            "step_curve",
            this._t("field_step_curve"),
            ["linear", "perceptual"].map((curve) => ({
              value: curve,
              label: this._t(`step_curve_${curve}`),
            })),
            { wide: true, help: this._t("field_step_curve_help") },
          ),
        );
        // Minimum and maximum stay adjacent: one pair, one row.
        rotation.appendChild(
          this._numberField("min_brightness", this._t("field_min_brightness")),
        );
        rotation.appendChild(
          this._numberField("max_brightness", this._t("field_max_brightness")),
        );
        if (this._editorData.mode === "volume") {
          rotation.appendChild(
            this._numberField("max_volume", this._t("field_max_volume")),
          );
        }
        rotation.appendChild(
          this._numberField("acceleration", this._t("field_acceleration"), {
            help: this._t("field_acceleration_help"),
          }),
        );
        rotation.appendChild(
          this._numberField(
            "first_notch_transition",
            this._t("field_first_notch_transition"),
            { help: this._t("field_first_notch_transition_help"), fallback: 0 },
          ),
        );
        rotation.appendChild(
          this._entityField(
            "rotate_off_switch",
            this._t("field_rotate_off_switch"),
            ["switch"],
            {
              optional: true,
              wide: true,
              help: this._t("field_rotate_off_switch_help"),
            },
          ),
        );
      }
    }

    // Every press gesture is its own section: its name once, then what it
    // does and on what. Cycling scenes is one of the things a short press does,
    // not a second setting beside it - the runtime lets scenes win, so the
    // form must not show both.
    const shortPress = this._formSection(sections, "short_press");
    // Action and response share the first column, so a long scene list in
    // the second never pushes the response down.
    const pressColumn = el("div", "field-stack");
    shortPress.appendChild(pressColumn);
    pressColumn.appendChild(
      this._selectField(
        "click_action",
        this._t("gesture_action"),
        this._actionOptions(
          this._editorData.click_target || this._editorData.target,
          { scenes: !isButton },
        ),
        {
          value: this._editorChoices.click_action,
          onChoose: (next) => this._chooseGesture("click_action", next),
          help: this._actionHelp(
            this._editorData.click_target || this._editorData.target,
            this._editorChoices.click_action,
          ),
        },
      ),
    );
    const clickChoice = this._editorChoices.click_action;
    const hasRotation = !isButton && targetList(this._editorData.target).length > 0;
    if (clickChoice === "scenes") {
      shortPress.appendChild(this._scenesField());
    } else if (clickChoice === "run") {
      shortPress.appendChild(this._actionsEditor("click_sequence", "click_action"));
    } else if (clickChoice !== "none") {
      shortPress.appendChild(
        this._entityField(
          "click_target",
          this._t("gesture_target"),
          pressDomains,
          {
            optional: hasRotation,
            // A wheel with no explicit short-press target falls back to the
            // rotation target, which the gesture ledger already reports. Saying
            // "no target" here contradicted that on the same screen.
            emptyLabel: hasRotation ? this._t("target_same_as_rotation") : undefined,
            emptyHelp: hasRotation ? this._t("target_empty_is_rotation") : undefined,
            onTarget: (previous, next) => this._retarget("click", previous, next),
          },
        ),
      );
    }
    // When the short press runs decides which gestures exist at all, so it
    // sits with the short press, and the gestures it rules out say so here
    // instead of in an error on saving.
    const responsePrefix = isButton ? "dual_button_response" : "button_response";
    pressColumn.appendChild(
      this._selectField(
        "button_response",
        this._t("field_press_response"),
        ["multi_press", "fast", "instant"].map((response) => ({
          value: response,
          label: this._t(`${responsePrefix}_${response}`),
        })),
        { onChoose: (next) => this._chooseResponse(next) },
      ),
    );
    const excluded = RESPONSE_EXCLUDES[this._editorData.button_response] || [];
    const unavailable = (grid) => {
      grid.parentElement.dataset.unavailable = "true";
      grid.appendChild(
        el(
          "p",
          "gesture-unavailable",
          this._t("gesture_needs_waiting", {
            response: this._t(`${responsePrefix}_multi_press`),
          }),
        ),
      );
    };
    const multiPresses = isButton
      ? ["double_press"]
      : ["double_press", "triple_press"];
    for (const press of multiPresses) {
      const card = this._formSection(sections, press);
      if (excluded.includes(press)) {
        unavailable(card);
        continue;
      }
      card.appendChild(
        this._selectField(
          `${press}_action`,
          this._t("gesture_action"),
          this._actionOptions(this._editorData[`${press}_target`]),
          {
            value: this._editorChoices[press],
            onChoose: (next) => this._chooseGesture(press, next),
            help: this._actionHelp(
              this._editorData[`${press}_target`],
              this._editorChoices[press],
            ),
          },
        ),
      );
      if (this._editorChoices[press] === "run") {
        card.appendChild(
          this._actionsEditor(`${press}_sequence`, `${press}_action`),
        );
      } else if (this._editorChoices[press] !== "none") {
        card.appendChild(
          this._entityField(
            `${press}_target`,
            this._t("gesture_target"),
            pressDomains,
            {
              onTarget: (previous, next) => this._retarget(press, previous, next),
            },
          ),
        );
      }
    }
    const hold = this._formSection(sections, "hold");
    if (excluded.includes("hold")) {
      unavailable(hold);
    } else {
      this._holdFields(hold, isButton, pressDomains);
    }
    if (this._switchesLightOn(isButton)) this._turnOnFields(sections);
    form.appendChild(sections);

    const actions = el("div", "form-actions");
    const save = el("button", "action-button", this._t("save_binding"));
    save.id = `save-${this._open}-${this._editingChannel}-form`;
    save.type = "submit";
    save.dataset.primary = "true";
    save.disabled = this._editorBusy;
    actions.appendChild(save);
    actions.appendChild(this._discardButton(this._editingChannel, "form"));
    if (this._editorBinding) {
      const remove = el("button", "action-button", this._t("delete_binding"));
      remove.type = "button";
      remove.dataset.danger = "true";
      remove.id = `delete-${this._open}-${this._editingChannel}`;
      remove.prepend(svg(ICON.trash));
      // Pushed to the far end of the row: a slip next to Save must not land on
      // the one action that throws the binding away.
      remove.dataset.apart = "true";
      remove.disabled = this._editorBusy;
      remove.addEventListener("click", () => {
        this._deleteConfirm = true;
        this._render();
      });
      actions.appendChild(remove);
    }
    form.appendChild(actions);

    if (this._deleteConfirm) {
      const confirm = el("div", "delete-confirm");
      confirm.setAttribute("role", "alert");
      confirm.appendChild(
        el(
          "span",
          null,
          this._t(
            isButton
              ? "delete_button_binding_confirm"
              : "delete_binding_confirm",
          ),
        ),
      );
      const deleteButton = el(
        "button",
        "action-button",
        this._t("delete_binding"),
      );
      deleteButton.type = "button";
      deleteButton.dataset.danger = "true";
      deleteButton.prepend(svg(ICON.trash));
      deleteButton.addEventListener("click", () => this._deleteBinding());
      confirm.appendChild(deleteButton);
      const keep = el("button", "action-button", this._t("keep_binding"));
      keep.type = "button";
      keep.addEventListener("click", () => {
        this._deleteConfirm = false;
        this._render();
      });
      confirm.appendChild(keep);
      form.appendChild(confirm);
    }
    return form;
  }

  // Edit, or Save and Discard while editing. Both states share one grid cell
  // and the hidden one keeps its size, so the header never shifts, in any
  // language.
  _headerActions(wheel, channel, number) {
    const editing = this._editingChannel === number;
    const stack = el("div", "header-actions");
    const edit = el(
      "button",
      "action-button",
      this._t(this._isConfigured(channel) ? "edit_binding" : "add_binding"),
    );
    edit.type = "button";
    edit.id = `edit-${this._open}-${number}`;
    edit.addEventListener("click", () => this._requestEditor(wheel, channel));
    const busy = el("div", "header-editing");
    const save = el("button", "action-button", this._t("save_short"));
    save.id = `save-${this._open}-${number}-header`;
    save.type = "button";
    save.dataset.primary = "true";
    save.disabled = this._editorBusy;
    save.addEventListener("click", () => this._saveBinding(wheel, channel));
    busy.appendChild(save);
    busy.appendChild(this._discardButton(number, "header"));
    for (const [node, shown] of [[edit, !editing], [busy, editing]]) {
      if (!shown) {
        node.dataset.hidden = "true";
        node.inert = true;
      }
      stack.appendChild(node);
    }
    return stack;
  }

  _holdFields(hold, isButton, pressDomains) {
    hold.appendChild(
      this._selectField(
        "hold_action",
        this._t("gesture_action"),
        ["toggle", "ramp", "run", "none"].map((action) => ({
          value: action,
          label: this._t(`hold_${action}`),
        })),
      ),
    );
    // A wheel ramps its rotation target, whatever the hold target says; only
    // a dual button, which has no rotation, ramps the hold target.
    const holdAction = this._editorData.hold_action;
    if (holdAction === "run") {
      hold.appendChild(this._actionsEditor("hold_sequence", "hold_action"));
    } else if (holdAction !== "none" && (isButton || holdAction !== "ramp")) {
      hold.appendChild(
        this._entityField(
          "hold_target",
          this._t("gesture_target"),
          this._editorData.hold_action === "ramp"
            ? this._schema().ramp_target_domains
            : pressDomains,
          {
            optional: !isButton,
            onTarget: (previous, next) => this._retarget("hold", previous, next),
          },
        ),
      );
    }
    // What the hold does to that target, once it has one to name.
    if (holdAction === "toggle") {
      hold.appendChild(
        this._selectField(
          "hold_target_action",
          this._t("gesture_hold_effect"),
          this._actionOptions(this._editorData.hold_target, { none: false, run: false }),
          {
            // A hold with no target yet still shows what it will do.
            value: this._editorData.hold_target_action || "toggle",
            help: this._actionHelp(
              this._editorData.hold_target,
              this._editorData.hold_target_action,
            ),
          },
        ),
      );
    }
    if (holdAction === "ramp") {
      const canBounce = this._canBounce(isButton);
      // Dropped where it would do nothing, as a ramp mode the target lacks is.
      if (this._editorData.ramp_direction === "bounce" && !canBounce) {
        this._editorData.ramp_direction = "alternate";
      }
      const bounce = this._editorData.ramp_direction === "bounce";
      hold.appendChild(
        this._selectField(
          "ramp_direction",
          this._t("field_ramp_direction"),
          ["alternate", "bounce", "up", "down"]
            .filter((item) => item !== "bounce" || canBounce)
            .map((direction) => ({
              value: direction,
              label: this._t(`ramp_direction_${direction}`),
            })),
          {
            wide: true,
            // A wheel binding saved before the choice existed stores none.
            value: this._editorData.ramp_direction || "alternate",
            help:
              (isButton && this._coverHoldHelp()) ||
              (bounce ? this._t("ramp_direction_bounce_help") : undefined),
          },
        ),
      );
    }
    if (holdAction === "ramp") this._rampFields(hold, isButton);
  }

  // Turning around at the limits is for a light's brightness or white tone.
  _canBounce(isButton) {
    const data = this._editorData;
    const target = isButton ? data.hold_target : targetList(data.target)[0];
    const mode = data.ramp_mode || (isButton ? "brightness" : data.mode);
    return (
      ["brightness", "color_temp"].includes(mode) &&
      (!target || domainOf(target) === "light")
    );
  }

  // What holding a button on a cover needs said before it is saved: a cover
  // that cannot stop is not moved at all, and a hold must not open a garage or
  // a gate unnoticed.
  _coverHoldHelp() {
    const target = this._editorData.hold_target;
    if (domainOf(target) !== "cover") return undefined;
    const features =
      this._hass?.states?.[target]?.attributes?.supported_features;
    if (features !== undefined && !(features & COVER_STOP)) {
      return this._t("cover_cannot_stop");
    }
    return this._editorData.ramp_direction === "down"
      ? undefined
      : this._actionHelp(target, "open");
  }

  // Whether any press of the form can switch a light on. A form that already
  // holds such a value keeps showing it.
  _switchesLightOn(isButton) {
    const data = this._editorData;
    const choices = this._editorChoices;
    const lights = (target, action) =>
      ["toggle", "on"].includes(action || "toggle") &&
      targetList(target).some((entity) => domainOf(entity) === "light");
    return (
      ["on_brightness", "on_color_mode", "on_transition"].some((name) => data[name]) ||
      lights(data.click_target || (isButton ? undefined : data.target), choices.click_action) ||
      lights(data.double_press_target, choices.double_press) ||
      (!isButton && lights(data.triple_press_target, choices.triple_press)) ||
      (data.hold_action === "toggle" && lights(data.hold_target, data.hold_target_action))
    );
  }

  // What a press that switches a light on sets it to; nothing by default.
  _turnOnFields(sections) {
    const data = this._editorData;
    const section = this._formSection(sections, "turn_on");
    section.appendChild(
      this._selectField(
        "on_brightness_mode",
        this._t("field_on_brightness_mode"),
        ["unchanged", "set"].map((choice) => ({
          value: choice,
          label: this._t(`on_${choice}`),
        })),
        {
          value: data.on_brightness === undefined ? "unchanged" : "set",
          help: this._t("turn_on_help"),
          onChoose: (next) => {
            data.on_brightness = next === "set" ? 100 : undefined;
          },
        },
      ),
    );
    if (data.on_brightness !== undefined) {
      section.appendChild(
        this._numberField("on_brightness", this._t("field_on_brightness")),
      );
    }
    section.appendChild(
      this._selectField(
        "on_color_mode",
        this._t("field_on_color_mode"),
        [
          { value: "unchanged", label: this._t("on_unchanged") },
          ...["color_temp", "color"].map((mode) => ({
            value: mode,
            label: this._t(`on_color_mode_${mode}`),
          })),
        ],
        {
          value: data.on_color_mode || "unchanged",
          onChoose: (next) => {
            data.on_color_mode = next === "unchanged" ? undefined : next;
            data.on_kelvin = next === "color_temp" ? 2700 : undefined;
            data.on_hue = next === "color" ? 30 : undefined;
            data.on_saturation = next === "color" ? 100 : undefined;
          },
        },
      ),
    );
    if (data.on_color_mode === "color_temp") {
      section.appendChild(this._numberField("on_kelvin", this._t("field_on_kelvin")));
    }
    if (data.on_color_mode === "color") {
      section.appendChild(
        this._numberField("on_hue", this._t("field_on_hue"), {
          help: this._t("field_on_hue_help"),
        }),
      );
      section.appendChild(
        this._numberField("on_saturation", this._t("field_on_saturation"), {
          fallback: 100,
        }),
      );
    }
    section.appendChild(
      this._numberField("on_transition", this._t("field_on_transition"), {
        help: this._t("field_on_transition_help"),
        fallback: 0,
      }),
    );
  }

  // Which saturation a turned or ramped colour gets: absent keeps the light's
  // own, a number is used for every hue.
  _saturationFields(section) {
    const fixed = this._editorData.saturation !== undefined;
    section.appendChild(
      this._selectField(
        "saturation_mode",
        this._t("field_saturation_mode"),
        ["keep", "fixed"].map((choice) => ({
          value: choice,
          label: this._t(`saturation_${choice}`),
        })),
        {
          value: fixed ? "fixed" : "keep",
          help: this._t("field_saturation_mode_help"),
          onChoose: (next) => {
            this._editorData.saturation = next === "fixed" ? 100 : undefined;
          },
        },
      ),
    );
    if (fixed) {
      section.appendChild(this._numberField("saturation", this._t("field_saturation")));
    }
  }

  // What a hold changes and how fast. A cover held on a button is moved by the
  // cover itself, so none of this applies to it.
  _rampFields(hold, isButton) {
    const chosen = isButton ? this._editorData.hold_target : this._editorData.target;
    const targets = [chosen || []].flat();
    if (isButton && domainOf(targets[0]) === "cover") return;
    const schema = this._schema();
    const multi = schema.multi_target_modes || [];
    const modes = Object.entries(schema.mode_domains).filter(
      ([mode, domains]) =>
        // A button with nothing chosen yet is going to dim a light.
        (targets.length
          ? targets.every((target) => domains.includes(domainOf(target)))
          : domains.includes("light")) &&
        (targets.length < 2 || multi.includes(mode)),
    );
    // A choice the new target cannot follow would only be refused on saving.
    const chosenMode = this._editorData.ramp_mode;
    if (chosenMode && !modes.some(([mode]) => mode === chosenMode)) {
      this._editorData.ramp_mode = undefined;
    }
    const same = isButton ? "ramp_mode_default_button" : "ramp_mode_same";
    hold.appendChild(
      this._selectField(
        "ramp_mode",
        this._t("field_ramp_mode"),
        [
          { value: "same", label: this._t(same) },
          ...modes.map(([mode]) => ({ value: mode, label: this._t(`mode_${mode}`) })),
        ],
        {
          wide: true,
          value: this._editorData.ramp_mode || "same",
          onChoose: (next) => {
            this._editorData.ramp_mode = next === "same" ? undefined : next;
          },
        },
      ),
    );
    // A wheel that already turns the colour has this setting under Rotation.
    if (
      this._editorData.ramp_mode === "color" &&
      (isButton || this._editorData.mode !== "color")
    ) {
      this._saturationFields(hold);
    }
    hold.appendChild(
      this._numberField("ramp_interval", this._t("field_ramp_interval"), {
        help: this._t("field_ramp_interval_help"),
        fallback: 0.2,
      }),
    );
    hold.appendChild(
      this._numberField("ramp_notches", this._t("field_ramp_notches"), {
        help: this._t("field_ramp_notches_help"),
        fallback: 1,
      }),
    );
  }

  _channelDetail(wheel, channel) {
    const isButton = wheel.variant === "dual_button";
    const number = this._controlNumber(wheel, channel);
    const configured = this._isConfigured(channel);
    // The note only means something while the channel has no binding.
    const external = !isButton && !configured &&
      wheel.settings?.channel_external?.[String(number)] === true;
    const missingTarget =
      targetState(channel) === "missing" ||
      (channel.actions || []).some(
        (action) => targetState(action) === "missing",
      );
    const card = el("div", "channel-detail");
    card.dataset.state = missingTarget ? "warning" : configured ? "ready" : "empty";
    if (this._editingChannel === number) card.dataset.editing = "true";

    const head = el("div", "channel-detail-head");
    const copy = el("div", "channel-detail-copy");
    const title = el("div", "channel-detail-title");
    // The wheel shows its selected channel on three LEDs; the same three
    // dots name the channel here. A dual button shows which half it is.
    title.appendChild(
      isButton
        ? buttonHalves(number)
        : channelLeds(number, this._controlsFor(wheel).length),
    );
    title.appendChild(
      el(
        "span",
        null,
        this._t(
          isButton ? "button_title" : "channel_title",
          isButton ? { button: number } : { channel: number },
        ),
      ),
    );
    copy.appendChild(title);
    let summary = this._t(external ? "channel_external" : "not_configured");
    if (configured) {
      const target =
        this._controlTargetText(channel) || this._t("target_none");
      summary = [
        channel.behaviour || channel.profile,
        target,
      ].filter(Boolean).join(" · ");
    }
    if (channel.enabled === false) {
      // A switched-off channel keeps its binding but runs nothing. The note
      // takes the summary's line, so flipping the switch changes no height;
      // the rows below still name the mode and target.
      const note = el("div", "channel-detail-summary control-off-note");
      note.appendChild(el("strong", null, this._t("settings_disabled_badge")));
      note.appendChild(el("span", null, ` · ${this._t("channel_off_note")}`));
      copy.appendChild(note);
    } else {
      copy.appendChild(el("div", "channel-detail-summary", summary));
    }
    head.appendChild(copy);
    // The channel's on/off switch sits on its own card, where the channel is,
    // instead of in a separate "Active channels" card further down.
    const tools = el("div", "channel-detail-tools");
    if (!isButton && channel.enabled !== undefined) {
      tools.appendChild(this._channelSwitch(wheel, channel));
    }
    // A channel marked as handled elsewhere does not ask for a binding.
    if (!external || this._editingChannel === number) {
      tools.appendChild(this._headerActions(wheel, channel, number));
    }
    if (tools.childElementCount) head.appendChild(tools);
    card.appendChild(head);

    // Editing replaces the ledger: the form states the same facts, and keeping
    // both made a phone scroll past the summary to reach the fields.
    if (
      configured &&
      this._editingChannel !== number &&
      (channel.actions || []).length
    ) {
      const actions = el("ul", "channel-action-list");
      // "Action · target" reads as one phrase, and the dots line up down the
      // card, so the eye still finds one kind of fact per column. Gestures
      // without an action are left out; Edit is the way to add one.
      for (const row of this._ledgerRows(channel.actions || [])) {
        const item = el("li", "channel-action");
        if (row.warning) item.dataset.state = "warning";
        const label = el("span", "channel-action-label");
        label.appendChild(gestureGlyph(row.gesture));
        label.appendChild(el("span", null, row.label));
        item.appendChild(label);
        item.appendChild(el("span", "channel-action-value", row.action));
        item.appendChild(el("span", "channel-action-dot", row.target ? "·" : ""));
        const target = el(
          "span",
          "channel-action-value channel-action-target",
          row.target || "",
        );
        if (row.warning) target.prepend(svg(ICON.alert, "channel-warn"));
        item.appendChild(target);
        actions.appendChild(item);
      }
      card.appendChild(actions);
    }

    if (this._editingChannel === number) {
      card.appendChild(this._bindingForm(wheel, channel));
    } else if (!isButton && !configured) {
      card.appendChild(this._externalSwitch(wheel, number, external));
    }
    return card;
  }

  _isNoAction(action) {
    return !action.target_label && action.action_label === this._t("action_none");
  }

  // Turn the read model's gesture list into ledger rows. Hold and release are
  // one gesture: the row states the hold, and mentions the release only when
  // the release does something. Gestures with no action get no row.
  _ledgerRows(summaries) {
    const rows = [];
    for (let index = 0; index < summaries.length; index += 1) {
      const action = summaries[index];
      const next = summaries[index + 1];
      const release =
        action.gesture === "hold" && next?.gesture === "release" ? next : null;
      if (release) index += 1;
      if (this._isNoAction(action) && (!release || this._isNoAction(release))) {
        continue;
      }
      let value = action.action_label;
      if (release && !this._isNoAction(release)) {
        value = this._t("ledger_then_release", {
          hold: value,
          release: release.action_label,
        });
      }
      rows.push({
        gesture: action.gesture,
        label: action.gesture_label,
        action: value,
        target: action.target_label ? this._targetText(action) : null,
        warning:
          targetState(action) === "missing" ||
          (release !== null && targetState(release) === "missing"),
      });
    }
    return rows;
  }


  _settingsStateFor(wheel) {
    if (this._settingsDraftKey === wheel.key && this._settingsDraft) {
      return this._settingsDraft;
    }
    return this._storedSettings(wheel);
  }

  _storedSettings(wheel) {
    const stored = wheel.settings || {};
    const enabled = {};
    (wheel.channels || []).forEach((channel) => {
      enabled[String(channel.channel)] = channel.enabled !== false;
    });
    return {
      channel_enabled: enabled,
      channel_external: { ...(stored.channel_external || {}) },
      step: stored.step ?? 2,
      acceleration: stored.acceleration ?? 0,
    };
  }

  // Quiet on purpose: a re-render here would take a slider out of the hand
  // that is dragging it.
  _updateSettingsDraft(wheel, patch) {
    if (this._settingsDraftKey !== wheel.key) {
      this._settingsDirty = new Set();
      this._externalDirty = new Set();
      this._enabledDirty = new Set();
    }
    const enabledBefore = this._settingsStateFor(wheel).channel_enabled;
    if (patch.channel_enabled) {
      Object.keys(patch.channel_enabled).forEach((key) => {
        if (enabledBefore[key] !== patch.channel_enabled[key]) this._enabledDirty.add(key);
      });
    }
    const before = this._settingsStateFor(wheel).channel_external;
    if (patch.channel_external) {
      Object.keys(patch.channel_external).forEach((key) => {
        if (before[key] !== patch.channel_external[key]) this._externalDirty.add(key);
      });
    }
    this._settingsDraft = { ...this._settingsStateFor(wheel), ...patch };
    this._settingsDraftKey = wheel.key;
    Object.keys(patch).forEach((name) => this._settingsDirty.add(name));
    this._settingsMessage = null;
  }

  // The stored map with only the channels the owner switched laid over it.
  _externalOnto(base, draft, dirty = this._externalDirty) {
    const merged = { ...base };
    dirty.forEach((key) => {
      if (key in draft) merged[key] = draft[key];
    });
    return merged;
  }

  _sameSetting(name, a, b) {
    return name === "step" || name === "acceleration"
      ? Number(a) === Number(b)
      : JSON.stringify(a) === JSON.stringify(b);
  }

  // The two cards save separately. "channels" sends the switches with the
  // stored dial values, "dial" the reverse, so one card's Save never carries
  // the other card's unsaved edits. No scope sends the whole draft.
  //
  // What is unsaved is the explicit set of fields the owner changed
  // (`_settingsDirty`). A save clears the fields it carried unless they were
  // edited again while it was on its way; a refresh then replaces every field
  // that is not unsaved with what the server stores, so another client's
  // change is not overwritten by an older local copy.
  async _saveSettings(wheel, scope) {
    if (this._settingsBusy) return;
    this._settingsBusy = true;
    this._settingsMessage = null;
    this._settingsMessageScope = scope || null;
    // Where the keyboard focus was: the control is disabled while the save
    // runs, which takes the focus off it.
    const focusId = this.shadowRoot?.activeElement?.id || null;
    this._render();
    try {
      if (this._settingsReload === wheel.key) {
        // The last save went through but its reload did not, so the revision
        // and values held here are older than the server's. Load them first.
        await this._refreshSnapshot();
        this._settingsReload = null;
        this._mergeSettingsAfterRefresh(wheel);
        wheel = this._snapshot?.wheels?.find((item) => item.key === wheel.key) || wheel;
      }
      const draft = this._settingsStateFor(wheel);
      const stored = this._storedSettings(wheel);
      const channels = scope === "dial" || scope === "external" ? stored : draft;
      const dial = scope === "channels" || scope === "external" ? stored : draft;
      const external = scope && scope !== "external" ? stored : draft;
      const payload = {
        type: SETTINGS_SAVE,
        wheel: wheel.key,
        channel_enabled:
          channels === draft
            ? this._externalOnto(
                stored.channel_enabled,
                draft.channel_enabled,
                this._enabledDirty,
              )
            : channels.channel_enabled,
        channel_external:
          external === draft
            ? this._externalOnto(stored.channel_external, draft.channel_external)
            : external.channel_external,
        step: Number(dial.step),
        acceleration: Number(dial.acceleration),
      };
      // The fields this request carries from the draft, as submitted.
      const submitted = {};
      if (channels === draft) submitted.channel_enabled = payload.channel_enabled;
      if (external === draft) submitted.channel_external = payload.channel_external;
      if (dial === draft) {
        submitted.step = payload.step;
        submitted.acceleration = payload.acceleration;
      }
      // Omitted, never null: a wheel saving for the first time has no stored
      // revision, and the command's schema takes a string or nothing. The
      // server still treats a missing token as "I expect no stored settings",
      // so a subentry created meanwhile is reported as a conflict.
      const revision = wheel.settings?.revision;
      if (revision) payload.expected_revision = revision;
      const response = await this._hass.callWS(payload);
      if (!response.ok) {
        this._settingsMessage = this._t(
          response.error === "conflict"
            ? "settings_error_conflict"
            : "settings_error_generic",
        );
        // A conflict means the stored value is the truth now: drop the draft
        // so the refreshed snapshot is what the owner sees and re-edits.
        if (response.error === "conflict") {
          this._settingsDraft = null;
          this._settingsDraftKey = null;
          this._settingsDirty = new Set();
          this._externalDirty = new Set();
          this._enabledDirty = new Set();
          await this._refreshSnapshot();
        }
        return;
      }
      // A field carried by this save is no longer unsaved, unless it was
      // edited while the request was on its way. The draft stays what the owner
      // sees while the snapshot loads, so an edit made meanwhile builds on it.
      if (this._settingsDraft && this._settingsDraftKey === wheel.key) {
        Object.entries(submitted).forEach(([name, value]) => {
          if (name === "channel_enabled") {
            [...this._enabledDirty].forEach((key) => {
              if (this._settingsDraft[name][key] === value[key]) {
                this._enabledDirty.delete(key);
              }
            });
            if (!this._enabledDirty.size) this._settingsDirty.delete(name);
          } else if (name === "channel_external") {
            [...this._externalDirty].forEach((key) => {
              if (this._settingsDraft[name][key] === value[key]) {
                this._externalDirty.delete(key);
              }
            });
            if (!this._externalDirty.size) this._settingsDirty.delete(name);
          } else if (this._sameSetting(name, this._settingsDraft[name], value)) {
            this._settingsDirty.delete(name);
          }
        });
      }
      // The save is confirmed whatever the reload does. If the reload fails,
      // the draft keeps the confirmed values and the owner's newer edits, and
      // the next save loads the stored settings before it sends anything.
      let reloaded = true;
      try {
        await this._refreshSnapshot();
      } catch (err) {
        reloaded = false;
      }
      if (reloaded) {
        this._mergeSettingsAfterRefresh(wheel);
        // A switch shows its own new state; text beside it only shifted the
        // header. The dial keeps its confirmation.
        this._settingsMessage =
          scope === "channels" || scope === "external"
            ? null
            : this._t("settings_saved");
      } else {
        this._settingsReload = wheel.key;
        this._settingsMessage = this._t("settings_saved_refresh_failed");
      }
    } catch (err) {
      this._settingsMessage = this._t("settings_error_generic");
    } finally {
      this._settingsBusy = false;
      this._render();
      this._restoreSettingsFocus(focusId);
    }
  }

  // Back to the control that was used, unless the owner went elsewhere.
  _restoreSettingsFocus(id) {
    if (!id || this.shadowRoot?.activeElement) return;
    this._focusById(id);
  }

  // Unsaved fields, including ones edited during the refresh, stay the owner's;
  // every other field is what the server stores now.
  _mergeSettingsAfterRefresh(wheel) {
    if (!this._settingsDraft || this._settingsDraftKey !== wheel.key) return;
    const refreshed = this._snapshot?.wheels?.find((item) => item.key === wheel.key);
    if (!refreshed) return;
    const base = this._storedSettings(refreshed);
    const current = this._settingsDraft;
    this._externalDirty.forEach((key) => {
      if (current.channel_external[key] === base.channel_external[key]) {
        this._externalDirty.delete(key);
      }
    });
    this._enabledDirty.forEach((key) => {
      if (current.channel_enabled[key] === base.channel_enabled[key]) {
        this._enabledDirty.delete(key);
      }
    });
    if (!this._enabledDirty.size) this._settingsDirty.delete("channel_enabled");
    if (!this._externalDirty.size) this._settingsDirty.delete("channel_external");
    this._settingsDirty.forEach((name) => {
      if (
        name !== "channel_external" &&
        name !== "channel_enabled" &&
        this._sameSetting(name, current[name], base[name])
      ) {
        this._settingsDirty.delete(name);
      }
    });
    if (!this._settingsDirty.size) {
      this._settingsDraft = null;
      this._settingsDraftKey = null;
      this._externalDirty = new Set();
      this._enabledDirty = new Set();
      return;
    }
    const merged = { ...base };
    this._settingsDirty.forEach((name) => {
      merged[name] =
        name === "channel_external"
          ? this._externalOnto(base.channel_external, current.channel_external)
          : name === "channel_enabled"
            ? this._externalOnto(
                base.channel_enabled,
                current.channel_enabled,
                this._enabledDirty,
              )
            : current[name];
    });
    this._settingsDraft = merged;
  }

  _settingsCard(title, intro) {
    const section = el("section", "settings-section");
    section.appendChild(el("h4", "settings-title", title));
    section.appendChild(el("p", "settings-intro", intro));
    return section;
  }

  _settingsStatus(scope) {
    if (!this._settingsMessage || this._settingsMessageScope !== scope) return null;
    const message = el("span", "settings-message", this._settingsMessage);
    message.setAttribute("role", "status");
    return message;
  }

  // Whether a selector position exists at all. A switch applies at once, like
  // every other switch in Home Assistant, so there is no Save for it.
  // A switch with its words inside it: one target to press, one name to read
  // out, one line to sit on. ha-switch does all three when its label is its
  // content; a label outside it reaches neither its input nor its centre line.
  _switch({ id, label, detail, checked, describedBy, onChange }) {
    const native = Boolean(customElements.get("ha-switch"));
    const node = el(native ? "ha-switch" : "label", "switch-row");
    const input = native ? node : el("input");
    if (!native) {
      input.type = "checkbox";
      node.appendChild(input);
      this._redrawWithSwitch();
    }
    input.id = id;
    input.checked = checked;
    input.disabled = this._settingsBusy;
    // The change is saved at once, which is when Home Assistant vibrates.
    if (native) input.haptic = true;
    if (describedBy) input.setAttribute("aria-describedby", describedBy);
    input.addEventListener("change", () => onChange(input.checked));
    node.appendChild(el("span", null, label));
    if (detail) node.appendChild(el("span", "switch-detail", ` · ${detail}`));
    return node;
  }

  // Home Assistant loads its switch when a page first needs one. Opened before
  // that, the panel shows its own box and takes the switch over when it comes.
  _redrawWithSwitch() {
    if (this._awaitsSwitch || !customElements.whenDefined) return;
    this._awaitsSwitch = true;
    customElements.whenDefined("ha-switch").then(() => {
      if (this._editingChannel !== null && this._formHasFocus()) {
        this._renderDeferred = true;
      } else {
        this._render();
      }
    });
    // Its boolean selector brings the switch along; off screen, never shown.
    if (!customElements.get("ha-selector")) return;
    const loader = document.createElement("ha-selector");
    loader.hidden = true;
    loader.selector = { boolean: {} };
    this.shadowRoot?.appendChild?.(loader);
  }

  _channelSwitch(wheel, channel) {
    const draft = this._settingsStateFor(wheel);
    const key = String(channel.channel);
    const wrap = el("div", "channel-switch");
    const apply = (checked) => {
      this._updateSettingsDraft(wheel, {
        channel_enabled: {
          ...this._settingsStateFor(wheel).channel_enabled,
          [key]: Boolean(checked),
        },
      });
      this._settingsMessageChannel = key;
      this._saveSettings(wheel, "channels");
    };
    const id = `settings-${wheel.key}-channel-${key}`;
    const control = this._switch({
      id,
      label: this._t("channel_switch_label"),
      // Three switches called "Active" are one too many to tell apart by ear.
      detail: this._t("channel_title", { channel: channel.channel }),
      checked: draft.channel_enabled[key] !== false,
      onChange: apply,
    });
    control.dataset.labelFirst = "true";
    wrap.appendChild(control);
    if (this._settingsMessageChannel === key) {
      // Left of the switch, so a failure message does not push it aside.
      const status = this._settingsStatus("channels");
      if (status) wrap.prepend(status);
    }
    return wrap;
  }

  // A channel an automation or a script handles: the owner says so, and the
  // panel stops presenting it as unfinished. A note only; nothing else changes.
  _externalSwitch(wheel, number, external) {
    const key = String(number);
    const wrap = el("div", "channel-external");
    const apply = (checked) => {
      this._updateSettingsDraft(wheel, {
        channel_external: {
          ...this._settingsStateFor(wheel).channel_external,
          [key]: Boolean(checked),
        },
      });
      this._settingsMessageChannel = key;
      this._saveSettings(wheel, "external");
    };
    const id = `settings-${wheel.key}-external-${key}`;
    const label = this._t("channel_external_switch");
    const helpId = `${id}-help`;
    wrap.appendChild(
      this._switch({
        id,
        label,
        checked: external,
        describedBy: helpId,
        onChange: apply,
      }),
    );
    const help = el("p", "field-help", this._t("channel_external_body"));
    help.id = helpId;
    wrap.appendChild(help);
    if (this._settingsMessageChannel === key) {
      const status = this._settingsStatus("external");
      if (status) wrap.appendChild(status);
    }
    return wrap;
  }

  // The dial is the number entity each channel carries. It is not the binding,
  // and its step and acceleration are not the binding's: the card says so.
  _dialSection(wheel) {
    const draft = this._settingsStateFor(wheel);
    const section = this._settingsCard(
      this._t("settings_dial_title"),
      this._t("settings_dial_intro"),
    );
    const grid = el("div", "settings-grid");
    for (const [name, label, help] of [
      ["step", this._t("settings_step"), this._t("settings_step_help")],
      [
        "acceleration",
        this._t("settings_acceleration"),
        this._t("settings_acceleration_help"),
      ],
    ]) {
      grid.appendChild(
        this._numberControl({
          id: `settings-${wheel.key}-${name}`,
          label,
          help,
          range: this._numberRange("settings_numbers", name),
          value: draft[name],
          onChange: (next) => this._updateSettingsDraft(wheel, { [name]: next }),
        }).wrap,
      );
    }
    section.appendChild(grid);

    const actions = el("div", "settings-actions");
    const save = el("button", "action-button", this._t("settings_save"));
    save.type = "button";
    save.dataset.primary = "true";
    save.disabled = this._settingsBusy;
    save.addEventListener("click", () => this._saveSettings(wheel, "dial"));
    actions.appendChild(save);
    const status = this._settingsStatus("dial");
    if (status) actions.appendChild(status);
    section.appendChild(actions);
    return section;
  }

  // Every channel or button is its own card, in order, on one page: the way
  // Home Assistant's own device pages and settings panels are built. There is
  // nothing to navigate, so nothing to explain.
  _stackedControls(wheel) {
    const stack = el("div", "control-stack");
    for (const control of this._controlsFor(wheel)) {
      const card = el("section", "control-card");
      card.id = `control-${wheel.key}-${this._controlNumber(wheel, control)}`;
      if (control.enabled === false) card.dataset.state = "off";
      card.appendChild(this._channelDetail(wheel, control));
      stack.appendChild(card);
    }
    return stack;
  }

  // An outlined card in the device's info row: one plain link to a tool by
  // someone else, saying whose it is and that it opens in a new window. It
  // carries no data. The words are in the link itself, so a screen reader reads
  // them even where they are not drawn; the icons are decoration.
  _communityLink() {
    const link = el("a", "resource-link");
    link.href = COMMUNITY_TOOL_URL;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const badge = el("span", "resource-badge");
    badge.setAttribute("aria-hidden", "true");
    badge.appendChild(svg(ICON.label, "resource-icon"));
    link.appendChild(badge);
    const copy = el("span", "resource-copy");
    copy.appendChild(el("span", "resource-title", this._t("community_tool_link")));
    const note = el("span", "resource-note");
    note.appendChild(el("span", "resource-by", this._t("community_tool_note")));
    note.appendChild(
      el("span", "resource-new", ` · ${this._t("community_tool_new_window")}`),
    );
    copy.appendChild(note);
    link.appendChild(copy);
    link.appendChild(svg(ICON.external, "resource-open"));
    return link;
  }

  _channelsView(wheel) {
    const wrap = el("div");
    wrap.appendChild(this._stackedControls(wheel));
    wrap.appendChild(this._dialSection(wheel));
    return wrap;
  }

  _buttonsView(wheel) {
    const wrap = el("div");
    wrap.appendChild(this._stackedControls(wheel));
    return wrap;
  }

  _rotateText(channel, direction, delta) {
    return this._t(delta === 1 ? "gesture_rotate_one" : "gesture_rotate", {
      channel,
      direction,
      delta,
    });
  }

  _gestureLabel(activity) {
    const button = activity.button;
    if (button !== null && button !== undefined) {
      const keys = {
        press:
          activity.presses === 2
            ? "gesture_button_press_double"
            : "gesture_button_press_single",
        hold: "gesture_button_hold",
        release: "gesture_button_release",
      };
      return this._withObservedDuration(
        this._t(keys[activity.gesture] || "gesture_button_unknown", {
          button,
        }),
        activity,
      );
    }
    const channel = activity.channel ?? "?";
    if (activity.gesture === "rotate") {
      const direction = this._t(
        activity.direction === "down" ? "direction_down" : "direction_up",
      );
      return this._rotateText(channel, direction, activity.notches ?? 0);
    }
    if (activity.gesture === "press") {
      const key =
        activity.presses === 2
          ? "gesture_press_double"
          : activity.presses === 3
            ? "gesture_press_triple"
            : "gesture_press_single";
      return this._t(key, { channel });
    }
    if (activity.gesture === "hold") {
      return this._withObservedDuration(
        this._t("gesture_hold", { channel }),
        activity,
      );
    }
    if (activity.gesture === "release") {
      return this._withObservedDuration(
        this._t("gesture_release", { channel }),
        activity,
      );
    }
    return this._t("gesture_unknown", { channel });
  }

  _withObservedDuration(label, activity) {
    const milliseconds = Number(activity.observed_duration_ms);
    if (
      !Number.isFinite(milliseconds) ||
      milliseconds < 0 ||
      !["hold", "release"].includes(activity.gesture)
    ) {
      return label;
    }
    const seconds = new Intl.NumberFormat(this._hass?.language || "en", {
      maximumFractionDigits: 2,
    }).format(milliseconds / 1000);
    return `${label} · ${this._t("gesture_observed_duration", {
      duration: seconds,
    })}`;
  }

  _skipReason(activity) {
    if (activity.dispatch_status !== "skipped") return null;
    return NO_ACTION_REASONS.has(activity.reason)
      ? "dispatch_no_action"
      : SKIP_REASONS[activity.reason] || null;
  }

  // What the big card shows: the newest activity, except that a hold or a
  // release without an action does not push out the outcome of the gesture
  // before it, also when that was why nothing happened. Letting go of the
  // wheel after a turn is not news. Gestures still without an outcome are
  // passed over.
  _featuredActivity() {
    const [latest, ...earlier] = this._activities;
    const idle = (item) =>
      ["hold", "release"].includes(item.gesture) &&
      (item.dispatch_status === "received" ||
        this._skipReason(item) === "dispatch_no_action");
    if (!latest || !idle(latest)) return latest;
    const previous = earlier.find(
      (item) =>
        !idle(item) && !["received", "pending"].includes(item.dispatch_status),
    );
    return previous &&
      previous.channel === latest.channel &&
      previous.button === latest.button
      ? previous
      : latest;
  }

  // The state dot and words for one activity. A channel marked as handled
  // elsewhere has no action here on purpose.
  _liveStatus(wheel, activity) {
    const external = wheel.variant !== "dual_button" &&
      activity.dispatch_status === "not_configured" &&
      wheel.settings?.channel_external?.[String(activity.channel)] === true;
    const [state, key] = external
      ? ["unknown", "channel_external"]
      : this._dispatchLabel(activity);
    const node = el("div", "dispatch");
    node.appendChild(this._statusDot(state));
    node.appendChild(el("span", null, this._t(key)));
    return { node, external };
  }

  _recentItem(wheel, activity) {
    const item = el("li");
    const head = el("div", "recent-head");
    head.appendChild(el("span", null, this._gestureLabel(activity)));
    const time = el("time", null, this._formatTime(activity.received_at));
    time.dateTime = activity.received_at;
    head.appendChild(time);
    item.appendChild(head);
    if (activity.result !== null && activity.result !== undefined) {
      item.appendChild(
        el("div", "recent-result", this._formatResult(activity.result)),
      );
    }
    item.appendChild(this._liveStatus(wheel, activity).node);
    return item;
  }

  _dispatchLabel(activity) {
    const reason = this._skipReason(activity);
    if (reason) {
      return [reason === "dispatch_no_action" ? "unknown" : "failed", reason];
    }
    const labels = {
      accepted: ["success", "dispatch_accepted"],
      pending: ["unknown", "dispatch_pending"],
      failed: ["failed", "dispatch_failed"],
      skipped: ["failed", "dispatch_skipped"],
      not_configured: [
        "unknown",
        activity.button !== null && activity.button !== undefined
          ? "dispatch_not_configured_button"
          : "dispatch_not_configured",
      ],
      completed: ["success", "dispatch_completed"],
      received: ["unknown", "dispatch_received"],
    };
    return (
      labels[activity.dispatch_status] ||
      (activity.dispatched === true
        ? ["success", "dispatch_accepted"]
        : activity.dispatched === false
          ? ["failed", "dispatch_failed"]
          : ["unknown", "dispatch_unknown"])
    );
  }

  _formatResult(result) {
    if (!result) return this._t("result_unavailable");
    if (result.before !== undefined && result.after !== undefined) {
      const labels = {
        brightness: "result_kind_brightness",
        color_temp: "result_kind_color_temperature",
        color: "result_kind_color",
        volume: "result_kind_volume",
        cover_position: "result_kind_position",
        cover_tilt: "result_kind_tilt",
        temperature: "result_kind_temperature",
        fan_speed: "result_kind_fan_speed",
        number: "result_kind_value",
      };
      const label = this._t(labels[result.kind] || "result_kind_value");
      const unit = result.unit ? ` ${result.unit}` : "";
      return `${label} ${result.before} → ${result.after}${unit}`;
    }
    if (result.kind === "scene") {
      return this._t("result_scene", {
        position: result.position,
        total: result.total,
        target: result.target,
      });
    }
    if (result.kind === "entity_action") {
      return this._t("result_entity_action", {
        action: this._serviceLabel(result.action),
        target: result.target,
      });
    }
    if (result.kind === "hold") return this._t("result_ramp_stopped");
    if (result.kind === "press" && result.action === "already_dispatched") {
      return this._t("result_fast_press_complete");
    }
    return JSON.stringify(result);
  }

  _recognizedResult(activity) {
    if (activity.gesture === "press") {
      const press =
        activity.presses === 2
          ? "result_gesture_double_press"
          : activity.presses === 3
            ? "result_gesture_triple_press"
            : "result_gesture_press";
      return this._t(press);
    }
    const labels = {
      rotate: "result_gesture_rotate",
      hold: "result_gesture_hold",
      release: "result_gesture_release",
    };
    return this._t(labels[activity.gesture] || "result_gesture_received");
  }

  _liveResult(activity) {
    return activity.result === null || activity.result === undefined
      ? this._recognizedResult(activity)
      : this._formatResult(activity.result);
  }

  _liveResultLabel(activity) {
    return this._t(
      activity.result === null || activity.result === undefined
        ? "live_event_label"
        : "live_result_label",
    );
  }

  _liveExplanation(activity) {
    if (activity.result !== null && activity.result !== undefined) return null;
    if (this._skipReason(activity)) return null;
    if (activity.dispatch_status === "not_configured") {
      return this._t(
        activity.button !== null && activity.button !== undefined
          ? "result_not_configured_button_detail"
          : "result_not_configured_channel_detail",
      );
    }
    if (
      activity.dispatch_status === "received" ||
      activity.dispatch_status === "pending"
    ) {
      return this._t("result_pending_detail");
    }
    return this._t("result_unavailable_detail");
  }

  _configureFromLive(wheel, activity) {
    const number =
      wheel.variant === "dual_button" ? activity.button : activity.channel;
    const control = this._controlsFor(wheel).find(
      (item) => this._controlNumber(wheel, item) === number,
    );
    if (!control) return;
    this._setView(this._viewsFor(wheel)[0]);
    if (this._editorDirty()) {
      // The draft stays. Another channel asks for it first.
      if (this._editingChannel !== number) this._requestEditor(wheel, control);
      else this._showEditor();
      return;
    }
    this._startEditor(wheel, control);
    // Every control is on the page; bring the one being configured into view.
    this.shadowRoot
      ?.getElementById(`control-${wheel.key}-${number}`)
      ?.scrollIntoView?.({ block: "start" });
  }

  async _testBinding(wheel, control, gesture, extra = {}) {
    if (this._testBusy) return;
    this._testBusy = true;
    this._testMessage = null;
    this._render();
    try {
      const response = await this._hass.callWS({
        type: BINDING_TEST,
        wheel: wheel.key,
        [wheel.variant === "dual_button" ? "button" : "channel"]: control,
        gesture,
        ...extra,
      });
      if (!response.ok) {
        this._testMessage = this._t(`binding_error_${response.error}`);
      }
    } catch (err) {
      this._testMessage = this._t("binding_test_failed", {
        error: this._message(err),
      });
    } finally {
      this._testBusy = false;
      this._render();
    }
  }

  _testPanel(wheel) {
    const panel = el("details", "detail-card test-panel");
    const summary = el("summary", null, this._t("test_controls_heading"));
    summary.appendChild(svg(ICON.chevron, "more-chevron"));
    panel.appendChild(summary);
    const isButton = wheel.variant === "dual_button";
    panel.appendChild(
      el(
        "p",
        null,
        this._t(
          isButton ? "test_controls_button_intro" : "test_controls_intro",
        ),
      ),
    );
    if (this._testMessage) {
      const message = el("p", "form-message", this._testMessage);
      message.setAttribute("role", "status");
      panel.appendChild(message);
    }
    const controls = this._controlsFor(wheel);
    for (const control of controls.filter((item) => item.binding)) {
      const number = this._controlNumber(wheel, control);
      const actions = el("div", "test-actions");
      actions.setAttribute(
        "aria-label",
        this._t(isButton ? "test_button" : "test_channel", {
          [isButton ? "button" : "channel"]: number,
        }),
      );
      const tests = isButton
        ? [
            ["test_single", "press", { presses: 1 }],
            ["test_double", "press", { presses: 2 }],
            ["test_hold", "hold", {}],
            ["test_release", "release", {}],
          ]
        : [
            ["test_rotate_down", "rotate", { direction: "down", notches: 1 }],
            ["test_rotate_up", "rotate", { direction: "up", notches: 1 }],
            ["test_single", "press", { presses: 1 }],
            ["test_double", "press", { presses: 2 }],
            ["test_triple", "press", { presses: 3 }],
            ["test_hold", "hold", {}],
            ["test_release", "release", {}],
          ];
      actions.appendChild(
        el(
          "strong",
          null,
          this._t(isButton ? "button_title" : "channel_title", {
            [isButton ? "button" : "channel"]: number,
          }),
        ),
      );
      for (const [label, gesture, extra] of tests) {
        const button = el("button", "action-button", this._t(label));
        button.type = "button";
        button.disabled = this._testBusy;
        button.addEventListener("click", () =>
          this._testBinding(wheel, number, gesture, extra),
        );
        actions.appendChild(button);
      }
      panel.appendChild(actions);
    }
    if (!controls.some((item) => item.binding)) {
      panel.appendChild(
        el(
          "p",
          null,
          this._t(
            isButton ? "test_no_button_bindings" : "test_no_bindings",
          ),
        ),
      );
    }
    return panel;
  }

  _liveControls(wheel) {
    const isButton = wheel.variant === "dual_button";
    const card = el("section", "detail-card live-channels");
    card.appendChild(
      el(
        "h4",
        null,
        this._t(isButton ? "live_buttons_heading" : "live_channels_heading"),
      ),
    );
    for (const control of this._controlsFor(wheel)) {
      const number = this._controlNumber(wheel, control);
      const row = el("div", "live-channel");
      row.appendChild(el("span", "channel-n", String(number)));
      const copy = el("div", "live-channel-copy");
      copy.appendChild(
        el(
          "div",
          "live-channel-title",
          this._t(isButton ? "button_title" : "channel_title", {
            [isButton ? "button" : "channel"]: number,
          }),
        ),
      );
      const configured = this._isConfigured(control);
      const target = this._controlTargetText(control);
      copy.appendChild(
        el(
          "div",
          "live-channel-summary",
          configured
            ? [control.behaviour || control.profile, target]
                .filter(Boolean)
                .join(" · ")
            : this._t(
                !isButton && wheel.settings?.channel_external?.[String(number)] === true
                  ? "channel_external"
                  : "not_configured",
              ),
        ),
      );
      row.appendChild(copy);
      card.appendChild(row);
    }
    return card;
  }

  // Eighteen is the highest rotary count DEVICE_REFERENCE.md has ever observed,
  // so the strip is a measured scale of what this hardware can emit in one
  // batch, not a decorative bar. Do not change the count without a new
  // observation to justify it.
  _detentStrip(notches) {
    const total = 18;
    const active = Math.min(Math.abs(Number(notches) || 0), total);
    const strip = el("div", "detent-strip");
    strip.setAttribute(
      "aria-label",
      this._rotateText("", "", active).trim(),
    );
    for (let index = 0; index < total; index += 1) {
      const detent = el("span", "detent");
      if (index >= total - active) detent.dataset.active = "true";
      strip.appendChild(detent);
    }
    return strip;
  }

  _liveView(wheel) {
    const isButton = wheel.variant === "dual_button";
    const wrap = el("div");
    wrap.appendChild(
      this._sectionHead(
        this._t(isButton ? "live_button_intro" : "live_intro"),
      ),
    );
    if (this._activityError) wrap.appendChild(this._banner(this._t("live_error")));

    const layout = el("div", "live-layout");
    const output = el("section", "detail-card live-output");
    output.setAttribute("aria-live", "polite");
    output.setAttribute("aria-atomic", "true");
    const listening = el("div", "live-status");
    listening.appendChild(this._statusDot(this._activityError ? "unknown" : "success"));
    listening.appendChild(
      el(
        "span",
        null,
        this._t(this._activityError ? "live_stopped" : "live_listening"),
      ),
    );
    output.appendChild(listening);

    const latest = this._featuredActivity();
    const body = el("div", "live-body");
    if (!latest) {
      body.appendChild(
        el(
          "div",
          "waiting-title",
          this._t(
            isButton ? "live_button_waiting_title" : "live_waiting_title",
          ),
        ),
      );
      body.appendChild(
        el(
          "div",
          "live-explanation",
          this._t(
            isButton ? "live_button_waiting_body" : "live_waiting_body",
          ),
        ),
      );
      output.appendChild(body);
    } else {
      body.appendChild(
        el("div", "live-result-label", this._liveResultLabel(latest)),
      );
      body.appendChild(el("div", "live-result", this._liveResult(latest)));
      const explanation = this._liveExplanation(latest);
      if (explanation) {
        body.appendChild(
          el("div", "live-explanation", explanation),
        );
      }
      const { node: dispatch, external } = this._liveStatus(wheel, latest);
      body.appendChild(dispatch);
      if (latest.dispatch_status === "not_configured" && !external) {
        const number = isButton ? latest.button : latest.channel;
        const control = this._controlsFor(wheel).find(
          (item) => this._controlNumber(wheel, item) === number,
        );
        if (control) {
          const configure = el(
            "button",
            "action-button live-setup-action",
            this._t(isButton ? "live_setup_button" : "live_setup_channel", {
              [isButton ? "button" : "channel"]: number,
            }),
          );
          configure.type = "button";
          configure.dataset.primary = "true";
          configure.addEventListener("click", () =>
            this._configureFromLive(wheel, latest),
          );
          body.appendChild(configure);
        }
      }
      output.appendChild(body);

      output.appendChild(el("div", "gesture-caption", this._gestureLabel(latest)));
      if (latest.source === "panel_test") {
        output.appendChild(
          el("div", "gesture-caption", this._t("source_panel_test")),
        );
      }
      if (latest.gesture === "rotate") {
        output.appendChild(this._detentStrip(latest.notches));
      }
    }
    layout.appendChild(output);

    const side = el("div", "live-side");
    side.appendChild(this._liveControls(wheel));
    if (this._activities.length) {
      const recent = el("section", "detail-card recent");
      const recentHeading = el("h4", null, this._t("live_recent"));
      recentHeading.id = `live-recent-${wheel.key}`;
      recent.appendChild(recentHeading);
      const list = el("ol");
      list.id = `live-recent-list-${wheel.key}`;
      list.tabIndex = 0;
      list.setAttribute("aria-labelledby", recentHeading.id);
      for (const activity of this._activities) {
        list.appendChild(this._recentItem(wheel, activity));
      }
      recent.appendChild(list);
      // What was sent is known here, what the device then did is not.
      recent.appendChild(el("p", "recent-note", this._t("live_recent_note")));
      side.appendChild(recent);
    }
    layout.appendChild(side);
    layout.appendChild(this._testPanel(wheel));
    wrap.appendChild(layout);
    return wrap;
  }

  _sourceLabel(source) {
    if (source === "core_matter_client") return this._t("source_core");
    if (source === "dedicated_websocket") return this._t("source_fallback");
    if (source === "unloaded") return this._t("source_unloaded");
    return source;
  }

  _recoveryKey(wheel) {
    if (!this._snapshot.matter_connected) return "recovery_matter";
    if (wheel.availability === "unavailable") return "recovery_unavailable";
    if (wheel.availability === "unknown" || !wheel.linked_to_matter) {
      return "recovery_unknown";
    }
    return "recovery_ok";
  }

  _stopTraceStatus() {
    if (this._traceTimer !== null) clearInterval(this._traceTimer);
    this._traceTimer = null;
    this._disarmTrace();
    // Ignore a response from an earlier view or disconnected browser.
    this._traceReadPending = null;
  }

  _startTraceStatus() {
    this._stopTraceStatus();
    const wheel = this._snapshot?.wheels?.find((item) => item.key === this._open);
    if (wheel?.variant !== "wheel") return;
    if (!this._traceBusy) {
      this._traceStatus = null;
      this._render();
    }
    void this._traceRequest();
    // Only poll while the diagnostics tab is visible. Recording lives on
    // the server and is not tied to this tab or browser.
    if (this.isConnected && this._open) {
      this._traceTimer = setInterval(() => {
        if (!this.isConnected || this._view !== "diagnostics" || !this._open) {
          this._stopTraceStatus();
          return;
        }
        void this._traceRequest();
      }, 3000);
    }
  }

  // A new recording replaces the last one. While there is one to lose, the
  // first press asks and only a second one starts, as with Discard.
  _startTrace() {
    const armed = this._traceArmed;
    if (!armed && this._traceStatus?.row_count) {
      this._traceArmed = {
        at: Date.now(),
        timer: setTimeout(() => {
          this._disarmTrace();
          this._render();
        }, DISCARD_ARMED_MS),
      };
      this._render();
      return;
    }
    if (armed && Date.now() - armed.at < DISCARD_DOUBLE_CLICK_MS) return;
    void this._traceRequest("start");
  }

  _disarmTrace() {
    if (this._traceArmed) clearTimeout(this._traceArmed.timer);
    this._traceArmed = null;
  }

  async _traceRequest(action = "status") {
    const reading = action === "status";
    if (!reading) this._disarmTrace();
    if (this._traceBusy || (reading && this._traceReadPending)) return;
    const epoch = reading ? this._traceEpoch : ++this._traceEpoch;
    const request = {};
    if (reading) this._traceReadPending = request;
    else {
      this._traceReadPending = null;
      this._traceBusy = true;
      this._render();
    }
    const isCurrent = () => epoch === this._traceEpoch &&
      (!reading || this._traceReadPending === request);
    const before = this._traceStatus;
    const hadError = this._traceError;
    try {
      const message = { type: TRACE, summary: true };
      if (action === "start") Object.assign(message, { enabled: true, timed: true });
      if (action === "stop") message.enabled = false;
      let status;
      if (action === "download") {
        // Never stop or clear someone else's session just to export.
        const capture = await this._hass.callWS({ type: TRACE, anonymize: true });
        if (capture.enabled !== false || capture.capture_version !== 1 ||
            !Array.isArray(capture.rows) || !capture.rows.length || !capture.bindings) {
          throw new Error("Trace is running, empty or invalid");
        }
        if (this.isConnected === false || this._view !== "diagnostics") return;
        this._downloadTrace(capture);
        status = {
          enabled: false,
          row_count: capture.rows.length,
          truncated: capture.truncated === true,
        };
      } else {
        status = await this._hass.callWS(message);
      }
      if (!isCurrent()) return;
      if (typeof status.enabled !== "boolean" ||
          !Number.isInteger(status.row_count) || status.row_count < 0 ||
          typeof status.truncated !== "boolean") {
        throw new Error("Invalid trace status");
      }
      this._traceStatus = status;
      this._traceError = false;
    } catch {
      if (isCurrent()) this._traceError = true;
    } finally {
      const current = isCurrent();
      if (reading) {
        if (this._traceReadPending === request) this._traceReadPending = null;
      } else this._traceBusy = false;
      if (current &&
          (!reading || hadError !== this._traceError ||
           JSON.stringify(before) !== JSON.stringify(this._traceStatus))) {
        if (this._view === "diagnostics") this._render();
      }
    }
  }

  _downloadTrace(capture) {
    const blob = new Blob([JSON.stringify(capture, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "bilresa-rotation-trace.json";
    try {
      document.body.appendChild(link);
      link.click();
    } finally {
      link.remove();
      // Some browsers consume the object URL after the click returns.
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
  }

  _rotationTraceSection() {
    const section = el("section", "diagnostic-section");
    section.appendChild(el("h4", null, this._t("trace_heading")));
    section.appendChild(el("p", null, this._t("trace_intro")));
    const status = this._traceStatus;
    const ready = Boolean(status) && !this._traceError;
    const facts = el("dl", "facts");
    facts.appendChild(this._fact(this._t("trace_status"), this._t(
      !ready ? "trace_unknown" : status.enabled ? "trace_recording" : "trace_idle",
    ), ready && status.enabled ? "recording" : undefined));
    facts.appendChild(this._fact(this._t("trace_rows"), ready ? String(status.row_count) : "—"));
    section.appendChild(facts);
    if (ready && status.truncated) {
      section.appendChild(el("p", null, this._t("trace_truncated")));
    }
    const actions = el("div", "test-actions");
    const add = (key, action, disabled, primary = false) => {
      const button = el("button", "action-button", this._t(key));
      button.type = "button";
      button.id = "rotation-trace-" + action;
      button.disabled = disabled || this._traceBusy;
      if (primary) button.dataset.primary = "true";
      button.addEventListener("click", () => {
        if (action === "start") this._startTrace();
        else void this._traceRequest(action);
      });
      actions.appendChild(button);
      return button;
    };
    // A stopped recording is there to be downloaded; a new one would replace it.
    const kept = ready && !status.enabled && status.row_count > 0;
    const armed = kept && Boolean(this._traceArmed);
    const start = add(
      armed ? "trace_replace_armed" : "trace_start",
      "start",
      !ready || status.enabled,
      !kept,
    );
    if (armed) {
      start.className += " discard-button";
      start.dataset.armed = "true";
    }
    add("trace_stop", "stop", !ready || !status.enabled);
    add("trace_download", "download", !kept, kept);
    add("trace_refresh", "status", false);
    section.appendChild(actions);
    if (this._traceError) {
      const error = el("p", null, this._t("trace_error"));
      error.setAttribute("role", "alert");
      section.appendChild(error);
    }
    section.appendChild(el("p", null, this._t("trace_privacy")));
    return section;
  }

  _diagnosticsView(wheel) {
    const wrap = el("div");
    wrap.appendChild(this._sectionHead(this._t("diagnostics_intro")));
    const grid = el("div", "diagnostic-grid");
    const recoveryKey = this._recoveryKey(wheel);
    const healthy = recoveryKey === "recovery_ok";

    const health = el("section", "detail-card health-hero");
    health.appendChild(this._statusDot(healthy ? "success" : "unknown"));
    const healthCopy = el("div", "health-copy");
    healthCopy.appendChild(
      el(
        "div",
        "health-title",
        this._t(
          healthy ? "diagnostic_health_ok" : "diagnostic_health_attention",
        ),
      ),
    );
    healthCopy.appendChild(
      el(
        "div",
        "health-body",
        this._t(healthy ? "diagnostic_health_ok_body" : recoveryKey),
      ),
    );
    health.appendChild(healthCopy);
    grid.appendChild(health);

    const status = el("section", "diagnostic-section");
    status.appendChild(
      el("h4", null, this._t("diagnostic_connection_heading")),
    );
    const facts = el("dl", "facts");
    facts.appendChild(
      this._fact(
        this._t("diagnostic_availability"),
        this._t(wheel.availability),
      ),
    );
    facts.appendChild(
      this._fact(
        this._t("diagnostic_matter"),
        this._t(
          this._snapshot.matter_connected ? "matter_connected" : "matter_offline",
        ),
      ),
    );
    facts.appendChild(
      this._fact(
        this._t("diagnostic_source"),
        this._sourceLabel(this._snapshot.event_source),
      ),
    );
    facts.appendChild(
      this._fact(
        this._t("diagnostic_link"),
        this._t(
          wheel.linked_to_matter ? "diagnostic_linked" : "diagnostic_not_linked",
        ),
      ),
    );
    status.appendChild(facts);
    grid.appendChild(status);

    const activity = el("section", "diagnostic-section");
    activity.appendChild(
      el("h4", null, this._t("diagnostic_activity_heading")),
    );
    const activityFacts = el("dl", "facts");
    activityFacts.appendChild(
      this._fact(
        this._t("detail_last_activity"),
        wheel.last_activity
          ? this._formatDate(wheel.last_activity)
          : this._t("no_activity"),
      ),
    );
    activityFacts.appendChild(
      this._fact(
        this._t(
          wheel.variant === "dual_button"
            ? "detail_last_button"
            : "detail_last_channel",
        ),
        wheel.variant === "dual_button"
          ? wheel.last_active_button ?? this._t("detail_no_last_button")
          : wheel.last_active_channel ?? this._t("detail_no_last_channel"),
      ),
    );
    activity.appendChild(activityFacts);
    grid.appendChild(activity);

    if (!healthy) {
      const recovery = el("section", "detail-card recovery");
      recovery.appendChild(el("h4", null, this._t("recovery_heading")));
      recovery.appendChild(el("p", null, this._t(recoveryKey)));
      grid.appendChild(recovery);
    }

    const technical = el("details", "detail-card technical-details");
    const summary = el("summary", null, this._t("diagnostic_technical_details"));
    summary.appendChild(svg(ICON.chevron, "more-chevron"));
    technical.appendChild(summary);
    const technicalFacts = el("dl", "facts");
    technicalFacts.appendChild(
      this._fact(
        this._t("diagnostic_contract"),
        String(this._snapshot.contract_version),
      ),
    );
    technical.appendChild(technicalFacts);
    grid.appendChild(technical);
    if (wheel.variant === "wheel") grid.appendChild(this._rotationTraceSection());

    wrap.appendChild(grid);
    return wrap;
  }

  _detailPanel(wheel) {
    const panel = el("section", "tab-panel");
    panel.id = `panel-${wheel.key}-${this._view}`;
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", `tab-${wheel.key}-${this._view}`);
    if (this._view === "live") panel.appendChild(this._liveView(wheel));
    else if (this._view === "diagnostics") {
      panel.appendChild(this._diagnosticsView(wheel));
    } else if (this._view === "buttons") {
      panel.appendChild(this._buttonsView(wheel));
    } else panel.appendChild(this._channelsView(wheel));
    return panel;
  }

  // The header carries the way back and the name, so the page starts with
  // what the device is doing and the views.
  _subpageDetail(wheel) {
    const inner = el("div", "detail-inner subpage");
    const outdated = this._outdatedBanner();
    if (outdated) inner.appendChild(outdated);
    if (!this._snapshot.matter_connected) {
      inner.appendChild(this._banner(this._t("banner_matter_offline")));
    } else if (this._error) {
      inner.appendChild(this._banner(this._t("banner_updates_stopped")));
    }
    const meta = el("div", "subpage-meta");
    meta.appendChild(deviceIcon(wheel, "subpage-glyph"));
    const copy = el("span", "subpage-meta-copy");
    for (const part of [
      wheel.area || this._t("detail_area_none"),
      this._activityLabel(wheel),
    ].filter(Boolean)) {
      copy.appendChild(el("span", "detail-meta-part", part));
    }
    if (wheel.last_activity) copy.title = this._formatDate(wheel.last_activity);
    meta.appendChild(copy);
    if (wheel.availability !== "connected") {
      meta.appendChild(this._status(wheel.availability));
    }
    meta.appendChild(this._communityLink());
    inner.appendChild(meta);
    inner.appendChild(this._tabs(wheel));
    inner.appendChild(this._detailPanel(wheel));
    return inner;
  }

  _detail(wheel) {
    return this._subpageDetail(wheel);
  }

  _missingWheel() {
    const wrap = el("div");
    wrap.appendChild(
      this._placeholder(
        this._t("wheel_missing_title"),
        this._t("wheel_missing_body"),
        false,
      ),
    );
    const row = el("div", "placeholder");
    const back = el("button");
    back.type = "button";
    back.appendChild(svg(ICON.back));
    back.appendChild(el("span", null, this._t("back")));
    back.addEventListener("click", () => this._backToOverview());
    row.appendChild(back);
    wrap.appendChild(row);
    return wrap;
  }

  _placeholder(title, body, retry) {
    const wrap = el("div", "placeholder");
    wrap.appendChild(el("div", "title", title));
    wrap.appendChild(el("div", null, body));
    if (retry) {
      const button = el("button");
      button.type = "button";
      button.appendChild(svg(ICON.refresh));
      button.appendChild(el("span", null, this._t("retry")));
      button.addEventListener("click", () => this._retry());
      wrap.appendChild(button);
    }
    return wrap;
  }

  _body() {
    if (this._error && !this._snapshot) {
      return this._placeholder(this._t("error_title"), this._error, true);
    }
    if (!this._snapshot) {
      const grid = el("div", "grid");
      for (let i = 0; i < 2; i += 1) grid.appendChild(el("div", "skeleton"));
      return grid;
    }
    if (this._open) {
      const wheel = this._snapshot.wheels.find((item) => item.key === this._open);
      if (!wheel) return this._missingWheel();
      return this._detail(wheel);
    }
    if (!this._snapshot.wheels.length) {
      return this._placeholder(
        this._t("empty_title"),
        this._t(
          this._snapshot.matter_connected ? "empty_connected" : "empty_offline",
        ),
        true,
      );
    }

    const wrap = el("div", "overview");
    const outdated = this._outdatedBanner();
    if (outdated) wrap.appendChild(outdated);
    if (!this._snapshot.matter_connected) {
      wrap.appendChild(this._banner(this._t("banner_matter_offline")));
    } else if (this._error) {
      wrap.appendChild(this._banner(this._t("banner_updates_stopped")));
    }
    const missing = this._snapshot.wheels.filter((wheel) =>
      this._controlsFor(wheel).some(
        (control) => targetState(control) === "missing",
      ),
    );
    if (missing.length === 1) {
      // The backend knows the exact device and control, so the banner says so.
      const wheel = missing[0];
      const control = this._controlsFor(wheel).find(
        (item) => targetState(item) === "missing",
      );
      const isButton = wheel.variant === "dual_button";
      wrap.appendChild(
        this._banner(
          this._t(
            isButton
              ? "banner_target_missing_button_named"
              : "banner_target_missing_named",
            isButton
              ? { wheel: wheel.name, button: control.button }
              : { wheel: wheel.name, channel: control.channel },
          ),
        ),
      );
    } else if (missing.length > 1) {
      wrap.appendChild(
        this._banner(
          this._t("banner_target_missing", { count: missing.length }),
        ),
      );
    }
    const head = this._overviewHead();
    if (head) wrap.appendChild(head);
    const grid = el("div", "grid");
    for (const wheel of this._snapshot.wheels) grid.appendChild(this._wheel(wheel));
    wrap.appendChild(grid);
    return wrap;
  }

  _render() {
    const focused = this.shadowRoot.activeElement?.id || this._pendingFocus;
    const style = document.createElement("style");
    style.textContent = STYLES;
    const main = el("main");
    main.appendChild(this._body());
    this.shadowRoot.replaceChildren(style, this._header(), main);
    this._readableLabel();
    this._pendingFocus = null;
    if (focused) this._focusById(focused);
  }

  // A theme may give the accent and the text on it one colour (issue #22). The
  // colours are only known once computed, so they are read from a probe.
  _readableLabel() {
    if (typeof getComputedStyle !== "function") return;
    this.style.removeProperty("--_on-accent-auto");
    const probe = document.createElement("span");
    probe.style.color = "var(--_accent)";
    probe.style.backgroundColor = "var(--_on-accent)";
    this.shadowRoot.appendChild(probe);
    const computed = getComputedStyle(probe);
    const auto = readableLabel(computed.color, computed.backgroundColor);
    probe.remove();
    if (auto) this.style.setProperty("--_on-accent-auto", auto);
  }
}

if (!customElements.get("ikea-bilresa-panel")) {
  customElements.define("ikea-bilresa-panel", IkeaBilresaPanel);
}
