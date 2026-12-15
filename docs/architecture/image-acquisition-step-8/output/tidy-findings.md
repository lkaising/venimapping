# clang-tidy findings of stage tidy-1

The runner writes this file from the tool report. The tool report is in `docs/architecture/image-acquisition-step-8/output/tidy/tidy-1-a1/report.txt`.

- Result: clang-tidy reported 18 findings: src/venimapping_camera/probes/camera_feed_probe.cpp:696 modernize-return-braced-init-list; src/venimapping_camera/probes/camera_feed_probe.cpp:958 modernize-use-integer-sign-comparison; src/venimapping_camera/probes/camera_feed_probe.cpp:958 modernize-use-integer-sign-comparison; src/venimapping_camera/probes/camera_feed_probe.cpp:1014 modernize-use-integer-sign-comparison; src/venimapping_camera/probes/camera_feed_probe.cpp:1014 modernize-use-integer-sign-comparison; src/venimapping_camera/probes/camera_feed_probe.cpp:1216 bugprone-unchecked-optional-access; src/venimapping_camera/probes/camera_feed_probe.cpp:1217 bugprone-unchecked-optional-access; src/venimapping_camera/probes/camera_feed_probe.cpp:1218 bugprone-unchecked-optional-access

| File | Line | Column | Check | Text |
|---|---|---|---|---|
| src/venimapping_camera/probes/camera_feed_probe.cpp | 696 | 12 | modernize-return-braced-init-list | avoid repeating the return type from the declaration; use a braced initializer list instead [modernize-return-braced-init-list] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 958 | 10 | modernize-use-integer-sign-comparison | comparison between 'signed' and 'unsigned' integers [modernize-use-integer-sign-comparison] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 958 | 44 | modernize-use-integer-sign-comparison | comparison between 'signed' and 'unsigned' integers [modernize-use-integer-sign-comparison] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1014 | 10 | modernize-use-integer-sign-comparison | comparison between 'signed' and 'unsigned' integers [modernize-use-integer-sign-comparison] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1014 | 40 | modernize-use-integer-sign-comparison | comparison between 'signed' and 'unsigned' integers [modernize-use-integer-sign-comparison] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1216 | 56 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1217 | 62 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1218 | 60 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1219 | 48 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1220 | 49 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1221 | 47 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1222 | 51 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1223 | 52 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1226 | 13 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1228 | 25 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1231 | 24 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1232 | 26 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
| src/venimapping_camera/probes/camera_feed_probe.cpp | 1249 | 58 | bugprone-unchecked-optional-access | unchecked access to optional value [bugprone-unchecked-optional-access] |
