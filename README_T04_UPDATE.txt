T04.02 + T04.03 candidate (base main 230e251d6705fb0305354ec055d88cebc21a55b8)
1. Stop project app/server safely using normal lab procedure; update never stops or moves robot.
2. Extract this ZIP into the existing project root (the folder containing app.py and run_all.bat). Overwrite update.bat and staging _update/ files if prompted. Do not replace the production repository with the ZIP. Keep calibration and config files intact.
3. Run update.bat; choose 1. The updater checks source blobs and all anchors and parses changed Python sources before writing. If STOP, send exact error; do not force or bypass. Backup is created outside project folder. Choice 3 runs preflight only.
4. After successful apply, launch run_all.bat normally. Check startup, recognition, locked coordinates, gripper status and read-only route preview; no motion or fresh hardware tests required for this software check. T12 still blocked by route authority.
5. If update causes regression, stop project safely and run update.bat option 2. Keep _update staging until acceptance or rollback is complete. Rollback refuses to overwrite subsequent edits.
6. After your verification, commit only production source and docs; do not stage _update/ or dev tests. The repo has old tracked _update entries; exclude staging from this commit and do not blindly git add . . Follow your existing project workflow. No automatic push.
T04.01 files are included. No additional config or calibration values to enter. Excel tracker is still STALE. Test supplement is separate, not a replacement for previous dev bundle.

Corrected packaging: motion_settings.py base blob SHA fixed; no runtime patch changes. If original update stopped at preflight, extract this ZIP over staging and choose 3 (check only), then 1 if passed.
