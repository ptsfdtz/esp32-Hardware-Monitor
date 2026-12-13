#include "../hardwareMonitor/Brightness.h"
#include <cassert>

int main()
{
  // 2026-12-12 16:00:00 UTC = 2026-12-13 00:00:00 in Shanghai.
  constexpr int64_t midnight = 1797091200LL;
  constexpr int64_t morning = midnight + 6 * 3600;
  BrightnessSchedule schedule;
  assert(schedule.level(0) == 100 && schedule.localMinute(0) == -1);
  assert(schedule.localMinute(midnight - 1) == 1439);
  assert(schedule.localMinute(midnight) == 0);
  for (int second = -1; second < 2 * 86400; ++second)
  {
    const int expected = second >= 0 && second % 86400 < 21600 ? 5 : 100;
    assert(schedule.level(midnight + second) == expected);
  }
  schedule.setTemporary(25, midnight - 2);
  assert(schedule.level(midnight - 1) == 25);
  assert(schedule.level(midnight) == 5 && !schedule.isTemporary());
  schedule.setTemporary(10, morning - 10);
  assert(schedule.level(morning - 1) == 10);
  assert(schedule.level(morning) == 100 && !schedule.isTemporary());
  schedule.setTemporary(40, morning);
  assert(schedule.level(morning + 86400) == 100);
  schedule.setTemporary(20, midnight);
  schedule.resume();
  assert(schedule.level(midnight) == 5);
}
