# Vision UI HF01 — candidate 10/12/2026

Base: stable_code `cd685f4fe689c0fae99d21992b7eac89f0136627`. Last documented whole-ticket acceptance: `V8.1-T02-accepted` (`27206b46...`). Not marked stable. HF01 fixes the exact GitHub anchor in vision/worker.py (space after comma). The failed previous preflight wrote no source files; overwrite the old updater files and rerun --check. All ten replacement anchors matched exactly once against the pinned GitHub source.

1. Close the runtime, verify the robot/workcell is in a safe idle state, extract these files into the repository root (beside `run_all.bat`).
2. From Command Prompt: `update_vision.bat --check` (checks exact HEAD and blobs, target modifications, anchors and Python syntax; no writes).
3. `update_vision.bat` applies the update and creates `.vision_ui_backup_cd685f4`. Restart normally.
4. To undo, stop runtime and use `update_vision.bat --rollback`. It refuses to overwrite files changed since applying.

The update preserves local camera configuration (including confidence) and does not overwrite `update.bat`. If the target HEAD or files differ, stop and rebase the candidate; do not force it. Review `git diff` before committing. No automated commit or push.

## Scope
- `ui/workbench.py`: full-width Vision tab with Camera/ONNX/YOLO visible together, rectified ONNX and recognized board plus diagnostic details. Existing control tabs and callbacks unchanged.
- `ui/vision_view.py`: paint YOLO boxes/centers on the stored inference image; label age and origin. No inference or device calls by the renderer.
- `ui/dashboard.css`: compact full-width layout, responsive wrap on small screens. Actual one-viewport fit depends on screen size and browser zoom.
- `vision/worker.py`, `vision/runtime.py`: cache last completed YOLO inference image/detection metadata with a separate display lock. No changes to inference schedule, thresholds, returned detection results, motion checks or hardware commands. One extra copy per successful YOLO inference. Background remains off if configured off; until the first task inference, the YOLO panel is empty. Historical images never masquerade as live camera frames.
- Append scope note to ROADMAP.md, PROJECT_STATE.md, ARCHITECTURE.md, SYSTEM_DESCRIPTION.md and docs/tracking/decisions.md. Tracker Excel not updated.

## Tests
See `test_report.txt`. Offline source-shaped fixtures, synthetic data, real OpenCV and Gradio layout smoke test. Source inspected using GitHub connector; DNS prevents full checkout. No full project test, actual browser rendering, Windows or hardware verification. Actual installer validates all exact file blobs and compiles transformed Python before writes. Test script is standalone, not imported or executed by runtime or installer.
