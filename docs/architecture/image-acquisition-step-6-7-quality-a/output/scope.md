# Scope of the quality pass

The runner writes this file at the run base. A change outside this scope fails the Q1 check.

Each line of these files is in scope:

- `src/venimapping_camera/include/venimapping_camera/acquisition_controller.hpp`
- `src/venimapping_camera/src/acquisition_controller.cpp`
- `src/venimapping_camera/src/acquisition_support/lease_link.hpp`
- `src/venimapping_camera/src/acquisition_support/lease_link.cpp`
- `src/venimapping_camera/src/acquisition_support/stream_session.hpp`
- `src/venimapping_camera/src/acquisition_support/stream_session.cpp`
- `src/venimapping_camera/src/acquisition_support/stream_start.cpp`
- `src/venimapping_camera/src/acquisition_support/stream_recovery.cpp`
- `src/venimapping_camera/src/acquisition_support/stream_session_helpers.hpp`
