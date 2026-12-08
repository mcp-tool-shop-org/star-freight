"""Deterministic corpus and parser regression tests for fuzz/fuzz_star_freight.py."""
from __future__ import annotations

import json
from pathlib import Path
import random
import sys

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_FUZZ_DIR = str(_REPO_ROOT / "fuzz")
if _FUZZ_DIR not in sys.path:
    sys.path.insert(0, _FUZZ_DIR)

import fuzz_star_freight  # noqa: E402
from portlight.content.world import new_game  # noqa: E402
from portlight.engine.dogfood_runner import (  # noqa: E402
    apply_scenario_overrides,
    load_scenario,
    run_scenario,
)
from portlight.engine.playtest import (  # noqa: E402
    CaptainPosture,
    create_campaign_for_posture,
)
from portlight.engine.save import (  # noqa: E402
    SAVE_DIR,
    SaveVersionError,
    load_game,
    migrate_save,
    save_filename,
    world_to_dict,
)
from portlight.rpc.protocol import PARSE_ERROR  # noqa: E402
from portlight.rpc.server import RpcServer  # noqa: E402


def _frame(selector: int, obj: object) -> bytes:
    raw = obj if isinstance(obj, (bytes, bytearray)) else (
        obj.encode("utf-8") if isinstance(obj, str) else json.dumps(obj).encode("utf-8")
    )
    return bytes([selector]) + bytes(raw)


def test_fuzz_valid_seed_corpus() -> None:
    world = new_game("Nyx")
    v12_save = world_to_dict(world)
    v1_save = dict(v12_save)
    v1_save["version"] = 1

    slot_header = b"default".ljust(16, b"_")
    valid_seeds = [
        b"",
        _frame(0, slot_header + json.dumps(v12_save).encode("utf-8")),
        _frame(0, slot_header + json.dumps(v1_save).encode("utf-8")),
        _frame(1, v12_save),
        _frame(1, v1_save),
        _frame(2, {"jsonrpc": "2.0", "method": "ping", "id": 1}),
        _frame(2, {"jsonrpc": "2.0", "method": "get_roster", "id": 2}),
        _frame(
            2,
            {
                "jsonrpc": "2.0",
                "method": "get_crew_member",
                "id": 3,
                "params": {"id": "thal_communion"},
            },
        ),
        _frame(2, {"jsonrpc": "2.0", "method": "get_campaign", "id": 4}),
        _frame(2, {"jsonrpc": "2.0", "method": "shutdown", "id": "five"}),
        _frame(
            3,
            {
                "id": "fuzz_relief",
                "class": "baseline",
                "path": "relief",
                "seed": 42,
                "days": 2,
                "starting_state": {
                    "credits": 600,
                    "reputation_overrides": {"compact": -10},
                    "crew_overrides": {"thal_communion": {"injured": True, "injury_days": 2}},
                },
                "world_pressure": {"encounter_rate_multiplier": 1.1},
            },
        ),
        # Selector 4 with 3+3+2+2 = 10 valid skill points at home_port porto_novo
        bytes([4, 0, 0, 5, 5, 4, 4, 0, 3, 10, 1, 0, 2, 10, 7]) + b"Captain Nyx",
    ]
    for seed in valid_seeds:
        fuzz_star_freight.TestOneInput(seed)


def test_fuzz_save_slot_sanitization_blocks_path_traversal() -> None:
    malicious_slots = [
        "../../etc/passwd",
        "..\\..\\Windows\\win.ini",
        "/abs/path",
        "...",
        "",
        "slot\x00name",
    ]
    for raw_slot in malicious_slots:
        cleaned = save_filename(raw_slot)
        assert cleaned.endswith(".json")
        assert "/" not in cleaned
        assert "\\" not in cleaned
        assert ".." not in cleaned
        assert "\x00" not in cleaned


def test_fuzz_malformed_save_payloads_return_none_without_attribute_error(tmp_path: Path) -> None:
    base_save = world_to_dict(new_game("Hawk"))
    corrupt_payloads: list[object] = [
        None,
        [],
        42,
        "not-an-object",
        {"version": "12"},
        {"version": None},
        {"version": True},
        {"version": False},
        {"version": 0},
        {"version": -5},
        {"version": 1, "captain": None},
        {"version": 2, "captain": {"standing": []}},
        {"version": 5, "captain": {"ship": "not-a-dict"}},
        {"version": 6, "captain": {"ship": {"upgrades": "not-a-list"}}},
        {"version": 8, "captain": {"fleet": "not-a-list"}},
        {"version": 8, "captain": {"fleet": ["not-a-dict"]}},
        {"version": 11, "voyage": "not-a-dict"},
        {"version": 11, "pirates": []},
        {**base_save, "ports": []},
        {**base_save, "routes": "not-a-list"},
        {**base_save, "routes": ["not-a-dict"]},
        {**base_save, "day": True},
        {**base_save, "seed": "bad-seed"},
        {**base_save, "captain": {**base_save["captain"], "name": 123}},
        {**base_save, "captain": {**base_save["captain"], "silver": True}},
        {**base_save, "captain": {**base_save["captain"], "standing": "bad"}},
        {**base_save, "captain": {**base_save["captain"], "combat_gear": []}},
        {**base_save, "captain": {**base_save["captain"], "party": "bad"}},
        {
            **base_save,
            "captain": {
                **base_save["captain"],
                "ship": {**base_save["captain"]["ship"], "officers": [123]},
            },
        },
        {
            **base_save,
            "captain": {
                **base_save["captain"],
                "ship": {**base_save["captain"]["ship"], "roster": []},
            },
        },
        {**base_save, "pirate_state": {"pending_duel": []}},
        {**base_save, "contract_board": {"offers": [None]}},
        {**base_save, "infrastructure": {"credit": "bad"}},
    ]

    save_dir = tmp_path / SAVE_DIR
    save_dir.mkdir(parents=True, exist_ok=True)
    slot_hdr = b"corrupt".ljust(16, b"_")

    for idx, bad in enumerate(corrupt_payloads):
        raw_json = json.dumps(bad)
        fuzz_star_freight.TestOneInput(_frame(0, slot_hdr + raw_json.encode("utf-8")))
        fuzz_star_freight.TestOneInput(_frame(1, raw_json))

        slot = f"bad_{idx}"
        (save_dir / f"{slot}.json").write_text(raw_json, encoding="utf-8")
        assert load_game(base_path=tmp_path, slot=slot) is None

    # Future save versions must continue surfacing SaveVersionError explicitly.
    future = dict(base_save, version=999)
    (save_dir / "future.json").write_text(json.dumps(future), encoding="utf-8")
    with pytest.raises(SaveVersionError):
        load_game(base_path=tmp_path, slot="future")
    fuzz_star_freight.TestOneInput(_frame(0, slot_hdr + json.dumps(future).encode("utf-8")))


def test_fuzz_malformed_jsonrpc_requests_never_crash_dispatch() -> None:
    server = fuzz_star_freight._get_active_rpc_server()
    idle = RpcServer(session=None)

    adversarial_requests = [
        "",
        "null",
        "[]",
        "123",
        '"string"',
        '{"jsonrpc": "2.0"}',
        '{"jsonrpc": "2.0", "method": ["unhashable"], "id": 1}',
        '{"jsonrpc": "2.0", "method": {"nested": 1}, "id": 1}',
        '{"jsonrpc": "2.0", "method": 42, "id": 1}',
        '{"jsonrpc": "2.0", "method": "", "id": 1}',
        '{"jsonrpc": 2.0, "method": "ping", "id": 1}',
        '{"jsonrpc": "2.0", "method": "ping", "id": true}',
        '{"jsonrpc": "2.0", "method": "ping", "id": ["bad"]}',
        '{"jsonrpc": "2.0", "method": "ping", "id": NaN}',
        '{"jsonrpc": "2.0", "method": "ping", "id": Infinity}',
        '{"jsonrpc": "2.0", "method": "get_crew_member", "id": 1, "params": null}',
        '{"jsonrpc": "2.0", "method": "get_crew_member", "id": 1, "params": [1, 2]}',
        '{"jsonrpc": "2.0", "method": "get_crew_member", "id": 1, "params": {"id": ["bad"]}}',
        '{"jsonrpc": "2.0", "method": "get_crew_member", "id": 1, "params": {"id": 99}}',
    ]

    for raw in adversarial_requests:
        fuzz_star_freight.TestOneInput(_frame(2, raw))
        for srv in (idle, server):
            resp = json.loads(srv.dispatch(raw))
            assert resp["jsonrpc"] == "2.0"
            assert ("error" in resp) or ("result" in resp)

    unhashable_resp = json.loads(
        server.dispatch('{"jsonrpc": "2.0", "method": ["unhashable"], "id": 1}')
    )
    assert unhashable_resp["error"]["code"] == PARSE_ERROR


def test_fuzz_malformed_dogfood_scenarios_refuse_cleanly(tmp_path: Path) -> None:
    non_object_files = ["null", "[]", "42", '"hello"']
    for idx, raw in enumerate(non_object_files):
        p = tmp_path / f"non_obj_{idx}.json"
        p.write_text(raw, encoding="utf-8")
        with pytest.raises(ValueError):
            load_scenario(p)
        fuzz_star_freight.TestOneInput(_frame(3, raw))

    bad_scenarios: list[dict] = [
        {"starting_state": ["not-a-dict"]},
        {"starting_state": {"credits": "500"}},
        {"starting_state": {"credits": True}},
        {"starting_state": {"station": 123}},
        {"starting_state": {"reputation_overrides": ["bad"]}},
        {"starting_state": {"reputation_overrides": {"compact": "bad"}}},
        {"starting_state": {"crew_overrides": ["bad"]}},
        {"starting_state": {"crew_overrides": {"thal_communion": None}}},
        {"starting_state": {"crew_overrides": {"thal_communion": {"morale": "high"}}}},
        {"world_pressure": ["bad"]},
        {"world_pressure": {"encounter_rate_multiplier": "fast"}},
        {"world_pressure": {"encounter_rate_multiplier": float("nan")}},
        {"path": ["unhashable"]},
        {"seed": "forty-two"},
        {"days": -3},
        {"days": True},
    ]

    for bad in bad_scenarios:
        raw = json.dumps(bad, allow_nan=True)
        fuzz_star_freight.TestOneInput(_frame(3, raw))
        state = create_campaign_for_posture(CaptainPosture.RELIEF)
        with pytest.raises((TypeError, ValueError)):
            apply_scenario_overrides(state, bad)
            run_scenario(bad)

    with pytest.raises(TypeError):
        migrate_save([])  # type: ignore[arg-type]


def test_fuzz_deterministic_pseudo_random_bytes() -> None:
    rng = random.Random(20261208)
    alphabet = b'{}[]:,"0123456789abcdefghijklmnopqrstuvwxyz_-\n\x00\xfe\xff'
    for length in range(1, 129):
        buf = bytes(rng.choice(alphabet) for _ in range(length))
        fuzz_star_freight.TestOneInput(buf)
        for selector in range(5):
            fuzz_star_freight.TestOneInput(bytes([selector]) + buf)
