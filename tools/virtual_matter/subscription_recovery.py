"""Classify stock Matter subscriptions without changing controller state."""

from __future__ import annotations

from datetime import datetime
import re
import time

from .run import docker

ANSI = re.compile(r"\x1b\[[0-9;]*m")
SUBSCRIPTION = re.compile(
    r"(?P<time>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+).*"
    r"Subscription successful .*?@[\w]+:(?P<node>[0-9a-f]+)\b.*?"
    r"id:\s*(?P<id>[0-9a-f]+)\s+interval:\s*(?P<interval>.*?)\s+"
    r"timeout:\s*(?P<timeout>.*)$",
    re.IGNORECASE,
)


def successful_subscriptions(logs, node):
    """Use the exact pinned Matter.js log vocabulary, with ANSI removed."""
    for line in ANSI.sub("", logs).splitlines():
        match = SUBSCRIPTION.search(line)
        if match and int(match["node"], 16) == int(node):
            row = match.groupdict()
            row["time"] = datetime.fromisoformat(row["time"] + "+00:00").timestamp()
            yield row


def diagnostic_timeline(logs, node):
    """Retain bounded evidence lines associated with the selected synthetic node."""
    label = re.compile(rf"@[0-9a-f]+:{int(node):x}(?![0-9a-f])", re.IGNORECASE)
    markers = {
        "Subscription successful": "subscription_established",
        "Replacing subscription": "subscription_replacing",
        "timed out after": "timeout",
        "peer-ack-missing": "mrp_peer_loss",
        " is offline": "node_offline",
        "Session ended": "session_ended",
    }
    result = []
    for line in ANSI.sub("", logs).splitlines():
        if label.search(line):
            for token, state in markers.items():
                if token in line:
                    result.append({"kind": state, "log": line[:430]})
                    break
    return result[-80:]


def recovery_observer(name, node, since, original, wait):
    """Bounded observation of the same stock controller, without forced reconnect."""
    deadline = time.monotonic() + wait
    while True:
        logs = docker("logs", "--since", str(int(since)), "--tail", "1500", name)
        row = next(
            (
                entry
                for entry in successful_subscriptions(logs, node)
                if entry["time"] >= since and entry["id"] != original
            ),
            None,
        )
        if row or time.monotonic() >= deadline:
            return row
        time.sleep(min(2, max(0, deadline - time.monotonic())))
