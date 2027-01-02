"""Exercise the isolated HA and Matter Server through their public APIs."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import secrets
import time

import aiohttp

HA = "http://127.0.0.1:8123"
MATTER = "ws://matter:5580/ws"
TOKEN_PATH = Path("/tmp/bilresa-lab-token")
SWITCH_EVENTS = {
    "InitialPress": 1,
    "LongPress": 2,
    "ShortRelease": 3,
    "LongRelease": 4,
    "MultiPressOngoing": 5,
    "MultiPressComplete": 6,
}


def elapsed_ms(started):
    return round((time.monotonic() - started) * 1000)


async def wait_for(read, accept, label, timeout=70):
    try:
        async with asyncio.timeout(timeout):
            while True:
                try:
                    value = await read()
                except aiohttp.ClientConnectionError:
                    pass
                else:
                    if accept(value):
                        return value
                await asyncio.sleep(0.25)
    except TimeoutError as error:
        raise TimeoutError(f"Timed out waiting for {label}") from error


async def json_request(session, method, url, **kwargs):
    async with session.request(method, url, **kwargs) as response:
        if not response.ok:
            raise RuntimeError(f"{method} {url} returned HTTP {response.status}")
        return await response.json()


async def onboarding(session):
    await wait_for(
        lambda: json_request(session, "GET", f"{HA}/api/onboarding"),
        lambda rows: any(row["step"] == "user" for row in rows),
        "HA onboarding",
    )
    client_id = f"{HA}/"
    account = await json_request(
        session,
        "POST",
        f"{HA}/api/onboarding/users",
        json={
            "client_id": client_id,
            "name": "Virtual Lab",
            "username": "virtual-lab",
            "password": secrets.token_urlsafe(24),
            "language": "en",
        },
    )
    token = await json_request(
        session,
        "POST",
        f"{HA}/auth/token",
        data={
            "grant_type": "authorization_code",
            "code": account["auth_code"],
            "client_id": client_id,
        },
    )
    TOKEN_PATH.touch(mode=0o600)
    TOKEN_PATH.write_text(token["access_token"], encoding="utf-8")


class HaWs:
    """Request/response socket used for HA's public panel and state APIs."""

    def __init__(self, socket):
        self.socket = socket
        self.id = 0

    async def command(self, command, *, wait_registration=False, **data):
        self.id += 1
        await self.socket.send_json({"id": self.id, "type": command, **data})
        reply = await self.socket.receive_json(timeout=25)
        if (
            wait_registration
            and reply.get("error", {}).get("code") == "unknown_command"
        ):
            return None
        if reply.get("id") != self.id or not reply.get("success"):
            raise RuntimeError(f"HA {command} failed: {reply}")
        return reply["result"]


async def authorize(socket, token):
    if (await socket.receive_json(timeout=10))["type"] != "auth_required":
        raise RuntimeError("HA did not request authentication")
    await socket.send_json({"type": "auth", "access_token": token})
    reply = await socket.receive_json(timeout=10)
    if reply["type"] != "auth_ok":
        raise RuntimeError("HA authentication failed")
    return reply["ha_version"]


async def matter_command(socket, command, **args):
    await socket.send_json({"message_id": command, "command": command, "args": args})
    async with asyncio.timeout(45):
        while True:
            reply = await socket.receive_json()
            if reply.get("message_id") == command:
                if "error_code" in reply:
                    raise RuntimeError(
                        f"Matter {command} failed: {reply.get('details')}"
                    )
                return reply["result"]


async def matter_connect(session):
    return await session.ws_connect(MATTER)


async def wait_matter(session):
    return await wait_for(lambda: matter_connect(session), bool, "Matter Server")


async def setup(session, headers, domain, user_input):
    url = f"{HA}/api/config/config_entries/flow"
    flow = await json_request(
        session, "POST", url, headers=headers, json={"handler": domain}
    )
    if flow["type"] != "form":
        raise RuntimeError(f"{domain} flow did not open: {flow['type']}")
    return await json_request(
        session, "POST", f"{url}/{flow['flow_id']}", headers=headers, json=user_input
    )


async def states(ws):
    return {row["entity_id"]: row for row in await ws.command("get_states")}


async def device_request(session, method, name, path):
    if os.getenv("BILRESA_THREAD_CONTROLS") == "1":
        connector = aiohttp.UnixConnector(path=f"/lab-controls/{name}.sock")
        async with aiohttp.ClientSession(
            connector=connector, timeout=session.timeout
        ) as control:
            return await json_request(control, method, f"http://local/{path}")
    return await json_request(session, method, f"http://{name}:8787/{path}")


async def play(session, name, phase):
    route = "play-delayed" if name == "wheel" and phase == "delay" else "play"
    return await device_request(session, "POST", name, route)


async def switch_stream(socket, expected, started):
    seen = {node: [] for node in expected}
    async with asyncio.timeout(25):
        while any(len(seen[node]) < len(rows) for node, rows in expected.items()):
            row = await socket.receive_json()
            if row.get("event") != "node_event":
                continue
            data = row["data"]
            node = data.get("node_id")
            if node in seen and data.get("cluster_id") == 59:
                event = {
                    key: data[key]
                    for key in ("endpoint_id", "event_id", "event_number")
                }
                event["received_elapsed_ms"] = elapsed_ms(started)
                event["received_unix_ms"] = round(time.time() * 1000)
                seen[node].append(event)
    for node, rows in seen.items():
        actual = [(row["endpoint_id"], row["event_id"]) for row in rows]
        if actual != expected[node]:
            raise AssertionError(
                f"Node {node} Switch sequence mismatch: {actual} != {expected[node]}"
            )
        numbers = [int(row["event_number"]) for row in rows]
        if numbers != sorted(set(numbers)):
            raise AssertionError(f"Node {node} non-monotonic event numbers: {numbers}")
    return seen


def inspect_nodes(nodes, plan):
    summaries = {}
    for name in ("pair", "wheel"):
        actor = plan["devices"][name]
        (node,) = [
            node
            for node in nodes
            if node["attributes"]["0/40/15"] == f"LAB-{actor['model']}"
        ]
        attrs = node["attributes"]
        assert node["available"]
        assert attrs["0/40/2"] == 0xFFF1
        template = actor["protocol_template"]
        assert attrs["0/29/3"] == [row["endpoint"] for row in template["switches"]]
        for row in template["switches"]:
            endpoint = row["endpoint"]
            assert 59 in attrs[f"{endpoint}/29/1"]
            assert attrs[f"{endpoint}/59/0"] == 2
            assert any(item["0"] == 15 for item in attrs[f"{endpoint}/29/0"])
            assert attrs[f"{endpoint}/59/65532"] == row["feature_map"]
            assert attrs[f"{endpoint}/59/2"] == row["multi_press_max"]
            tags = attrs[f"{endpoint}/29/4"]
            for actual, expected in zip(tags, row["tags"], strict=True):
                assert [actual.get(key) for key in ("0", "1", "2", "3")] == [
                    expected.get(key) for key in ("0", "1", "2", "3")
                ]
        summaries[name] = {
            "node_id": node["node_id"],
            "model": actor["model"],
            "switch_endpoints": attrs["0/29/3"],
            "number_of_positions": {ep: attrs[f"{ep}/59/0"] for ep in attrs["0/29/3"]},
        }
    return summaries


async def interrupted_rotation(session, phase, token, source, node_id=None):
    """Stop the genuine server between a credited notch and batch completion."""
    light = "light.bed_light"
    async with session.ws_connect(f"{HA}/api/websocket") as socket:
        await authorize(socket, token)
        ha = HaWs(socket)

        async def brightness():
            return (await states(ha))[light]["attributes"].get("brightness")

        if phase == "rotation-start":
            overview = await ha.command("ikea_bilresa/overview")
            assert overview["event_source"] == source and overview["matter_connected"]
            await ha.command(
                "call_service",
                domain="light",
                service="turn_on",
                target={"entity_id": light},
                service_data={"brightness": 100},
            )
            await wait_for(
                brightness, lambda value: value == 100, "rotation base brightness"
            )
            async with await wait_matter(session) as matter:
                await matter.receive_json(timeout=10)
                await matter_command(matter, "start_listening")
                async with asyncio.TaskGroup() as group:
                    observed = group.create_task(
                        switch_stream(
                            matter, {node_id: [(1, 1), (1, 3)]}, time.monotonic()
                        )
                    )
                    playback = group.create_task(
                        device_request(session, "POST", "wheel", "rotation-prefix")
                    )
            received = await wait_for(
                brightness, lambda value: value == 126, "first notch before outage"
            )
            return {
                "scenario": phase,
                "target": light,
                "brightness": received,
                "matter_events": observed.result()[node_id],
                "event_source": overview["event_source"],
                "playback": playback.result(),
            }

        overview = await wait_for(
            lambda: ha.command("ikea_bilresa/overview"),
            lambda row: not row["matter_connected"],
            "rotation server disconnect",
            timeout=15,
        )
        await asyncio.sleep(2)
        received = await brightness()
        assert received == 126, (
            f"Unexpected brightness after interrupted rotation: {received}"
        )
        return {
            "scenario": phase,
            "target": light,
            "brightness": received,
            "fault": "stock_matter_server_stopped",
            "matter_connected": False,
            "event_source": overview["event_source"],
        }


async def cover_trial(session, phase, token, source):
    """Check release-independent stopping across a real Matter Server outage."""
    cover = "cover.living_room_window"
    async with session.ws_connect(f"{HA}/api/websocket") as socket:
        await authorize(socket, token)
        ha = HaWs(socket)

        async def read_cover():
            return (await states(ha))[cover]

        if phase == "cover-start":
            overview = await ha.command("ikea_bilresa/overview")
            assert overview["event_source"] == source and overview["matter_connected"]
            (pair,) = [
                row for row in overview["wheels"] if row["variant"] == "dual_button"
            ]
            saved = await ha.command(
                "ikea_bilresa/binding/save",
                wheel=pair["key"],
                button=2,
                data={
                    "click_action": "none",
                    "double_press_action": "stop",
                    "double_press_target": cover,
                    "hold_action": "ramp",
                    "hold_target": cover,
                    "ramp_direction": "up",
                },
            )
            if not saved["ok"]:
                raise RuntimeError(f"Cover binding save failed: {saved}")
            original = await read_cover()
            assert 0 < original["attributes"]["current_position"] < 100
            emitted = await device_request(session, "POST", "pair", "hold")
            assert [row["event"] for row in emitted] == ["InitialPress", "LongPress"]
            opening = await wait_for(
                read_cover,
                lambda row: row["state"] == "opening",
                "cover opening",
                timeout=10,
            )
            async with await wait_matter(session) as matter:
                await matter.receive_json(timeout=10)
                await wait_for(
                    lambda: matter_command(matter, "get_nodes"),
                    lambda rows: any(
                        row["attributes"].get("0/40/15") == "LAB-E2489"
                        and row["attributes"].get("2/59/1") == 1
                        for row in rows
                    ),
                    "pressed Switch CurrentPosition on the stock server",
                    timeout=10,
                )
            return {
                "scenario": phase,
                "target": cover,
                "switch_current_position": 1,
                "event_source": overview["event_source"],
                "state": opening["state"],
                "position": opening["attributes"]["current_position"],
                "playback": emitted,
            }

        overview = await wait_for(
            lambda: ha.command("ikea_bilresa/overview"),
            lambda row: not row["matter_connected"],
            "server disconnect",
            timeout=15,
        )
        stopped = await wait_for(
            read_cover, lambda row: row["state"] == "open", "cover stopped", timeout=15
        )
        position = stopped["attributes"]["current_position"]
        assert 0 < position < 100, f"Cover reached its endpoint at {position}"
        await asyncio.sleep(2)
        assert (await read_cover())["attributes"]["current_position"] == position
        return {
            "scenario": phase,
            "target": cover,
            "state": stopped["state"],
            "position": position,
            "matter_connected": overview["matter_connected"],
            "event_source": overview["event_source"],
            "fault": "stock_matter_server_stopped",
        }


async def replay_at_client_boundary(session, headers, source):
    """Prove acceptance at the production deduplicator after a synthetic WS replay."""
    entry = Path("/tmp/bilresa-lab-entry").read_text(encoding="utf-8")
    url = f"{HA}/api/diagnostics/config_entry/{entry}"

    async def diagnostics():
        row = (await json_request(session, "GET", url, headers=headers))["data"]
        telemetry = row["telemetry"]
        assert row["matter_event_source"] == source
        return telemetry["ignored_counts"].get("repeated_event", 0), telemetry[
            "actions_dispatched"
        ]

    before = await diagnostics()
    replayed = await json_request(session, "POST", "http://127.0.0.1:5581/replay")
    if not replayed["sent"]:
        raise RuntimeError(
            f"Replay relay did not send its captured frame: {replayed['reason']}"
        )
    after = await wait_for(
        diagnostics,
        lambda row: row[0] > before[0],
        "BILRESA duplicate counter after replay",
        timeout=15,
    )
    assert after == (before[0] + 1, before[1]), (
        f"Unexpected replay effects: {before}, {after}"
    )
    return {
        **replayed,
        "boundary": "synthetic_server_websocket_replay",
        "deduplicated_by": "ikea_bilresa",
        "ignored_delta": after[0] - before[0],
        "action_delta": after[1] - before[1],
    }


async def read_switch_history(matter, summaries):
    """Use actual stock Server read requests. No frames are injected here."""
    retained = {}
    for alias, device in summaries.items():
        params = {"node_id": device["node_id"], "event_paths": [{"path": "*/59/*"}]}
        first = (await matter_command(matter, "read", **params))["events"]
        second = (await matter_command(matter, "read", **params))["events"]
        identity = ("endpoint_id", "event_id", "event_number", "timestamp")
        assert [tuple(row[key] for key in identity) for row in first] == [
            tuple(row[key] for key in identity) for row in second
        ]
        numbers = sorted(int(row["event_number"]) for row in first)
        assert numbers
        assert {int(row["event_number"]) for row in device["matter_events"]} <= set(
            numbers
        )
        filtered = (
            await matter_command(matter, "read", event_min=numbers[-1] + 1, **params)
        )["events"]
        assert filtered == []
        retained[alias] = {"numbers": numbers, "filtered_count": 0}
    return {"boundary": "stock_server_explicit_matter_read", "nodes": retained}


async def run(phase):
    source = os.environ.get("BILRESA_EVENT_SOURCE", "dedicated_websocket")
    wheel_channel = int(os.environ.get("BILRESA_WHEEL_CHANNEL", "1"))
    enable_replay = os.environ.get("BILRESA_SYNTHETIC_REPLAY") == "1"
    client_url = "ws://127.0.0.1:5581/ws" if enable_replay else MATTER
    replays = []
    stock_history = None
    plan = json.loads(Path("/tmp/bilresa-plan.json").read_text(encoding="utf-8"))
    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=70)
    ) as session:
        if phase == "initial":
            await onboarding(session)

        token = TOKEN_PATH.read_text(encoding="utf-8")
        headers = {"Authorization": f"Bearer {token}"}
        await wait_for(
            lambda: json_request(session, "GET", f"{HA}/api/", headers=headers),
            bool,
            "HA API",
        )
        if phase == "rotation-outage":
            return await interrupted_rotation(session, phase, token, source)
        if phase in ("cover-start", "cover-outage"):
            return await cover_trial(session, phase, token, source)

        for name in ("pair", "wheel"):
            await wait_for(
                lambda name=name: device_request(session, "GET", name, "ready-json"),
                bool,
                f"{name} device",
            )
        async with await wait_matter(session) as matter:
            info = await matter.receive_json(timeout=10)
            if phase == "initial":
                for pin, discriminator in (
                    (20202021, 3840),
                    (20202022, 3841),
                ):
                    await matter_command(
                        matter,
                        "commission_on_network",
                        setup_pin_code=pin,
                        filter_type=2,
                        filter=discriminator,
                    )
                if source == "core_matter_client":
                    flow = await setup(session, headers, "matter", {"url": client_url})
                    if flow["type"] != "create_entry":
                        raise RuntimeError(
                            f"Native Matter setup failed: {flow.get('errors')}"
                        )
                flow = await setup(
                    session, headers, "ikea_bilresa", {"url": client_url}
                )
                if flow["type"] != "create_entry":
                    raise RuntimeError(f"BILRESA setup failed: {flow.get('errors')}")
                Path("/tmp/bilresa-lab-entry").write_text(
                    flow["result"]["entry_id"], encoding="utf-8"
                )

            nodes = await wait_for(
                lambda: matter_command(matter, "get_nodes"),
                lambda rows: len(rows) == 2 and all(row["available"] for row in rows),
                "Matter node availability",
            )
            summaries = inspect_nodes(nodes, plan)
            if (
                phase == "initial"
                and os.environ.get("BILRESA_SYNTHETIC_BATTERY") == "1"
            ):
                assert all(row["attributes"]["0/47/12"] == 166 for row in nodes)
                for name in summaries:
                    await device_request(session, "POST", name, "synthetic-battery")
                updated = await wait_for(
                    lambda: matter_command(matter, "get_nodes"),
                    lambda rows: (
                        len(rows) == 2
                        and all(row["attributes"].get("0/47/12") == 126 for row in rows)
                    ),
                    "both synthetic Power Source attribute updates",
                    timeout=30,
                )
                assert {row["node_id"] for row in updated} == {
                    dev["node_id"] for dev in summaries.values()
                }
                for device in summaries.values():
                    device["battery"] = {
                        "evidence": "synthetic",
                        "wire_unit": "half_percent",
                        "before": 166,
                        "after": 126,
                    }
            if phase == "rotation-start":
                return await interrupted_rotation(
                    session, phase, token, source, summaries["wheel"]["node_id"]
                )
            async with session.ws_connect(f"{HA}/api/websocket") as socket:
                version = await authorize(socket, token)
                ha = HaWs(socket)
                if phase == "reload":
                    entry = Path("/tmp/bilresa-lab-entry").read_text(encoding="utf-8")
                    await json_request(
                        session,
                        "POST",
                        f"{HA}/api/config/config_entries/entry/{entry}/reload",
                        headers=headers,
                    )
                overview = await wait_for(
                    lambda: ha.command("ikea_bilresa/overview", wait_registration=True),
                    lambda row: (
                        row and row["matter_connected"] and len(row["wheels"]) == 2
                    ),
                    "BILRESA discovery",
                )
                if overview["event_source"] != source:
                    raise RuntimeError(
                        f"Expected {source}, got {overview['event_source']}"
                    )
                variants = {row["variant"]: row for row in overview["wheels"]}
                assert len(variants["dual_button"]["buttons"]) == 2
                assert len(variants["wheel"]["channels"]) == 3

                available = await wait_for(
                    lambda: states(ha),
                    lambda rows: sum(e.startswith("light.") for e in rows) >= 2,
                    "demo lights",
                )
                wheel_light, pair_light = sorted(
                    e
                    for e, row in available.items()
                    if e.startswith("light.") and "brightness" in row["attributes"]
                )[:2]
                if phase == "initial":
                    commands = [
                        (
                            variants["wheel"]["key"],
                            {"channel": wheel_channel},
                            {"mode": "brightness", "target": wheel_light, "step": 10},
                        ),
                        (
                            variants["dual_button"]["key"],
                            {"button": 1},
                            {
                                "click_action": "none",
                                "hold_action": "none",
                                "double_press_action": "toggle",
                                "double_press_target": pair_light,
                            },
                        ),
                    ]
                    for key, address, data in commands:
                        saved = await ha.command(
                            "ikea_bilresa/binding/save", wheel=key, data=data, **address
                        )
                        if not saved["ok"]:
                            raise RuntimeError(f"Binding save failed: {saved}")

                if phase == "binding-change":
                    (channel,) = [
                        row
                        for row in variants["wheel"]["channels"]
                        if row["channel"] == 1
                    ]
                    previous = channel["binding"]
                    changed = await ha.command(
                        "ikea_bilresa/binding/save",
                        wheel=variants["wheel"]["key"],
                        channel=1,
                        binding_id=previous["id"],
                        expected_revision=previous["revision"],
                        data={**previous["data"], "step": 5},
                    )
                    assert (
                        changed["ok"]
                        and changed["binding"]["revision"] != previous["revision"]
                    )

                await ha.command(
                    "call_service",
                    domain="light",
                    service="turn_on",
                    target={"entity_id": wheel_light},
                    service_data={"brightness": 100},
                )
                await ha.command(
                    "call_service",
                    domain="light",
                    service="turn_off",
                    target={"entity_id": pair_light},
                )

                def ready(rows):
                    return (
                        rows[wheel_light]["attributes"].get("brightness") == 100
                        and rows[pair_light]["state"] == "off"
                    )

                before = await wait_for(
                    lambda: states(ha), ready, "light starting states"
                )
                await matter_command(matter, "start_listening")
                if enable_replay and phase != "initial":
                    replays.append(
                        {
                            "when": "before_playback",
                            **await replay_at_client_boundary(session, headers, source),
                        }
                    )
                    assert ready(await states(ha))
                expected = {
                    summaries[name]["node_id"]: [
                        (row["endpoint"], SWITCH_EVENTS[row["event"]])
                        for row in plan["devices"][name]["protocol_template"]["events"]
                    ]
                    for name in summaries
                }
                if (
                    plan["devices"]["wheel"]["protocol_template"]["events"][0][
                        "endpoint"
                    ]
                    != 3 * (wheel_channel - 1) + 1
                ):
                    raise ValueError(
                        "The recording did not rotate the requested wheel channel"
                    )
                expected_brightness = 151 if phase == "binding-change" else 202
                await ha.command(
                    "ikea_bilresa/trace", enabled=True, clear=True, summary=True
                )
                started = time.monotonic()
                playback_unix_ms = round(time.time() * 1000)

                async def target_states():
                    await wait_for(
                        lambda: states(ha),
                        lambda rows: (
                            rows[pair_light]["state"] == "on"
                            and rows[wheel_light]["attributes"].get("brightness")
                            == expected_brightness
                        ),
                        "both target changes",
                        timeout=15,
                    )
                    return elapsed_ms(started)

                async with asyncio.TaskGroup() as group:
                    observed = group.create_task(
                        switch_stream(matter, expected, started)
                    )
                    playback = {
                        name: group.create_task(play(session, name, phase))
                        for name in summaries
                    }
                    targets = group.create_task(target_states())
                observed_ms = targets.result()

                def all_released(rows):
                    by_id = {node["node_id"]: node["attributes"] for node in rows}
                    return all(
                        by_id.get(device["node_id"], {}).get(f"{ep}/59/1") == 0
                        for device in summaries.values()
                        for ep in device["switch_endpoints"]
                    )

                await wait_for(
                    lambda: matter_command(matter, "get_nodes"),
                    all_released,
                    "released Switch CurrentPositions",
                    timeout=10,
                )
                for device in summaries.values():
                    device["final_current_positions"] = dict.fromkeys(
                        device["switch_endpoints"], 0
                    )
                after = await states(ha)
                assert after[pair_light]["state"] == "on"
                assert (
                    after[wheel_light]["attributes"]["brightness"]
                    == expected_brightness
                )
                trace = await ha.command(
                    "ikea_bilresa/trace", enabled=False, anonymize=True
                )
                if enable_replay:
                    replays.append(
                        {
                            "when": "after_playback",
                            **await replay_at_client_boundary(session, headers, source),
                        }
                    )
                    assert replays[-1]["event_number"] in {
                        row["event_number"]
                        for row in observed.result()[summaries["pair"]["node_id"]]
                    }
                    assert (await states(ha))[pair_light]["state"] == "on"
                for name, entity in (("pair", pair_light), ("wheel", wheel_light)):
                    assert (
                        after[entity]["last_changed"] != before[entity]["last_changed"]
                        or name == "wheel"
                    )
                    summaries[name].update(
                        playback=playback[name].result(),
                        matter_events=observed.result()[summaries[name]["node_id"]],
                        target={
                            "entity": entity,
                            "before": before[entity]["state"],
                            "after": after[entity]["state"],
                            "verified_elapsed_ms": observed_ms,
                            "last_updated": after[entity]["last_updated"],
                            "before_brightness": before[entity]["attributes"].get(
                                "brightness"
                            ),
                            "after_brightness": after[entity]["attributes"].get(
                                "brightness"
                            ),
                        },
                    )
                if enable_replay and phase in ("initial", "restart-matter"):
                    stock_history = await read_switch_history(matter, summaries)
    return {
        "scenario": phase,
        "playback_unix_ms": playback_unix_ms,
        "home_assistant_version": version,
        "matter_version": info["sdk_version"],
        "event_source": overview["event_source"],
        "ha_trace": trace,
        "devices": summaries,
        "recording_sha256": plan["recording_sha256"],
        **({"event_replays": replays} if enable_replay else {}),
        **({"stock_history": stock_history} if stock_history else {}),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "phase",
        choices=(
            "initial",
            "reload",
            "restart-ha",
            "thread-recovery",
            "restart-matter",
            "restart-device",
            "binding-change",
            "delay",
            "rotation-start",
            "rotation-outage",
            "rotation-recovery",
            "cover-start",
            "cover-outage",
        ),
    )
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.phase))))
