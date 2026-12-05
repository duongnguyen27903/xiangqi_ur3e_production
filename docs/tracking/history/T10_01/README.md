# T10.01 candidate — direct hardware status + independent pick/place demo

Base GitHub `main`: `6195ad1d39badcc3339787b70f044d8df8fad6a4` (`t9_03_01`). Last fully accepted ticket: T02 (`27206b46c60dab9e6e8c384290ec768c32951b1a`). No commit/push or hardware operation by developer.

User priorities: direct robot/game connection, then independent one-button pick/place demonstration. User specifically requested an existing pathfinding algorithm, minimal features and no reuse of the old simulation models. Implemented partial T10 integration (read-only device health), and new demonstration. Dijkstra is extracted from the existing `offline_planner.Planner.transfer()`; legacy graph, weights, edge validation and queue order are retained. The new demo has a separate 90-cell abstract grid with E5 as an illustrative obstacle, unit edge costs, default E4 to E6. It is not an actual UR3e simulator or collision-validation tool. It cannot call RTDE, Modbus, camera, registration or game, and does not save calibration files. No path is exported to the physical executor.

## Files
- `robot_controller/supervised_game.py`: separate live RTDE Receive/Dashboard and SUSGRIP responses from cycle admission; no RTDE network read while holding work_lock; avoid blocking WebSocket WELCOME handler with device queries. Existing physical admission checks, task confirmation, ARM/ACK, cancellations remain.
- `public/js/dashboard.js`: report actual UR3e and SUSGRIP connection independently from pick/place readiness; preserve actual device-error warnings and reason details.
- `robot_controller/offline_planner.py`: use extracted Dijkstra function without changing legacy graph and geometry-edge validation.
- `robot_controller/path_search.py`: pure shared Dijkstra function, no device or geometry imports.
- `tools/__init__.py`, `tools/pick_place_demo.py`: new independent demo.
- `app.py`: new tab 07 and one click callback with two cell selectors. Neutral webcam label (not fixed to iVCam).
- `ROADMAP.md`, `PROJECT_STATE.md`, `ARCHITECTURE.md`, `SYSTEM_DESCRIPTION.md`, `CHANGELOG.md`, `docs/tracking/decisions.md`, `docs/tracking/D10_motion_gate_policy.md`, `docs/tracking/development_assets.md`: candidate delta and limitations; Excel STALE.
- New history README and test log. Installer staged via `update.bat` and `_update/` only. No calibration, robot settings, physical limit, firmware, speed or TCP changes.

## Acceptance limits
T10 is NOT complete. Physical route authority remains absent (R01/T12); no new hardware writes, no automatically starting game movement. A physical connection and independent capabilities do not constitute a reviewed route. Actual hardware and game moves, full runtime, camera stream interaction and Windows behavior are not tested. The direct RTDE health poll is a new read-only network workload; actual lab behavior still needs verification. Exact 11 patch anchors checked via GitHub; complete local checkout unavailable due to terminal DNS. The updater checks commit and exact blobs, compiles complete changed Python files locally before applying. Focused offline tests use actual new demo source and extracted methods, not a complete application. Matching full Development Assets unavailable; the previous supplemental ZIP was inspected, not a complete suite. No claim of full regression coverage.
