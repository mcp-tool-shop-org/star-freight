# Changelog

All notable changes to Star Freight are documented here.

## [1.0.4] - 2026-12-08

### Added
- `--version` / `-V` CLI flag and version alignment tests
- JSON-RPC server for graphical client bridge (`portlight.rpc`)
- OpenSSF Scorecard workflow, Dependabot config, `CONTRIBUTING.md`, and OpenSSF Best Practices passing badge
- Atheris fuzz target (`fuzz/fuzz_star_freight.py`) and fuzz corpus regression tests (`tests/test_fuzz_corpus.py`)
- Atlas repository map (`atlas/`) checked in CI and Astro 7 site migration
- Immutable-release draft staging, Cosign keyless signing, and SLSA build provenance in release/publish workflows

### Changed
- Hardened CI/release/publish workflows with full SHA-pinning, least-privilege permissions, Node 24 action releases, and OIDC Codecov uploads
- Tightened save-file and RPC input validation during OpenSSF Scorecard Wave 9 hardening

### Fixed
- `__version__` in `__init__.py` now matches `pyproject.toml` (`1.0.4`)
- `SECURITY.md` supported version widened from `"1.0.x"` to `"1.x"` and security policy expanded
- CLI app name corrected from `"portlight"` to `"starfreight"`
- Resolved `site/` npm audit vulnerabilities (including `devalue` 5.9.3+) and pinned `pypa/gh-action-pypi-publish` to v1.14.3

## [1.0.0] - 2026-03-24

### Added
- Complete game engine: crew binding, grid combat, cultural knowledge, investigation
- Campaign integration layer wiring all four system truths
- 3 expansion packs: Working Lives, Houses/Audits/Seizures, Shortages/Sanctions/Convoys
- 3 proved captain paths: Relief/Legitimacy, Gray/Document, Honor/Frontier
- 10 TUI view functions rendering from campaign state
- Star Freight TUI surface (StarFreightApp) with void palette
- Captain pressure bar (persistent header)
- Maritime term guard CI test (12 assertions)
- Dogfood system: 12-scenario matrix, 3 waves completed
- P1 economy tuning: credit ratio 4.78x (target 3-5x)
- Fear classifier: 3/3 distinct captain fears
- Scenario override system: danger_multiplier, initial_state support
- README in 8 languages, HANDBOOK as operating manual

### Changed
- TUI cutover from Portlight (maritime) to Star Freight (space)
- App class: PortlightApp -> StarFreightApp
- Theme: ocean palette -> void palette
- Currency: silver -> credits (₡)
- Navigation: 12 maritime tabs -> 8 Star Freight tabs
- Station services: "shipyard" -> "drydock"

### Fixed
- Scenario overrides now applied before simulation (not after)
- simulate_run respects starting station from initial_state
- Honor escalation stress now actually stresses (was mislabeled baseline)

## [0.1.1-dogfood] - 2026-03-24

### Fixed
- P1 tuning confirmed under corrected scenario infrastructure
- Wave 3: 8/8 pass criteria met

## [0.1.0-dogfood] - 2026-03-23

### Added
- Initial dogfood release
- GDOS game design framework
- All four system truth modules
- Wave 1 and Wave 2 dogfood runs
