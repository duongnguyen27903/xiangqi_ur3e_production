T07 + T08 + T09 — partial candidate
Base: main c0db1168cfca4cc80408ac518d00e08deea17351
Last fully accepted: V8.1-T02

1. Stop app / server. Do not run the update while devices are controlled.
2. Extract update.bat and _update/ into the root of the local Git checkout.
3. Run update.bat (optional: update.bat --check for read-only preflight).
4. On UPDATE OK, start the normal UI with the existing launcher.
5. On STOP, do not force or change the SHA. Keep the output for review.
6. Roll back with update.bat --rollback if needed; it refuses if patched files have since changed.

No tests run at startup. No hardware commands during update. No Git commit/push.
Backup: .git/t07_08_09_backup; keep until accepted. Do not commit _update/.

Scope: SafetyService (admission and route contract), raw VisionService (independent
frame capture; registered inference still serialized), PickPlaceService (existing
cycle with old class alias), fixes game invalidation callback after T06. Corrects
piece diameter 37->36 mm and diagnostic fingertip geometry 170->175 mm. The
existing capsule proxy is retained; capsule/body envelope and physical clearance
remain unverified. Board config and measured data are not overwritten.

IMPORTANT: no commissioned route provider included. Preview is NOT authorized.
Real pick/place remains blocked until route/environment/grasp verification is
provided and validated. No fake authority, no automatic retry or Home on fault.
This is not a full T07–T09 or T12 acceptance. T03/T04/T05/T06 not re-accepted.

Verification: GitHub connector read at fixed commit; 25 exact code/doc anchors
checked (all unique), 14 isolated offline tests passed using route_plan matching
GitHub blob and pose_math stub. Updater and new modules compile. Terminal GitHub
DNS failure prevented checkout; full transformed source is compiled on the local
machine before writes. Full runtime, Windows, hardware, full test suite not run.
Excel tracker remains STALE. Supplemental tests packaged separately.
