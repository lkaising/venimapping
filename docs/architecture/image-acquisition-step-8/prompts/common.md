## Shared Rules for Step 8

- Work only from the read-only worktree, read-only reference paths, and your output root.
- Write only the allowed files listed in the header under the output root.
- Never touch production library code, package headers, unit test files, `package.xml`, bring-up files, camera XML files, driver files, or host network settings.
- Never start `vimbax_camera_node` or open camera hardware during an agent stage. The harness owns all camera access.
- Never add `NOLINT`, compiler diagnostic ignore pragmas, `DISABLED_`, or `GTEST_SKIP`.
- Do not use web search or network fetch tools.
- Follow the prose rules in this repository: write short, plain sentences without em dashes, semicolons, or contractions.

{shared_writing}

{shared_finishing}
