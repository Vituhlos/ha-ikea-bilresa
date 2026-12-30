"""Regression controls for Stage 7 layered evidence."""

from tools.virtual_matter.engine import dump, inspect_report
from tools.virtual_matter.firmware_adaptive import generate, input_identity, select
from tools.virtual_matter.subscription_recovery import (
    diagnostic_timeline,
    successful_subscriptions,
)
from tools.virtual_matter.thread_matter import forwarding_control

LINE = (
    "2026-12-07 20:27:49.843 INFO   ClientInteraction "
    "Subscription successful « @1:2•151e⇵3d6e 2↔2 id: b3dd3ea1 "
    "interval: 1m 5s timeout: 1m 43s"
)


def test_pinned_subscription_log_parsing_keeps_node_and_interval():
    logs = "\x1b[2m" + LINE + "\x1b[0m\n" + LINE.replace("@1:2", "@1:21")
    rows = list(successful_subscriptions(logs, 2))
    assert len(rows) == 1
    assert rows[0]["id"] == "b3dd3ea1"
    assert rows[0]["timeout"] == "1m 43s"
    assert diagnostic_timeline(logs, 2) == [
        {"kind": "subscription_established", "log": LINE}
    ]


def test_passive_forwarding_control_uses_no_reads_during_or_after_fault(monkeypatch):
    from tools.virtual_matter import thread_matter

    calls = []
    reads = []

    def read(ha, node):
        reads.append((ha, node))
        return {"status": "read", "event_numbers": ["10"]}

    monkeypatch.setattr(thread_matter, "docker", lambda *args: calls.append(args))
    monkeypatch.setattr(thread_matter, "endpoint_read", read)
    monkeypatch.setattr(thread_matter.time, "sleep", lambda _: None)
    row = forwarding_control(
        "router", "ha", "fd01::2", 2, hold=145, controller="fd02::3", passive=True
    )
    assert row["passed"] is True
    assert reads == [("ha", 2)]
    assert row["during"]["status"] == "not_requested"
    assert row["after"]["status"] == "deferred"
    assert any(call[-3:] == ("del", "pref", "717") for call in calls)
    assert calls[-1][-3:] == ("del", "blackhole", "fd01::2/128")


def test_semantic_selection_prefers_unseen_observation():
    common = ("event", 1)
    rare = ("event", 2)
    other = ("event", 3)
    ranked = [
        (0, frozenset([common])),
        (1, frozenset([common])),
        (2, frozenset([common, rare])),
        (3, frozenset([other])),
    ]
    selected, covered, offered = select(ranked, 2)
    assert selected == [2, 3]
    assert covered == offered == 3
    assert [input_identity(generate(i)[1]) for i in range(32)] == [
        input_identity(generate(i)[1]) for i in range(32)
    ]


def test_inspection_exposes_capabilities_without_unrelated_fields(tmp_path):
    path = tmp_path / "report.json"
    dump(
        path,
        {
            "schema": "bilresa-thread-matter/1",
            "phase": "awaiting_stock_subscription",
            "stock_subscription": {
                "before": {"id": "test"},
                "timeline": [{"kind": "subscription_established"}],
            },
            "lifecycle": {"wheel_after_erase": {"fabrics": 0}},
            "fabric_secret": "fixture-local",
        },
    )
    result = inspect_report(path)
    assert result["mode"] == "saved_report"
    assert result["state"]["subscriptions"]["before"]["id"] == "test"
    assert result["state"]["subscription_timeline"] == [
        {"kind": "subscription_established"}
    ]
    assert result["state"]["lifecycle"]["wheel_after_erase"]["fabrics"] == 0
    assert set(result["state"]) == {
        "phase",
        "status",
        "endpoint_network",
        "subscriptions",
        "route_fault",
        "subscription_timeline",
        "lifecycle",
        "ha_event_source",
        "targets",
    }
