# T10.03 candidate


## T10.03 — Dọn khung nhà cung cấp tuyến chưa triển khai (candidate)
- Base `459ccc584aedb6676ec8a9f1f30922821e02b81b` (main/T10.02 HF01); accepted whole ticket T02 `27206b46c60dab9e6e8c384290ec768c32951b1a`. User requested removing the unused authority abstraction. Remove both unused Protocol declarations, stored provider, dynamic capability discovery and disabled execution UI. No substitute provider/module, no fake approval.
- C08/C10, D04/D10, B04/R01: real route verification is still missing. The active product prepares candidates only. Current `PickPlaceService.run()` reports unavailable without device I/O. Preserve the existing executor's implemented sequence in `_execute_reviewed`, with explicit mandatory real review operation at invocation; no caller in UI/game; no default approval or new permission. Preserve candidate/observation binding, resource, device, context, feedback, environment, endpoint and stop-on-fault checks. No changes to physical settings, driver commands, calibration files, game rules, or manual survey/teaching/preview.
- R01 now tracks missing physically verified execution integration, not a missing Python file. T07/T09 partial, T12/R01 open; G05 requires negative verification. Historic entries retained as evidence; this note supersedes their current architecture descriptions. Excel STALE. Terminal GitHub DNS unavailable; source retrieved through GitHub connector; pinned blob preflight and offline checks only. No full Windows/runtime/hardware acceptance; no automatic commit/push. See `docs/tracking/history/T10_03/README.md` and separate development supplement.

Verification is recorded in the separate development supplement and update README.
