#pragma once
#include "AiMonitor.h"
#include "Feed.h"

// One bit per pixel in SSD1306 page order. Also used by the web sample renderer.
namespace panel {
constexpr int bytes = 128 * 8;
constexpr unsigned idleFrames = 48;
constexpr unsigned aiFrameMs = 125;
struct History {
  uint8_t samples[60] = {};
  int count = 0;
  void add(int value);
  int peak() const;
};

class Screen {
public:
  explicit Screen(uint8_t *buffer);
  void ai(int id, const AiReading &r, unsigned phase);
  void trend(int id, int load, int temp, const History &history, bool held = false);
  void large(int id, int value, bool held = false);
  void usage(const int load[3]);
  void landscape(int id, unsigned phase, int minute, FeedState state);
  void example(DisplayMode mode, int id);
private:
  uint8_t *buf;
  void dot(int x, int y, bool on = true);
  void box(int x, int y, int w, int h, bool on = true);
  void line(int x0, int y0, int x1, int y1, bool on = true);
  void text(int x, int y, const char *s, bool bold = false, bool on = true);
  void symbol(int id);
  void label(int id, const char *info);
  void value(int center, int y, int height, int n, bool temperature = false);
  void gauge(int x, int y, int width, int percent);
  void skyline(int start, unsigned phase);
  void clockFace(int minute);
  void terminal(unsigned phase, bool working);
  void constellation(unsigned phase);
  void reader(unsigned phase);
  void sparkle(int x, int y, int radius);
};
}
