#include "AiMonitor.h"
#include "Feed.h"
#include <string.h>

AiReading aiReadings[3];
static FeedTimer feed;
static uint32_t frames;

static bool field(const char *&p, int minValue, int maxValue, char end, int &value)
{
  bool negative = *p == '-';
  if (negative) ++p;
  if (*p < '0' || *p > '9') return false;
  value = 0;
  while (*p >= '0' && *p <= '9')
  {
    value = value * 10 + (*p++ - '0');
    if (value > maxValue) return false;
  }
  if (negative) value = -value;
  return value >= minValue && *p++ == end;
}

// AI=state,5h used %,7d used % in Codex | Gemini | Claude order. -1 = unavailable.
bool parseAiFrame(const char *data, uint32_t now)
{
  if (strncmp(data, "AI=", 3) != 0) return false;
  const char *p = data + 3;
  AiReading next[3];
  for (int i = 0; i < 3; ++i)
  {
    if (!field(p, AI_OFF, AI_STOP, ',', next[i].state) ||
        !field(p, -1, 100, ',', next[i].fiveHour) ||
        !field(p, -1, 100, i == 2 ? '\0' : '|', next[i].sevenDay))
      return false;
  }
  memcpy(aiReadings, next, sizeof(next));
  feed.received(now);
  ++frames;
  return true;
}

bool aiOnline(uint32_t now)
{
  return feed.online(now);
}

uint32_t aiFrames()
{
  return frames;
}
