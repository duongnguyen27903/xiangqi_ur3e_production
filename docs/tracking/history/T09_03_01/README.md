# T09.03.01 — Tách chẩn đoán và điều kiện thực thi

Base: main 431802036ec88268ec88e8989ffc9f8ca512ab98 (t902_hf01). Last accepted whole ticket: T02. User observed successful HF01 reuse and E4→E5 preparation; not physical acceptance.

## Delta
- `robot_controller/cycle_preview.py`: separate scope_notes from calculated findings; remove unconditional runtime coordinator statement from offline audit, report snapshot availability only in preview scope. Legacy blocker keys retained for calculated findings. No change to geometry thresholds or preview provenance checks.
- `robot_controller/cycle_preflight.py`: stage preview_reviewed instead of a hard-coded physical rejection; notice describes diagnostic scope, not runtime capability.
- `robot_controller/pick_place.py`: remove confirmed from private _plan signature, preserve existing admission at public preview/plan_candidate entry points. No change to actual behavior of confirmation gate.
- `app.py`: distinguish diagnostic findings, scope, and actual presence of a reviewer capability; no route authorization implied. Simulation count is diagnostic only.
- Update eight living/tracking documents and add history evidence. No changes to SafetyService, HardwareCycle, UR3eDriver, calibration, gripper commands, speed, TCP, Home, physical limits or game logic. R01/T12 remain blocked due to absent validated reviewer. Legacy YAML/env cleanup deferred. No new requirements attributed to manufacturer.

## Verification
8/8 replacement anchors matched exact source at GitHub commit. 10 isolated tests of extracted audit function and planner signature/guard snippets; 7 updater tests with disposable Git repo. Tests do not load full runtime, do not prove collision safety. Full code compile occurs during local Check/Apply after exact Git blob verification. Terminal clone failed DNS; GitHub connector succeeded. Matching complete Development Assets unavailable; supplemental isolated tests only; Excel STALE. No commit/push, no actual robot/camera/gripper test. Candidate only.

## Apply
Stop application. Extract to repository root. `update.bat` option 3 then option 1. If HEAD differs or tracked changes outside staging exist, stop; do not reset. Option 2 restores changed files after checking their post-update hashes. Existing backup retained. Runtime still requires validated independent reviewer; this is a diagnostic/refactor update, not a motion enabling patch.

## References
UR e-Series Dashboard server: https://www.universal-robots.com/manuals/EN/HTML/SW5_25_1/Content/prod-dashboard/Dashboard_table.htm
UR3e integration responsibility: https://www.universal-robots.com/manuals/EN/HTML/SW10_10/Content/prod-usr-man/complianceUR3e/H_g5_sections/safety_g5/integrat_valid.htm
Exact PolyScope/SUSGRIP lab firmware requirements not newly verified in this ticket.
