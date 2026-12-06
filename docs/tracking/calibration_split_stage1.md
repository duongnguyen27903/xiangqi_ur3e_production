# Calibration split, stage 1 (candidate)
Base: main 2b84f7696c1017499b7364d43d4b65236ba7927a (T10.20 HF02).
Last accepted whole ticket: T02 27206b46c60dab9e6e8c384290ec768c32951b1a.
- Runtime BaseRegistration.load reads the existing exported board_reference_90.json, verifies binding, source identity, settings, scopes, saved image matrix and row consistency. Live camera status remains live, not read from the export.
- app startup no longer saves cleared camera data or archives registration on missing lock. In-memory mismatched camera lock is still rejected. Status callback reads rather than exports.
- Explicit standalone board export tool. No app/game/device initialization. Existing measured binding required. Tool refuses overwrite if prior table identity or rows differ.
- PARTIAL: original calibration UI, mutation methods, survey, teaching and historical reconstruction remain. The geometry builder stays in BaseRegistration for compatibility. No full separation claim. No calibration values, robot parameters, safety authority, game execution or tracked calibration files are changed by this patch.
- Verification: pinned source blobs and compile checked on local --check/--apply; isolated updater/reader tests only in delivery environment, not Windows/Gradio/hardware. No auto commit/push. T12 remains open; Excel STALE.
