#include <cstdio>
#include "venimapping_camera/types/acquisition_error.hpp"
int main()
{
  using venimapping::camera::AcquisitionCode;
  for (int value = -1; value <= 13; ++value) {
    const auto text = venimapping::camera::to_string(static_cast<AcquisitionCode>(value));
    std::printf("%d %.*s\n", value, static_cast<int>(text.size()), text.data());
  }
  return 0;
}
