// Compile on the host with hardwareMonitor/AiMonitor.cpp (no Arduino dependencies).
#include "../hardwareMonitor/AiMonitor.h"
#include <assert.h>

int main()
{
  assert(!aiOnline(0));
  assert(parseAiFrame("AI=2,-1,5|1,-1,0|0,-1,-1", 1000));
  assert(aiReadings[0].state == AI_RUN && aiReadings[0].sevenDay == 5);
  assert(aiReadings[1].fiveHour == -1 && aiReadings[1].sevenDay == 0);
  assert(aiReadings[2].state == AI_OFF);
  assert(aiReadings[0].fiveHourLeft() == -1 && aiReadings[0].sevenDayLeft() == 95);
  assert(aiReadings[1].sevenDayLeft() == 100);
  assert(aiReadings[2].fiveHourLeft() == -1 && aiReadings[2].sevenDayLeft() == -1);
  assert(!parseAiFrame("AI=3,100,2|2,-1,0|1,0,101", 2000));
  assert(!parseAiFrame("AI=1,1,1|2,1,1", 2000));
  assert(!parseAiFrame("AI=7,0,1|1,1,1|1,1,1", 2000));
  assert(!parseAiFrame("AI=2,-1,5|1,-1,0|0,-1,-1x", 2000));
  assert(aiReadings[0].state == AI_RUN && aiFrames() == 1);
  assert(aiOnline(8999) && !aiOnline(9000));
  assert(parseAiFrame("AI=1,0,0|1,0,0|3,100,30", UINT32_MAX - 1000));
  assert(aiOnline(4000) && !aiOnline(7000));
  assert(aiReadings[2].fiveHour == 100 && aiReadings[2].state == AI_WAIT);
  assert(aiReadings[2].fiveHourLeft() == 0 && aiReadings[2].sevenDayLeft() == 70);
  assert(!parseAiFrame("AI=2,3", 7200) && !aiOnline(7201));
  assert(parseAiFrame("AI=2,-1,8|1,-1,0|0,-1,-1", 8000));
  assert(aiOnline(8000) && aiReadings[0].sevenDay == 8);
}
