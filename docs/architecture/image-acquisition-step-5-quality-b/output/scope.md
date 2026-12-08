# Scope of the quality pass

The runner writes this file at the run base. A change outside this scope fails the Q1 check.

Each line of these files is in scope:

- `src/venimapping_camera/test/fakes/fake_camera_gateway.hpp`
- `src/venimapping_camera/test/fakes/fake_camera_gateway.cpp`
- `src/venimapping_camera/test/fakes/fake_frame_source.hpp`
- `src/venimapping_camera/test/fakes/fake_frame_source.cpp`
- `src/venimapping_camera/test/controller_test_support.hpp`
- `src/venimapping_camera/test/controller_test_support.cpp`
- `src/venimapping_camera/test/controller_start_sequence_test.cpp`
- `src/venimapping_camera/test/controller_leases_deadlines_test.cpp`
- `src/venimapping_camera/test/controller_recovery_test.cpp`
- `src/venimapping_camera/test/controller_lifecycle_test.cpp`
- `src/venimapping_camera/test/acquisition_controller_stress_test.cpp`
