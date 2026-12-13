#pragma once
#include <stdint.h>

enum AiState { AI_OFF, AI_IDLE, AI_RUN, AI_WAIT, AI_DONE, AI_ERROR, AI_STOP };

struct AiReading
{
  int state = AI_OFF;
  // USB carries percent used. Missing windows stay missing when displayed.
  int fiveHour = -1;
  int sevenDay = -1;

  int fiveHourLeft() const { return fiveHour < 0 ? -1 : 100 - fiveHour; }
  int sevenDayLeft() const { return sevenDay < 0 ? -1 : 100 - sevenDay; }
};

extern AiReading aiReadings[3];
bool parseAiFrame(const char *data, uint32_t now);
bool aiOnline(uint32_t now);
uint32_t aiFrames();
