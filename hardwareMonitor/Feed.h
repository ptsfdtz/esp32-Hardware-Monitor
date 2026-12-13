#pragma once

#include <stdint.h>
#include "DisplayMode.h"

class FeedTimer
{
public:
  void received(uint32_t now)
  {
    last = now;
    active = true;
  }

  bool online(uint32_t now)
  {
    // Latch the timeout so an old sample can't return when millis() wraps.
    if (active && now - last >= 8000u) active = false;
    return active;
  }

private:
  uint32_t last = 0;
  bool active = false;
};

enum class FeedState { Live, PcOffline, AiOffline, HardwareOffline };

inline FeedState feedState(DisplayMode mode, bool ai, bool hardware)
{
  if (mode == DISPLAY_MODE_AI ? ai : hardware) return FeedState::Live;
  if (!ai && !hardware) return FeedState::PcOffline;
  return ai ? FeedState::HardwareOffline : FeedState::AiOffline;
}
