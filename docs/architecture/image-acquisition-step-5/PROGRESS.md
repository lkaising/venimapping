# Step 5 harness progress

Temporary note of the task that builds the step 5 harness. The last commit
of the task deletes it.

## Done

1. Baselines of the earlier dry runs at d2c0c64: step 1 127/127, step 4
   289/289, step 4 quality 273/273 (from the worktree). Step 2-3 and step
   2-3 quality need src/ from 9a17af6 and bcd8d2f (scratch clones).
2. Core: kind key timeout_s, build.ctest_timeouts, build.installed_consumer,
   tests/test_step5_core.py.
3. Step 2-3 baseline 161/161 from a scratch clone with src/ of 9a17af6.
4. Step 5 config, checks, report, prompts, settings, and plan.

## Next

1. Run the whole step 5 dry run and commit it.
3. Compare the earlier dry runs after the change.
4. Real-tool checks, skip-agents preflight, push, full preflight.

## Open problems

None.
