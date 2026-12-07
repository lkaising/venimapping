# Round 2 defect fixes

This task answers the one `defect` finding of round 2, r2-10. It applies r2-10 and changes only `src/venimapping_camera/src/acquisition_support/control_block.cpp`.

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---|---|---|
| r2-10 | applied | Traced `launch_worker`, `shutdown`, `on_worker_thread`, `stop_wait_locked`, and `~AcquisitionController` across the unlocked `join` window | 9 | 0 | Added a `thread_local` marker in `active_worker()`, set it on worker start, required it beside `worker_id_`, and replaced the join comment |

## Differences from the text of the finding

1. r2-10 asks for `inline static thread_local const ControlBlock* active_worker_ = nullptr;` in `control_block.hpp`.
2. Because `.clang-tidy` does not set `ClassMemberCase`, clang-tidy checks a static data member with `VariableCase` (`lower_case`) and rejects the trailing underscore.
3. This fix puts `thread_local const ControlBlock* worker = nullptr;` inside an anonymous-namespace helper `active_worker()` in `control_block.cpp`, matching `consumer_token()` in `frame_fanout.cpp`.
4. The pointer has trivial destruction, so it keeps its value through thread-local destruction until thread exit.

## Notes for the next audit

1. None.
