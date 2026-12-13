// Build with hardwareMonitor/Panel.cpp, C++17.
#include "../hardwareMonitor/Panel.h"
#include <algorithm>
#include <array>
#include <cassert>
#include <set>

using Frame = std::array<uint8_t, panel::bytes>;
static Frame draw(int id, int state, int usage, unsigned phase)
{
  Frame pixels;
  panel::Screen(pixels.data()).ai(id,{state,usage,-1},phase);
  return pixels;
}

int main()
{
  // The first two SSD1306 pages belong to the client name and live status.
  constexpr int header = 2*128;
  std::set<Frame> bodies;
  for (int id=0; id<3; ++id)
  {
    std::set<Frame> loop;
    for (unsigned t=0; t<panel::idleFrames; ++t)
    {
      for (int state=AI_OFF; state<=AI_STOP; ++state)
      {
        auto idle = draw(id,state,-1,t);
        const auto quota = draw(id,state,0,t);
        assert(std::equal(idle.begin(),idle.begin()+header,quota.begin()));
        assert(idle == draw(id,state,-1,t+panel::idleFrames));
        assert(idle != quota && idle != draw(id,state,100,t));
        if (state == AI_OFF)
        {
          std::fill_n(idle.begin(),header,0);
          assert(bodies.count(idle)==0);
          loop.insert(idle);
        }
      }
    }
    assert(loop.size()>=12);
    bodies.insert(loop.begin(),loop.end());
  }
}
