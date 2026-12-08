#!/usr/bin/env python
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 mcp-tool-shop
"""Atheris coverage-guided fuzz target for Star Freight parsers and validators.

Exercises five parser and state-validation surfaces:
  0. Save-file loader, migration chain (v1..v12), and slot filename sanitizer
  1. Direct migrate_save + world_from_dict schema deserialization
  2. JSON-RPC 2.0 request parser and stdio RpcServer dispatch
  3. Dogfood scenario manifest loader and override validator
  4. Custom captain spec validator and trade-receipt SHA-256 ledger export
"""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SRC = os.path.join(_ROOT, "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

try:
    import atheris
except ImportError:  # pragma: no cover - Windows / non-libFuzzer pytest fallback
    class _AtherisShim:
        @staticmethod
        def instrument_imports():
            return contextlib.nullcontext()

        @staticmethod
        def Setup(argv, callback):
            return argv

        @staticmethod
        def Fuzz():
            raise RuntimeError("atheris native extension is required for Fuzz()")

    atheris = _AtherisShim()  # type: ignore[assignment]

with atheris.instrument_imports():
    from portlight.app.session import GameSession
    from portlight.engine.custom_captain import (
        CustomCaptainSpec,
        build_custom_template,
        validate_spec,
    )
    from portlight.engine.dogfood_runner import (
        apply_scenario_overrides,
        load_scenario,
        run_scenario,
    )
    from portlight.engine.playtest import CaptainPosture, create_campaign_for_posture
    from portlight.engine.save import (
        SAVE_DIR,
        SaveVersionError,
        load_game,
        migrate_save,
        save_filename,
        world_from_dict,
        world_to_dict,
    )
    from portlight.receipts.core import export_ledger, hash_receipt, verify_receipt
    from portlight.receipts.models import ReceiptLedger, TradeAction, TradeReceipt
    from portlight.rpc.server import RpcServer


_ACTIVE_RPC_SERVER: RpcServer | None = None
_IDLE_RPC_SERVER = RpcServer(session=None)


def _get_active_rpc_server() -> RpcServer:
    global _ACTIVE_RPC_SERVER
    if _ACTIVE_RPC_SERVER is None:
        with tempfile.TemporaryDirectory(prefix="sf_rpc_fuzz_") as tmp:
            session = GameSession(base_path=Path(tmp), slot="fuzz")
            session.new("FuzzCaptain", captain_type="merchant", seed=42)
            _ACTIVE_RPC_SERVER = RpcServer(session=session)
    return _ACTIVE_RPC_SERVER


def _fuzz_save_file_loader(payload: bytes) -> None:
    slot_raw = payload[:16].decode("utf-8", errors="replace")
    safe_name = save_filename(slot_raw)
    assert safe_name.endswith(".json")
    assert "/" not in safe_name and "\\" not in safe_name and ".." not in safe_name

    body = payload[16:] if len(payload) > 16 else payload
    with tempfile.TemporaryDirectory(prefix="sf_save_fuzz_") as tmp:
        base = Path(tmp)
        save_dir = base / SAVE_DIR
        save_dir.mkdir(parents=True, exist_ok=True)
        (save_dir / safe_name).write_bytes(body)
        try:
            loaded = load_game(base_path=base, slot=slot_raw)
        except SaveVersionError:
            return
        if loaded is not None:
            world, ledger, board, infra, campaign, narrative = loaded
            serialized = world_to_dict(world, ledger, board, infra, campaign, narrative)
            assert isinstance(serialized, dict)


def _fuzz_save_dict_parser(text: str) -> None:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return
    try:
        migrated = migrate_save(parsed)
        world_from_dict(migrated)
    except (SaveVersionError, KeyError, TypeError, ValueError):
        return


def _fuzz_rpc_dispatch(text: str) -> None:
    for server in (_IDLE_RPC_SERVER, _get_active_rpc_server()):
        raw_out = server.dispatch(text)
        resp = json.loads(raw_out)
        assert resp.get("jsonrpc") == "2.0"
        assert ("result" in resp) ^ ("error" in resp)

        inp = io.StringIO(text + "\n")
        out = io.StringIO()
        server.run(input_stream=inp, output_stream=out)
        for line in out.getvalue().splitlines():
            if line.strip():
                parsed_line = json.loads(line)
                assert parsed_line.get("jsonrpc") == "2.0"


def _fuzz_dogfood_scenario(text: str) -> None:
    with tempfile.TemporaryDirectory(prefix="sf_scenario_fuzz_") as tmp:
        manifest = Path(tmp) / "scenario.json"
        manifest.write_text(text, encoding="utf-8")
        try:
            scenario = load_scenario(manifest)
            state = create_campaign_for_posture(CaptainPosture.RELIEF)
            apply_scenario_overrides(state, scenario)
            # Keep valid positive day counts bounded during fuzzing so random
            # large integers do not spend seconds simulating thousands of days.
            raw_days = scenario.get("days", 2)
            if not isinstance(raw_days, bool) and isinstance(raw_days, int) and raw_days > 3:
                scenario = dict(scenario)
                scenario["days"] = 3
            record = run_scenario(scenario)
            assert isinstance(record, dict)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            return


def _fuzz_custom_captain_and_receipts(payload: bytes) -> None:
    b = payload + bytes(16)
    text = payload.decode("utf-8", errors="replace")
    ports = ("porto_novo", "al_manar", "ironhaven", text[:24])
    regions = ("Mediterranean", "North Atlantic", "West Africa", text[:16])

    spec = CustomCaptainSpec(
        name=text[:32] or "Captain",
        title=text[32:64] or "Freelancer",
        home_port_id=ports[b[0] % len(ports)],
        home_region=regions[b[1] % len(regions)],
        trade_points=(b[2] % 13) - 2,
        sailing_points=(b[3] % 13) - 2,
        shadow_points=(b[4] % 13) - 2,
        reputation_points=(b[5] % 13) - 2,
        bloc_alignment=text[:16],
        faction_alignment=text[16:32],
        mentor_npc_id=text[32:48],
        backstory=text[:80],
    )
    errors = validate_spec(spec)
    if not errors:
        tpl = build_custom_template(spec)
        assert tpl.name

    action = TradeAction.BUY if (b[6] & 1) == 0 else TradeAction.SELL
    qty = (b[7] % 20) + 1
    unit = (b[8] % 100) + 1
    receipt = TradeReceipt(
        receipt_id=f"r-{b[9]}",
        captain_name=text[:20] or "Hawk",
        port_id=ports[b[10] % len(ports)],
        good_id=text[20:36] or "grain",
        action=action,
        quantity=qty,
        unit_price=unit,
        total_price=qty * unit,
        day=int(b[11]),
        stock_before=int(b[12]),
        stock_after=int(b[13]),
    )
    digest = hash_receipt(receipt)
    assert len(digest) == 64
    assert verify_receipt(receipt) is True

    ledger = ReceiptLedger(run_id="fuzz")
    ledger.append(receipt)
    exported = json.loads(export_ledger(ledger))
    assert len(exported["receipts"]) == 1


def TestOneInput(data: bytes) -> None:
    if not data:
        return

    selector = data[0] % 5
    payload = data[1:]
    text = payload.decode("utf-8", errors="replace")

    if selector == 0:
        _fuzz_save_file_loader(payload)
    elif selector == 1:
        _fuzz_save_dict_parser(text)
    elif selector == 2:
        _fuzz_rpc_dispatch(text)
    elif selector == 3:
        _fuzz_dogfood_scenario(text)
    else:
        _fuzz_custom_captain_and_receipts(payload)


def main() -> None:
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
