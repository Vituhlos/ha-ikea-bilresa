"""Exercise virtual Matter device lifecycle over the disposable Lab APIs."""

import argparse
import asyncio
import json

import aiohttp
from ha_experiment import device_request, matter_command, wait_for, wait_matter

IDENTITIES = {"pair": (20202021, 3840), "wheel": (20202022, 3841)}


async def exercise(action, actor, old_node):
    async with aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=70)
    ) as session:
        if action == "state":
            return await wait_for(
                lambda: device_request(session, "GET", actor, "ready-json"),
                bool,
                "virtual device control",
                timeout=35,
            )
        if action == "erase":
            return await device_request(session, "POST", actor, "factory-reset")
        async with await wait_matter(session) as matter:
            await matter.receive_json(timeout=10)
            if action == "remove":
                await matter_command(matter, "remove_node", node_id=old_node)
                await wait_for(
                    lambda: matter_command(matter, "get_nodes"),
                    lambda rows: all(row["node_id"] != old_node for row in rows),
                    "no stale Matter entry",
                    timeout=30,
                )
                return {"removed_node": old_node}
            pin, discriminator = IDENTITIES[actor]
            await matter_command(
                matter,
                "commission_on_network",
                setup_pin_code=pin,
                filter_type=2,
                filter=discriminator,
            )
            rows = await matter_command(matter, "get_nodes")
            expected = "E2489" if actor == "pair" else "E2490"
            node = next(
                row for row in rows if expected in row["attributes"].get("0/40/3", "")
            )
            return {"node_id": node["node_id"], "available": node["available"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("state", "erase", "remove", "commission"))
    parser.add_argument("actor", choices=tuple(IDENTITIES))
    parser.add_argument("old_node", nargs="?", type=int)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(exercise(args.action, args.actor, args.old_node))))
