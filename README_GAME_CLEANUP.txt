GAME PHYSICAL VERIFICATION CLEANUP — candidate 06/12/2026
Base: main / 8122d335916c45e8431c719584bb9f2dfd9e44c6 (T11.07A)
Last fully accepted ticket: T02 / 27206b46c60dab9e6e8c384290ec768c32951b1a

1. Stop game server, Workbench and all device clients. Ensure robot stationary.
2. Extract update.bat and _update/apply.py into the current repository root.
3. From the repository root, run:
     update.bat --check
   No file modifications occur. If any mismatch or residual caller is reported, stop.
4. If CHECK OK, run:
     update.bat --apply
   Creates branch cleanup/game-physical-verification from the pinned base (unless
   already on that branch), saves originals in _update/game_cleanup_backup,
   and modifies the 10 listed files. Does not commit or push.
5. Inspect git diff. Restart software normally; no test added to startup.
   Hardware game is intentionally unavailable. Simulation and camera logical
   observations remain. No new physical verifier/executor is included.
6. To undo BEFORE committing, stop software and run update.bat --rollback.
   Rollback refuses mismatched HEAD or changed output files and retains branch/backup.

Scope: remove the obsolete YOLO game verification field and gating, old post-move
camera verification, legacy hardware game dispatch and its UI state. Preserve
ONNX complete/fresh board observations and logical board matching, YOLO XY
localization, rules, simulation, ARM session handshake, independent device readiness,
stop/fault handling, UR3e/SUSGRIP drivers, calibration, native motion, fixed-Z cycle.
Do not use an unverified route or replace verification with a constant success.
The next real executor must provide independently validated physical execution
and result verification. Hardware result messages cannot commit game moves now.

Verification: exact GitHub base and edit anchors inspected through connector.
8/8 focused checks passed on a mirrored transformation of the retrieved JS
using fake dependencies, including syntax of all three changed JS files.
10/10 local updater helper tests passed on temporary Git fixtures.
No complete clone (terminal DNS), full tree scan, Windows, full runtime, or hardware
verification in this environment. The local --check performs the real pinned
file transformations, syntax checks and tracked executable legacy-marker audit.
If additional callers are found, the installer stops before editing anything.
Full matching Development Assets not available; separate supplement only.
Excel tracking STALE. No stability or hardware acceptance claim.
