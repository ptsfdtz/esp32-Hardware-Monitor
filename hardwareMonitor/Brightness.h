#pragma once
#include <stdint.h>

// The ESP32 clock is UTC. Use Beijing time (UTC+8) regardless of browser timezone.
class BrightnessSchedule
{
public:
  static constexpr int night = 5;
  static constexpr int day = 100;

  static bool valid(int64_t utc) { return utc >= 1704067200LL && utc < 4102444800LL; }

  static int localMinute(int64_t utc)
  {
    return valid(utc) ? int((utc / 60 + 8 * 60) % 1440) : -1;
  }

  void setTemporary(int level, int64_t utc)
  {
    temporary = level;
    overridePeriod = period(utc);
  }

  void resume() { temporary = 0; }
  bool isTemporary() const { return temporary != 0; }

  int level(int64_t utc)
  {
    if (temporary && period(utc) != overridePeriod) resume();
    if (temporary) return temporary;
    return valid(utc) && localMinute(utc) < 360 ? night : day;
  }

private:
  int temporary = 0;
  int64_t overridePeriod = -1;

  // Include the date so a long sleep cannot carry an override into another day.
  static int64_t period(int64_t utc)
  {
    if (!valid(utc)) return -1;
    return 2 * ((utc + 8 * 3600) / 86400) + (localMinute(utc) >= 360);
  }
};
