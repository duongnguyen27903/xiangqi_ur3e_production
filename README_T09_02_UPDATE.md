# T09.02 / E28 candidate — camera observation lifecycle

Base: GitHub main `dee05de6e3e5e23f9c531a5ab55e0890b7c1fd6f` (T09 E27). Last fully accepted ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`.

## Scope
- C09: pass server frame receipt timestamp from VisionService through app `_detect_frame` into FixedCamera.observe. Keep existing timestamp API for other callers and the existing 5 s freshness limit. This does not identify hardware sensor exposure time, prove visibility, or complete independent registered vision.
- C10: store preparation completion time alongside the exact in-memory candidate and initial occupancy. Require a newly registered frame strictly after preparation, not the same cached frame. Preserve occupancy/identity/1 mm consistency policy.
- C08/C10: reject expired observations after independent review and before the first gripper action; detect mutation of bound initial/current observations by the reviewer. Discard pending candidate on any attempted service run and on the manual UI rejection path. Existing safeguards, no automatic retry/Home, and strict profile checks remain.
- No new authority/reviewer implementation, motion targets, Home, TCP, calibration/configuration, speeds, game capture, or device writes. R01/T12 remain blocked. T09 remains partial candidate. No automatic commit/push.

## Apply
Stop the runtime. Check `git status` and the base SHA. A local development branch from the base is recommended. Extract the update at the repository root; use fixed `update.bat` option 3 (check), then option 1 (apply), option 2 (rollback). No tests run during setup or startup. The updater checks HEAD, changed file blobs and three unchanged caller blobs, anchor uniqueness and compile of transformed Python before writing. Backup preserves originals; rollback refuses changed files. Backup stays in `_update/backup_T09_02`; archive it separately before attempting a second apply after rollback. `_update` is staging, not production. Do not commit staging or tests. The package replaces the common update launcher/staging payload; keep an older installer separately if needed.

## Evidence and limitations
Read the exact GitHub sources through the connector. All 16 source anchors checked unique. Terminal DNS prevented cloning the full tree. 15/15 isolated tests run against transcribed exact method excerpts (stub clock/geometry, no production imports); 8/8 updater tests with a synthetic directory. The supplement also contains a full-source AST wiring test not executed here; run offline after applying. No complete matching E27 Development Assets in Project (only older T02/T03 archives present). No full regression, Windows execution, live camera/robot/gripper, or physical clearance validation. Excel STALE. No actual motion approved.
