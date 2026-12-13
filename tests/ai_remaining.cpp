// Build with hardwareMonitor/Panel.cpp, C++17.
#include "../hardwareMonitor/Panel.h"
#include <array>
#include <cassert>

using Frame = std::array<uint8_t,panel::bytes>;
static Frame draw(int id, int fiveHourUsed, int sevenDayUsed)
{
  Frame pixels;
  panel::Screen(pixels.data()).ai(id, {AI_IDLE, fiveHourUsed, sevenDayUsed}, 0);
  return pixels;
}

static bool lit(const Frame &pixels, int x, int y)
{
  return (pixels[(y / 8) * 128 + x] & (1 << (y % 8))) != 0;
}

int main()
{
  for (int id = 0; id < 3; ++id)
  {
    for (int used = 0; used <= 100; ++used)
    {
      const auto both = draw(id, used, 62);
      const auto weekly = draw(id, -1, used);
      const auto shortOnly = draw(id, used, -1);
      const int filled = ((100 - used) * 125 + 50) / 100;
      for (int x = 0; x < 125; ++x)
      {
        const bool expected = x < filled && x % 5 != 4;
        for (const auto *frame : {&both, &weekly, &shortOnly})
          assert(lit(*frame, x + 2, 55) == expected);
      }
      for (int y = 17; y < 52; ++y)
        for (int x = 0; x < 83; ++x)
          assert(lit(both,x,y) == lit(weekly,x,y) && lit(both,x,y) == lit(shortOnly,x,y));
    }
    assert(draw(id, -1, -1) != draw(id, 0, -1));
    assert(draw(id, 28, 0) != draw(id, 28, 100));
  }
}
