// Build with hardwareMonitor/Panel.cpp, C++17.
#include "../hardwareMonitor/Panel.h"
#include <array>
#include <cassert>
#include <set>

using Frame = std::array<uint8_t, panel::bytes>;
static Frame render(int id, int minute, FeedState state = FeedState::PcOffline, unsigned phase = 0)
{
  Frame pixels;
  panel::Screen(pixels.data()).landscape(id, phase, minute, state);
  return pixels;
}

int main()
{
  FeedTimer timer;
  assert(!timer.online(0));
  timer.received(100);
  assert(timer.online(8099) && !timer.online(8100));
  assert(!timer.online(100)); // Wrap after an extended outage.
  timer.received(UINT32_MAX - 1000);
  assert(timer.online(6998) && !timer.online(6999));
  timer.received(7000);
  assert(timer.online(7000));

  for (auto mode : {DISPLAY_MODE_AI, DISPLAY_MODE_TREND, DISPLAY_MODE_DASHBOARD, DISPLAY_MODE_SPLIT})
  {
    const bool ai = mode == DISPLAY_MODE_AI;
    assert(feedState(mode, true, true) == FeedState::Live);
    assert(feedState(mode, ai, !ai) == FeedState::Live);
    assert(feedState(mode, false, false) == FeedState::PcOffline);
    assert(feedState(mode, !ai, ai) == (ai ? FeedState::AiOffline : FeedState::HardwareOffline));
  }

  std::set<Frame> clocks;
  for (int t = -1; t < 1440; ++t) assert(clocks.insert(render(0,t)).second);
  assert(render(0,-1) == render(0,1440));
  assert(render(1,0) == render(1,1439));
  assert(render(1,0) != render(1,0,FeedState::PcOffline,3));
  const auto pc = render(2,100);
  const auto ai = render(2,100,FeedState::AiOffline);
  const auto hw = render(2,100,FeedState::HardwareOffline);
  assert(pc != ai && pc != hw && hw != ai);
}
