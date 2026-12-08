"""Dogfood scenario runner — Star Freight.

Loads a scenario manifest (JSON), configures campaign state,
runs the simulation, and emits a structured run record.

This is the bridge between the dogfood matrix and the playtest engine.
"""

from __future__ import annotations

import json
from pathlib import Path

from portlight.engine.playtest import (
    CaptainPosture,
    simulate_run,
    generate_synthesis,
    create_campaign_for_posture,
)
from portlight.engine.sf_campaign import (
    CampaignState,
)
from portlight.engine.crew import (
    injure,
    apply_morale_change,
)


def _require_int(val: object, field_name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise TypeError(f"Expected int for '{field_name}', got {type(val).__name__}")
    return val


def _require_number(val: object, field_name: str) -> int | float:
    import math

    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
        raise TypeError(f"Expected finite number for '{field_name}', got {val!r}")
    return val


def load_scenario(path: str | Path) -> dict:
    """Load a scenario manifest from JSON."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Scenario manifest must be a JSON object, got {type(data).__name__}")
    return data


def apply_scenario_overrides(state: CampaignState, scenario: dict) -> None:
    """Apply starting state and world pressure overrides from a scenario manifest."""
    if not isinstance(scenario, dict):
        raise TypeError(f"Scenario must be a dict, got {type(scenario).__name__}")
    raw_starting = scenario.get("starting_state", {})
    starting = {} if raw_starting is None else raw_starting
    if not isinstance(starting, dict):
        raise TypeError(f"'starting_state' must be a dict, got {type(starting).__name__}")

    if "credits" in starting:
        state.credits = _require_int(starting["credits"], "credits")
    if "hull" in starting:
        state.ship_hull = _require_int(starting["hull"], "hull")
    if "hull_max" in starting:
        state.ship_hull_max = _require_int(starting["hull_max"], "hull_max")
    if "shield" in starting:
        state.ship_shield = _require_int(starting["shield"], "shield")
    if "fuel" in starting:
        state.ship_fuel = _require_int(starting["fuel"], "fuel")
    if "station" in starting:
        if not isinstance(starting["station"], str):
            raise TypeError("'station' must be a string")
        state.current_station = starting["station"]

    # Reputation overrides
    rep_overrides = starting.get("reputation_overrides", {})
    if rep_overrides is None:
        rep_overrides = {}
    if not isinstance(rep_overrides, dict):
        raise TypeError("'reputation_overrides' must be a dict")
    for faction, value in rep_overrides.items():
        if faction in state.reputation:
            state.reputation[faction] = _require_int(value, f"reputation_overrides.{faction}")

    # Crew overrides
    crew_overrides = starting.get("crew_overrides", {})
    if crew_overrides is None:
        crew_overrides = {}
    if not isinstance(crew_overrides, dict):
        raise TypeError("'crew_overrides' must be a dict")
    for crew_id, overrides in crew_overrides.items():
        if not isinstance(overrides, dict):
            raise TypeError(f"'crew_overrides.{crew_id}' must be a dict")
        for member in state.crew.members:
            if member.id == crew_id:
                if overrides.get("injured"):
                    injury_days = _require_int(overrides.get("injury_days", 5), "injury_days")
                    injure(member, injury_days)
                if "morale" in overrides:
                    target_morale = _require_int(overrides["morale"], "morale")
                    delta = target_morale - member.morale
                    apply_morale_change(member, delta, "scenario override")

    # Pay day offset
    if "last_pay_day_offset" in starting:
        offset = _require_int(starting["last_pay_day_offset"], "last_pay_day_offset")
        state.last_pay_day = state.day + offset

    # Investigation delay
    if "investigation_delay_days" in starting:
        delay = _require_int(starting["investigation_delay_days"], "investigation_delay_days")
        for thread in state.investigation.threads.values():
            if thread.fragments:
                thread.last_progress_day = state.day - delay

    # World pressure
    raw_world = scenario.get("world_pressure", {})
    world = {} if raw_world is None else raw_world
    if not isinstance(world, dict):
        raise TypeError(f"'world_pressure' must be a dict, got {type(world).__name__}")
    if "encounter_rate_multiplier" in world:
        state.danger_multiplier = float(
            _require_number(world["encounter_rate_multiplier"], "encounter_rate_multiplier")
        )


def run_scenario(scenario: dict) -> dict:
    """Run a complete dogfood scenario and return the run record.

    Creates a campaign state, applies scenario overrides (starting state
    and world pressure), then runs the simulation with the configured state.

    Returns a dict with telemetry, synthesis, and scenario metadata.
    """
    if not isinstance(scenario, dict):
        raise TypeError(f"Scenario must be a dict, got {type(scenario).__name__}")
    path_map = {
        "relief": CaptainPosture.RELIEF,
        "gray": CaptainPosture.GRAY,
        "honor": CaptainPosture.HONOR,
    }
    raw_path = scenario.get("path", "relief")
    if not isinstance(raw_path, str):
        raise TypeError("'path' must be a string")
    posture = path_map.get(raw_path, CaptainPosture.RELIEF)
    seed = _require_int(scenario.get("seed", 42), "seed")
    days = _require_int(scenario.get("days", 90), "days")
    if days < 0:
        raise ValueError(f"'days' must be non-negative, got {days}")

    # Build state with overrides applied BEFORE simulation
    has_overrides = scenario.get("starting_state") or scenario.get("world_pressure")
    if has_overrides:
        initial = create_campaign_for_posture(posture)
        apply_scenario_overrides(initial, scenario)
        state, metrics = simulate_run(posture, days=days, seed=seed, initial_state=initial)
    else:
        state, metrics = simulate_run(posture, days=days, seed=seed)

    # Generate synthesis
    synthesis = generate_synthesis(metrics)

    # Build run record
    record = {
        "scenario_id": scenario.get("id", "unknown"),
        "scenario_class": scenario.get("class", "unknown"),
        "path": scenario.get("path", "unknown"),
        "seed": seed,
        "days_target": days,
        "days_actual": metrics.days_simulated,

        # Telemetry
        "final_credits": metrics.final_credits,
        "credits_history": metrics.credits_history,
        "stations_visited": metrics.stations_visited,
        "dominant_stations": metrics.dominant_stations,
        "lanes_used": metrics.lanes_used,
        "dominant_lanes": metrics.dominant_lanes,
        "goods_traded": metrics.goods_traded,
        "encounters_by_type": metrics.encounters_by_type,
        "encounter_outcomes": metrics.encounter_outcomes,
        "combat_count": metrics.combat_count,
        "retreats": metrics.retreats,
        "crew_injuries": metrics.crew_injuries,
        "crew_departures": metrics.crew_departures,
        "repairs_needed": metrics.repairs_needed,
        "delays": metrics.delays,
        "seizures": metrics.seizures,
        "pay_missed": metrics.pay_missed,
        "investigation_sources": metrics.investigation_sources,
        "final_reputation": metrics.final_reputation,
        "final_investigation_progress": metrics.final_investigation_progress,
        "consequence_tags": metrics.consequence_tags,

        # Synthesis
        "captain_identity": synthesis["identity"],
        "main_pressure": synthesis["main_pressure"],
        "feared": synthesis["feared"],
        "cared_about": synthesis["cared_about"],
    }

    return record


def run_wave(scenario_dir: str | Path) -> list[dict]:
    """Run all scenarios in a directory and return all run records."""
    scenario_dir = Path(scenario_dir)
    records = []

    for manifest_path in sorted(scenario_dir.glob("*.json")):
        scenario = load_scenario(manifest_path)
        record = run_scenario(scenario)
        records.append(record)

    return records


def compare_baseline_divergence(records: list[dict]) -> dict:
    """Compare baseline runs for divergence.

    Returns divergence metrics across the baseline runs.
    """
    baselines = [r for r in records if r["scenario_class"] == "baseline"]
    if len(baselines) < 2:
        return {"error": "Need at least 2 baseline runs"}

    # Station divergence
    station_sets = [set(r["dominant_stations"]) for r in baselines]
    all_stations = set().union(*station_sets)
    shared = set.intersection(*station_sets) if station_sets else set()

    # Lane divergence
    lane_sets = [set(r["dominant_lanes"]) for r in baselines]
    all_lanes = set().union(*lane_sets)
    shared_lanes = set.intersection(*lane_sets) if lane_sets else set()

    # Credit spread
    credits = [r["final_credits"] for r in baselines]

    # Identity divergence
    identities = [r["captain_identity"] for r in baselines]
    fears = [r["feared"] for r in baselines]

    return {
        "baseline_count": len(baselines),
        "station_divergence": 1.0 - len(shared) / max(1, len(all_stations)),
        "lane_divergence": 1.0 - len(shared_lanes) / max(1, len(all_lanes)),
        "credit_spread": max(credits) - min(credits),
        "unique_identities": len(set(identities)),
        "unique_fears": len(set(fears)),
        "paths": [r["path"] for r in baselines],
    }
