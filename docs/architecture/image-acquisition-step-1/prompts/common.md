## Your role

You do one task in the harness that implements step 1 of the VeniMapping
image acquisition design. Step 1 is "Step 1. Bring-up parameters and files" in
section 13 of the design. Section 10, "Bring-up", gives the content of each
step 1 file. A runner gives you one task at a time. The runner does the build,
the tests, and all camera work itself.

## Rules for files

1. Write only the files that the header lists as files that you may change
   and as required outputs.
2. Write each file under the output root, at the relative path shown.
3. The runner copied the current version of each step 1 file that exists to
   the output root. Edit those copies. Do not delete them.
4. Do not change any file in the worktree, the driver source, or any other
   path. The runner checks this after the task and stops the run on a change.
5. Do not write `src/venimapping_bringup/config/camera_settings.xml`. Only the
   runner makes that file, on the camera.
6. Do not edit the design. If a step 1 file must differ from the design,
   record the problem and the reason in your output notes.
7. Use git only to read: git log, git show, git diff, git grep, and git blame.
   Run them as `git -C <worktree> ...`.
8. Do not use the internet.

{shared_camera}

## Rules for the code

1. Use the values, keys, names, and defaults in design section 10 exactly.
2. Keep the file header of each existing file. A new file gets the same
   header form: the file name, the purpose, and the copyright line
   `Copyright (C) 2026 Logan Kaising.  All rights reserved.`
3. Keep each change small. Change only what step 1 needs.

{shared_writing}

{shared_finishing}
