# Step 5 harness progress

Temporary note of the task that builds the step 5 harness. The last commit
of the task deletes it.

## Done

1. Baselines of the earlier dry runs before any change: step 1 127/127,
   step 4 289/289, and step 4 quality 273/273 from the worktree at
   d2c0c64. Step 2-3 161/161 and step 2-3 quality 209/209 from scratch
   clones with src/ of 9a17af6 and bcd8d2f.
2. Core: kind key timeout_s, build.ctest_timeouts, build.installed_consumer,
   build.cmake_errors, tests/test_step5_core.py.
3. Step 5 config, checks, report, prompts, settings, plan, and dry run.
4. Real-tool checks in a scratch copy: sanitizers, consumer, no-ROS, CMake.
   All gave the expected results.

## Next

1. Commit the dry run. Run the earlier dry runs again and compare.
2. Preflight with --skip-agents, push, full preflight.
3. Delete the scratch copies and this note.

## Open problems

None.
