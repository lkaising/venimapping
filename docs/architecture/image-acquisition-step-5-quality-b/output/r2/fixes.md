# Round 2 fixes

| Finding | Status | Check | Code lines | Comment lines | What changed or why it was rejected |
|---|---|---|---:|---:|---|
| r2-1 | applied | I traced feature script priority in `pop_script` and checked the lock scopes in `begin_call`, `get_feature`, and `set_feature`. | 0 | -3 | Shortened the script priority and mutex comments. Removed three comments that repeated the call log, delay, and write rules. |
| r2-2 | applied | I found one caller of `locked_while_streaming` and checked all four feature names against design section 11. The setter holds `mutex_`. | -5 | 0 | Moved the active-stream predicate into `write_refusal` and removed the private helper. Both refusal paths still return `access_error(name)`. |
| r2-3 | applied | I checked both pull callers and the `receive_seq()` definition. The accessor reads one field without taking a lock. | -1 | 0 | Appended the frame sequence directly under `hooks_->mutex`. Only a successful pull with a frame reaches the append. |
| r2-4 | applied | I traced a missing index and an existing record through `taken_seqs` and compared the return with `lookup`. | -3 | 0 | Used one conditional return under the mutex. A missing index gives an empty vector. An existing index gives a copy of its sequence list. |
| r2-5 | applied | I checked `bound_init`, the slice bounds in `entries_between`, and the thread-local store in `ExitGuard` against the header comments. | 0 | -3 | Removed two helper comments. Combined the `WorkerInit` instruction and the worker join rule above `WorkerExitMark`. |
| r2-6 | applied | I compared five lifecycle waits, five default stress waits, and the stream stop callback. Each path reports one `ADD_FAILURE` on timeout. | -8 | 0 | Moved the bounded wait and failure message into `Gate::pass`. Each caller keeps its gate, timeout, and message. |
| r2-7 | applied | I checked that GoogleTest flushes stdout in `PrintTestPartResult` and that `join_within` waits for thread-exit readiness before joining. | -2 | 0 | Removed both explicit flushes in `join_within`. A timeout still reports `ADD_FAILURE` and aborts. The destructor keeps its ten-second fallback. |
| r2-8 | applied | I checked that `create` returns an allocated controller on success, `Rig` throws on failure, and no caller starts a rig after reset. | -3 | 0 | Removed the unreachable null check from `Rig::start`. Start still binds the worker and reports a controller start error. |
| r2-9 | applied | I traced `stream_call` from the delay through the callback and checked the ordering assertions in `FeedOpenDeadline`. | 0 | -1 | Removed the comment above `kStartEnded`. The callback still marks the end of the delay, and the case keeps the 5000 ms default deadline assertion. |
| r2-10 | applied | I compared all three shutdown predicates and their limits. The start gate holds the worker during the destructor status poll. | -2 | 0 | Added `wait_for_shut_down`. The three `EXPECT_TRUE` calls still check `kShutDown` within 2000, 1000, and 2000 ms, respectively. |
| r2-11 | applied | I traced `Controller.Shutdown` from the take wait through the consumer join, gate release, and shutdown join. | 0 | -1 | Removed the comment above `hold_stream_stop`. The consumer still has to return before the test opens the stop gate. |
| r2-12 | applied | I checked the retry stop count, lease maximum, reconciliation wait, and stopper startup against the four comment blocks. | 0 | -4 | Shortened the serial-worker comment and removed three comments that repeated stress case code. |
| r2-13 | applied | I compared the closer's `go.load()` loop with `spin_until`. Both fence on each miss, and the main thread sets `go` before opening the second feed. | -2 | 0 | Used `spin_until` for the start signal in all 4000 close-versus-open runs. A missing signal now reports a timeout and aborts. |
| r2-14 | applied | I mapped draws 0 through 15 to their gateway calls, feature keys, error codes, apply flags, and random delay draws. | -6 | 0 | Replaced nine scripted outcomes with a table. Draws 9 through 15 keep the exposure change and both delays. Each iteration keeps its sleep draw. |
| r2-15 | applied | I traced partial thread startup and normal exit. GCC 13 supplies each token and requests stop before joining. Each loop can exit independently. | -3 | 0 | Replaced the shared stop flag and guard with each user thread's stop token. All five users join before the chaos assertions. |
| r2-16 | applied | I checked that `stop_after` always runs shutdown and ignores stop requests. Each joinable `std::jthread` joins during destruction. | -2 | 0 | Cleared `stoppers` before the 20 ms post-shutdown interval. All shutdown callers finish while the chaos users still run. |

## Notes for the next audit

No additional findings.
