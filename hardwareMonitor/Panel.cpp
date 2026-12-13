#include "Panel.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

namespace panel {
static const char *const parts[] = {"CPU", "GPU", "RAM"};
static const char *const services[] = {"CODEX", "GEMINI", "CLAUDE"};
static const char *const states[] = {"NO DATA", "IDLE", "WORK", "WAIT", "DONE", "ERROR", "STOP"};

// Compact seven-pixel capitals. Each column runs from the low bit down.
static const uint8_t glyphs[][5] = {
  {126,9,9,9,126}, {127,73,73,73,54}, {62,65,65,65,34}, {127,65,65,65,62},
  {127,73,73,73,65}, {127,9,9,9,1}, {62,65,73,73,122}, {127,8,8,8,127},
  {65,65,127,65,65}, {32,64,64,64,63}, {127,8,20,34,65}, {127,64,64,64,64},
  {127,2,12,2,127}, {127,4,8,16,127}, {62,65,65,65,62}, {127,9,9,9,6},
  {62,65,81,33,94}, {127,9,25,41,70}, {70,73,73,73,49}, {1,1,127,1,1},
  {63,64,64,64,63}, {31,32,64,32,31}, {63,64,56,64,63}, {99,20,8,20,99},
  {3,4,120,4,3}, {97,81,73,69,67},
  {62,65,65,65,62}, {0,66,127,64,0}, {98,81,73,73,70}, {34,65,73,73,54},
  {24,20,18,127,16}, {39,69,69,69,57}, {62,73,73,73,50}, {1,1,113,9,7},
  {54,73,73,73,54}, {38,73,73,73,62}, {99,19,8,100,99}, {8,8,8,8,8},
  {0,6,9,9,6}, {0,0,0,0,0}
};

void History::add(int value)
{
  if (count == 60) memmove(samples, samples + 1, 59);
  else ++count;
  samples[count - 1] = value;
}

int History::peak() const
{
  int v = 0;
  for (int i = 0; i < count; ++i) if (samples[i] > v) v = samples[i];
  return v;
}

Screen::Screen(uint8_t *buffer) : buf(buffer) { memset(buf, 0, bytes); }

void Screen::dot(int x, int y, bool on)
{
  if ((unsigned)x >= 128 || (unsigned)y >= 64) return;
  uint8_t &v = buf[x + 128 * (y >> 3)];
  uint8_t mask = 1 << (y & 7);
  if (on) v |= mask;
  else v &= ~mask;
}

void Screen::box(int x, int y, int w, int h, bool on)
{
  for (int u = x; u < x + w; ++u)
    for (int v = y; v < y + h; ++v) dot(u, v, on);
}

void Screen::line(int x, int y, int u, int v, bool on)
{
  int dx = abs(u - x), sx = x < u ? 1 : -1;
  int dy = -abs(v - y), sy = y < v ? 1 : -1;
  int e = dx + dy;
  while (true)
  {
    dot(x, y, on);
    if (x == u && y == v) break;
    int e2 = 2 * e;
    if (e2 >= dy) { e += dy; x += sx; }
    if (e2 <= dx) { e += dx; y += sy; }
  }
}

void Screen::text(int x, int y, const char *s, bool bold, bool on)
{
  for (; *s; ++s)
  {
    const char c = *s;
    int i = c >= 'A' && c <= 'Z' ? c - 'A' :
            c >= '0' && c <= '9' ? 26 + c - '0' :
            c == '%' ? 36 : c == '-' ? 37 : c == '*' ? 38 : 39;
    for (int u = 0; u < 5; ++u)
      for (int v = 0; v < 7; ++v)
        if (glyphs[i][u] & (1 << v)) box(x + u, y + v, bold ? 2 : 1, 1, on);
    x += bold ? 8 : 6;
  }
}

// Large numerals on a 22 x 32 grid. Chamfered corners and a slight forward lean.
static bool digit(int n, int x, int y)
{
  const int edge = x < 11 ? x : 21 - x;
  const int end = y < 16 ? y : 31 - y;
  const bool top = y < 5, bottom = y >= 27, mid = y >= 13 && y <= 17;
  const bool left = x < 6, right = x >= 16;
  if (n == 1) return (x >= 7 && x <= 12) || (y < 10 && x < 7 && x+y >= 7 && x+y < 14);
  if (n == 4) return (x >= 13 && x <= 18) || (y >= 18 && y <= 22) ||
                     (y < 18 && x*3 + y*2 >= 36 && x*3 + y*2 < 55);
  if (n == 7) return top || (x*2 + y >= 36 && x*2 + y < 49);
  if (n == 2 || n == 5)
  {
    const bool two = n == 2;
    if (top || bottom) return edge + end >= 4 || (two ? bottom && right : top && right);
    if (mid) return edge + (y < 16 ? y-13 : 17-y) >= 2 || ((y < 16) == two ? right : left);
    if (y < 13) return two ? right || (left && y < 9) : left;
    return two ? left : right || (left && y >= 23);
  }
  if (edge + end < 5) return false;
  if (top || bottom) return true;
  if (n == 0) return left || right || edge + end <= 11;
  if (n == 3) return (mid && x >= 6 && x < 19 + abs(15-y)) ||
                     (right && x < 19 + abs(15-y)) || (left && end < 9);
  if (mid)
  {
    if (n == 6 && left) return true;
    if (n == 9 && right) return true;
    return edge + abs(15-y) >= 2;
  }
  if (n == 6 && y < 13 && right) return y < 8;
  if (n == 9 && y > 17 && left) return y > 23;
  return left || right;
}

void Screen::value(int center, int y, int h, int n, bool temperature)
{
  char str[8];
  if (n < 0) strcpy(str, "--");
  else snprintf(str, sizeof(str), "%d", n);
  const int suffix = temperature ? 20 : 15;
  int w = suffix + 4 + h / 8;
  for (const char *p = str; *p; ++p) w += (*p == '1' ? 13 : 22) * h / 32 + 3;
  int x = center - w / 2;
  for (const char *p = str; *p; ++p)
  {
    int width = (*p == '1' ? 13 : 22) * h / 32;
    for (int v = 0; v < h; ++v)
      for (int u = 0; u < width; ++u)
        if (*p == '-' ? abs(v - h/2) <= 2 : digit(*p-'0', u*32/h, v*32/h))
          dot(x + u + (h-1-v)/8, y+v);
    x += width + 3;
  }
  x += 3;
  y += h - 16;
  if (temperature)
  {
    box(x, y, 6, 6); box(x+2, y+2, 2, 2, false);
    box(x+8, y+2, 3, 12); box(x+10, y, 10, 3); box(x+10, y+13, 10, 3);
  }
  else
  {
    box(x, y, 6, 6); box(x+2, y+2, 2, 2, false);
    box(x+9, y+10, 6, 6); box(x+11, y+12, 2, 2, false);
    for (int k = 0; k < 3; ++k) line(x+k, y+15, x+12+k, y);
  }
}

void Screen::gauge(int x, int y, int width, int percent)
{
  const int filled = (percent * width + 50) / 100;
  for (int i = 0; i < width; ++i)
  {
    if (i % 5 == 4) continue;
    if (i < filled) box(x+i, y, 1, 8);
    else if (i % 5 == 1) box(x+i, y+((i/5)%5 ? 5 : 3), 1, (i/5)%5 ? 3 : 5);
  }
}

void Screen::symbol(int id)
{
  if (id == 0)
  {
    for (int k = 0; k < 3; ++k)
    {
      line(2+k,2,7+k,7);
      line(7+k,7,2+k,12);
    }
    box(9,11,7,2);
  }
  else if (id == 1)
  {
    const int widths[] = {7,4,3,2,1,1,0,0};
    for (int i = -7; i <= 7; ++i)
    {
      int half = widths[abs(i)];
      box(9-half,7+i,half*2+1,1);
    }
  }
  else
  {
    const int ray[][2] = {{7,0},{6,4},{4,6},{0,7},{-4,6},{-6,4}};
    for (auto &r : ray)
      for (int d = 0; d <= 1; ++d)
      {
        const int x = 8 + (abs(r[1]) >= 4 ? d : 0), y = 7 + (abs(r[1]) < 4 ? d : 0);
        line(x-r[0], y-r[1], x+r[0], y+r[1]);
      }
  }
}

void Screen::ai(int id, const AiReading &r, unsigned phase)
{
  symbol(id);
  text(21,4,services[id],true);
  const char *state = states[r.state];
  const int sx = 127 - int(strlen(state)) * 6;
  const bool alert = r.state == AI_WAIT || r.state == AI_ERROR;
  if (alert) box(sx-5,1,132-sx,13);
  text(sx,4,state,false,!alert);
  if (r.state == AI_RUN)
  {
    static const int bars[] = {1,2,4,2,1,3,5,2,1,1,2,3};
    for (int k = 0; k < 5; ++k)
    {
      int h = bars[(phase+2*k)%12];
      box(sx-19+3*k,8-h,2,2*h-1);
    }
  }
  else if (r.state == AI_DONE)
  {
    line(sx-13,7,sx-10,10);
    line(sx-10,10,sx-4,4);
  }
  else if (r.state == AI_IDLE)
  {
    box(sx-10,5,5,5); box(sx-9,6,3,3,false);
  }

  const int fiveHour = r.fiveHourLeft(), sevenDay = r.sevenDayLeft();
  const bool shortTerm = fiveHour >= 0;
  const int remaining = shortTerm ? fiveHour : sevenDay;
  if (remaining < 0)
  {
    const unsigned frame = phase % idleFrames;
    if (id == 0) terminal(frame, r.state == AI_RUN);
    else if (id == 1) constellation(frame);
    else reader(frame);
    return;
  }

  const int height = remaining == 100 ? 29 : 32;
  value(42,19+(32-height)/2,height,remaining);
  for (int i = 20; i <= 49; i += 3) dot(83,i);
  const bool both = shortTerm && sevenDay >= 0;
  const int top = both ? 17 : 22;
  box(93,top,29,11);
  text(100,top+2,shortTerm ? "5H" : "7D",true,false);
  text(96,both ? 31 : 39,"LEFT");
  if (both)
  {
    char small[8];
    snprintf(small,sizeof(small),"7D %d%%",sevenDay);
    text(107-3*int(strlen(small)),43,small);
  }
  gauge(2,55,125,remaining);
}

void Screen::label(int id, const char *info)
{
  box(2,1,32,13);
  text(7,4,parts[id],true,false);
  int right = 127 - int(strlen(info))*6;
  text(right,4,info);
  for (int x = 39; x < right-7; x += 5) line(x,10,x+3,4);
}

void Screen::trend(int id, int load, int temp, const History &history, bool held)
{
  char info[16];
  if (id == 2) snprintf(info,sizeof(info),"PK %d%%",history.peak());
  else if (temp < 0) strcpy(info,"--*C");
  else snprintf(info,sizeof(info),"%s%d*C",held ? "HOLD " : "",temp);
  label(id,info);
  value(64,17,25,load);
  for (int x = 3; x < 126; x += 5) dot(x,62);
  int prev = 0;
  for (int i = 0; i < history.count; ++i)
  {
    const int x = 123 - 2*(history.count-1-i);
    const int y = 60 - (history.samples[i]*15 + 50)/100;
    if (i) line(x-2, prev, x, y);
    for (int j = y+3+(i%2); j <= 61; j += 3) dot(x,j);
    if (i == history.count-1) box(x-1,y-1,4,4);
    prev = y;
  }
}

void Screen::large(int id, int n, bool held)
{
  label(id,id==2 ? "MEMORY" : held ? "HOLD" : n < 0 ? "NO DATA" : "TEMP");
  value(64,21,n>=100 ? 32 : 38,n,id!=2);
}

void Screen::usage(const int load[3])
{
  for (int i = 0; i < 3; ++i)
  {
    int y = 7 + 21*i;
    text(2,y,parts[i],true);
    gauge(31,y-1,65,load[i]);
    char pct[8];
    snprintf(pct,sizeof(pct),"%d%%",load[i]);
    text(127-int(strlen(pct))*6,y,pct);
  }
}

// Stable pixel texture across all three displays.
static unsigned noise(unsigned n)
{
  n = (n ^ (n >> 16)) * 0x45d9f3bu;
  return n ^ (n >> 16);
}

void Screen::skyline(int start, unsigned phase)
{
  // One landscape across the three panels. The two ridges frame the setting sun.
  static const uint8_t far[] =  {39,32,40,36,44,31,22,37,32,39,35,42,48,44,34,39,28,33,24,37,42,32,40,34,43};
  static const uint8_t near[] = {46,51,49,54,48,43,47,52,45,51,55,61,67,62,54,52,47,53,46,41,47,51,45,49,44};
  for (int x = 0; x < 128; ++x)
  {
    const int u = start + x;
    const unsigned r = noise(139*u+3);
    const int dx = u - 192;
    if (r%7 == 0 && abs(dx) > 18)
    {
      const int y = 3 + (r>>8)%23;
      dot(x,y);
      if (r%35 == 0 && (phase+(r>>9))%4 < 2)
      {
        box(x-1,y,3,1);
        box(x,y-1,1,3);
      }
    }

    if (abs(dx) <= 16)
      for (int y = 15; y <= 46; ++y)
        if (dx*dx + (y-31)*(y-31) <= 256 && (y < 32 || y%3))
          dot(x,y);

    auto height = [u](const uint8_t *ridge) {
      return (ridge[u/16]*(16-u%16) + ridge[u/16+1]*(u%16))/16;
    };
    const int peak = height(far) + int((r>>8)%3) - 1;
    const int shore = height(near) + int(r%3) - 1;
    // Snow on the sunward faces, then the dark silhouette of the nearer ridge.
    const bool lit = (far[u/16+1]-far[u/16])*dx < 0;
    for (int y = peak-1; y <= 47; ++y)
    {
      const int d = y - peak;
      dot(x,y,d == 0 || (d > 0 && ((lit && d < 4 && (u+y)%3) || (u+2*y)%5 == 0)));
    }
    for (int y = 48; y < 64; y += 2)
    {
      const int ripple = int(noise(y+phase/2)%7)-3;
      if ((abs(dx+ripple) < 12-(y-48)/2 && (u+y+phase)%11 > 1) ||
          (noise((u/5)+y)%9 == 0 && u%5 < 4)) dot(x,y);
    }
    box(x,shore-1,1,65-shore,false);
    dot(x,shore);
    if (u%9 == 0) dot(x,shore+3);
  }
}

void Screen::clockFace(int minute)
{
  const bool synced = minute >= 0 && minute < 1440;
  const int digits[] = {minute/600, minute/60%10, minute/10%6, minute%10};
  box(4,3,66,20,false);
  for (int i = 0; i < 4; ++i)
  {
    const int x = 9 + i*13 + (i >= 2 ? 6 : 0);
    const auto &glyph = glyphs[synced ? 26+digits[i] : 37];
    for (int col = 0; col < 5; ++col)
      for (int row = 0; row < 7; ++row)
        if (glyph[col] & (1<<row)) box(x+2*col,6+2*row,2,2);
  }
  box(36,9,2,2);
  box(36,15,2,2);
}

// A six-second loop shared with the management page. Keep y=0..15 for status.
static int wave(int frame)
{
  static const int8_t quarter[] = {0,13,26,38,50,61,71,79,87,92,97,99,100};
  int t = frame % 48;
  const int i = t % 24;
  return (t < 24 ? 1 : -1) * quarter[i <= 12 ? i : 24-i];
}

void Screen::terminal(unsigned phase, bool working)
{
  const int t = int(phase);
  const bool typing = working || (t>=27 && t<41);
  const bool blink = !typing || t==35;
  const int y = (typing ? 24 : 26) + wave(2*t)/80;

  // A prompt in a speech bubble, including a blinking block cursor.
  box(6,24,26,14); box(8,22,22,18);
  for (int i=0; i<6; ++i) box(22+i,40+i,7-i,1);
  for (int i=0; i<3; ++i)
  {
    line(11+i,26,16+i,31,false);
    line(16+i,31,11+i,36,false);
  }
  if (t%8<5) box(20,35,7,2,false);

  // The antenna tilts as the terminal nods off.
  const int tip=64 + (typing ? wave(4*t)/50 : -5+wave(2*t)/60);
  line(63,y,tip-1,y-5); line(64,y,tip,y-5);
  box(tip-2,y-7,5,5); box(tip-3,y-6,7,3);
  dot(tip,y-5,false);

  // White case around a dark LED face.
  box(44,y,41,25); box(41,y+2,47,21); box(40,y+4,49,17);
  box(47,y+3,35,19,false); box(44,y+5,41,15,false);
  for (int s=-1; s<=1; s+=2)
  {
    const int eye=64+10*s, ear=64+28*s;
    box(ear-2,y+7,5,11); box(ear-1,y+5,3,15);
    if (blink)
    {
      box(eye-3,y+12,7,2);
      box(eye-4,y+11,2,2); box(eye+3,y+11,2,2);
    }
    else
    {
      box(eye-2,y+7,5,8);
      box(eye-1,y+6,3,10);
      box(eye-1,y+8,2,2,false);
    }
    for (int j=0; j<3; ++j)
      line(64+s*(12+2*j),y+16,64+s*(11+2*j),y+18);
  }
  box(62,y+16,5,1); box(61,y+14,1,2); box(67,y+14,1,2);

  // Keyboard and little mitts. A few taps before going back to sleep.
  box(54,y+25,21,29-y);
  box(32,55,65,7); box(30,58,69,3);
  for (int i=35; i<96; i+=5) box(i,57,3,2,false);
  for (int hand=0; hand<2; ++hand)
  {
    const int x=42+31*hand;
    const int v=typing && (t+hand*2)%4<2 ? 49 : 52;
    box(x-1,v-1,15,8,false);
    box(x,v+2,13,4); box(x+2,v,9,7);
    box(x+4,v+5,1,2,false); box(x+8,v+5,1,2,false);
  }
  box(9,60,18,1); box(102,60,17,1);
  if (!typing)
    for (int i=0; i<2; ++i)
    {
      const int x=98+10*i, a=32-8*i-(t%12)/3, w=4+i*2;
      box(x,a,w+1,1); line(x+w,a,x,a+w); box(x,a+w,w+1,1);
    }
  else
  {
    line(100,29,107,22); line(102,33,113,31);
    line(96,26,98,20);
  }
}

// Concave four-point star in the same style as the Gemini header.
void Screen::sparkle(int x, int y, int radius)
{
  for (int dy=-radius; dy<=radius; ++dy)
  {
    const int d = radius - abs(dy);
    const int span = d*d / (radius + 2*abs(dy));
    box(x-span,y+dy,2*span+1,1);
  }
}

void Screen::constellation(unsigned phase)
{
  const int t = int(phase);
  static const uint8_t stars[][2] = {
    {6,36},{13,21},{23,30},{36,20},{44,31},{48,56},{14,57},
    {86,59},{93,49},{108,46},{118,24},{120,54},{98,19},{76,20},{7,49}
  };
  int n=0;
  for (auto &s : stars)
  {
    const int pulse = (t + 7*n++)%24;
    if (pulse < 5) sparkle(s[0],s[1],3-abs(2-pulse));
    else dot(s[0],s[1]);
  }
  // The comet passes behind the twin stars, then in front of them.
  auto ox = [](int i) {return 64 + 43*wave(i+12)/100;};
  auto oy = [](int i) {return 43 + (13*wave(i)-7*wave(i+12))/100;};
  for (int layer=0; layer<2; ++layer)
  {
    const int from = layer ? 0 : 24;
    for (int i=from; i<from+24; ++i)
    {
      const int x = ox(i), y = oy(i), u = ox(i+1), v = oy(i+1);
      if (layer)
      {
        line(x,y-1,u,v-1,false);
        line(x,y+1,u,v+1,false);
        line(x,y,u,v);
      }
      else if (i%2 == 0) line(x,y,u,v);
    }
    for (int k=5; k>=0; --k)
    {
      const int i = (t+48-k)%48;
      if ((i<24) != (layer==1)) continue;
      const int x=ox(i), y=oy(i);
      if (k==0) sparkle(x,y,4);
      else if (k<4) box(x-1,y-1,3,3);
      else dot(x,y-2);
    }
    if (!layer)
    {
      // One ear flops slightly as the rabbit floats around its star.
      const int y=38+wave(t)/50;
      for (int s=-1; s<=1; s+=2)
      {
        const int lean=s<0 ? 5+wave(2*t)/55 : 2;
        for (int j=0; j<16; ++j)
        {
          const int x=57+s*(7+lean*(15-j)/15);
          const int v=y-20+j+(s<0 ? 1 : 0);
          const int width=j==0 ? 1 : j==1 ? 2 : 3;
          box(x-width,v,2*width+1,1);
          if (j>=4 && j<=11) box(x-1,v,2,1,false);
        }
      }
      box(49,y-9,17,26); box(45,y-7,25,21);
      box(42,y-4,31,13); box(40,y,35,7);
      box(46,y+12,6,6); box(63,y+12,6,6);
      for (int s=-1; s<=1; s+=2)
      {
        const int eye=57+7*s;
        if (t==7 || t==8 || t==32) box(eye-2,y+2,5,1,false);
        else
        {
          box(eye-2,y-2,4,6,false);
          dot(eye-1,y-1);
        }
        for (int j=0; j<2; ++j)
          line(57+s*(10+2*j),y+4,57+s*(9+2*j),y+5,false);
      }
      box(56,y+3,3,1,false); dot(57,y+4,false);
      dot(55,y+5,false); dot(56,y+5,false); dot(58,y+5,false); dot(59,y+5,false);
      sparkle(90,26-wave(2*t)/60,6-wave(2*t)/50);
    }
  }
  // The larger sparkle rests between the paws, in front of the orbit.
  const int starY=44+wave(t)/50, radius=15+wave(2*t)/65;
  for (int j=-radius; j<=radius; ++j)
  {
    const int d=radius-abs(j);
    const int w=d*d/(radius+2*abs(j));
    box(78-w,starY+j-1,2*w+1,3,false);
  }
  sparkle(78,starY,radius-2);
  box(61,starY+1,10,7,false); box(63,starY,6,9,false);
  box(60,starY+2,10,5); box(63,starY+1,5,7);
  box(85,starY+2,7,4); box(86,starY+1,5,6);
}

void Screen::reader(unsigned phase)
{
  const int t = int(phase);
  const bool sleepy = t>=19 && t<=28;
  const int cx = 64 + wave(t)/60, cy = 34 + wave(2*t)/80 + (sleepy ? 2 : 0);
  // A sunburst peeking over the book, following each line with its eyes.
  static const int8_t rays[][2] = {
    {-23,4},{-21,-4},{-17,-12},{-10,-16},{-2,-17},{7,-17},
    {15,-13},{21,-7},{23,1},{21,9},{-20,12}
  };
  for (auto &ray : rays)
  {
    const int x = cx+ray[0]+(ray[1]<-5 ? wave(2*t)/60 : 0), y=cy+ray[1];
    for (int j=-1; j<=1; ++j)
    {
      const int dx = abs(ray[1])>abs(ray[0]) ? j : 0;
      line(cx+dx,cy+j-dx,x+dx,y+j-dx);
    }
  }
  for (int y=-10; y<=10; ++y)
    for (int x=-13; x<=13; ++x)
      if (x*x*100+y*y*169<=16900) dot(cx+x,cy+y);
  const int gaze = (t%16)/6-1;
  for (int sign=-1; sign<=1; sign+=2)
  {
    const int x = cx + sign*6 + gaze;
    if (sleepy || t==11 || t==37)
    {
      box(x-2,cy+1,5,1,false);
      dot(x-3,cy,false); dot(x+3,cy,false);
    }
    else
    {
      box(x-2,cy-3,4,6,false);
      dot(x-1,cy-2);
    }
    box(cx+sign*10-1,cy+3,3,1,false);
  }
  if (sleepy) box(cx-1,cy+3,3,2,false);
  else
  {
    box(cx-2,cy+4,5,1,false);
    dot(cx-3,cy+3,false); dot(cx+3,cy+3,false);
  }

  // Mirrored quotation marks and the two stacks of pages.
  for (int sign=-1; sign<=1; sign+=2)
  {
    for (int j=0; j<2; ++j)
    {
      const int x=62+sign*(43+6*j), y=29+sign*wave(t)/50;
      box(x,y,4,4);
      line(x+1,y+1,x+1-sign*2,y+1+sign*5);
      line(x+2,y+1,x+2-sign*2,y+1+sign*5);
    }
    for (int u=0; u<31; ++u)
    {
      const int x=64+sign*u;
      const int y=47-(u<14 ? u/3 : 4);
      box(x,y-2,1,18,false);
      box(x,y,1,2); dot(x,y+11); dot(x,y+14);
      if (u>4 && u<26)
      {
        if (u!=15) dot(x,y+5);
        if (u<21) dot(x,y+8);
      }
      if (u==0 || u==30) box(x,y,1,12);
    }
    box(sign<0 ? 31 : 95,48,3,10);
    box(sign<0 ? 12 : 99,58,18,1);
    const int paw=64+sign*30;
    box(paw-5,43,11,9,false);
    box(paw-4,45,9,5); box(paw-2,44,5,7);
    dot(paw-1,50,false); dot(paw+1,50,false);
  }
  // Lift the right leaf and fold it over the spine once per cycle.
  if (t>=34 && t<=46)
  {
    const int a=(t-34)*2;
    const int w=27*wave(a+12)/100;
    const int lift=4+10*wave(a)/100;
    if (!w) box(64,47-lift,1,lift+11);
    for (int i=0; i<=abs(w); ++i)
    {
      const int x=64+(w<0 ? -i : i), y=47-lift*i/(abs(w) ? abs(w) : 1);
      box(x,y-1,1,14,false);
      box(x,y,1,11);
      if (i>3 && i<abs(w)-3 && i!=12) {dot(x,y+4,false);dot(x,y+7,false);}
    }
  }
}

void Screen::landscape(int id, unsigned phase, int minute, FeedState state)
{
  skyline(128*id,phase);
  if (id == 0) clockFace(minute);
  if (id == 2)
  {
    const char *label = state == FeedState::AiOffline ? "AI OFFLINE" :
                        state == FeedState::HardwareOffline ? "HW OFFLINE" : "PC OFFLINE";
    box(46,3,81,17,false);
    box(49,5,76,13);
    text(57,8,label,false,false);
  }
}

// No account or workstation data is sent to the web UI.
void Screen::example(DisplayMode mode, int id)
{
  const int load[] = {42,87,63}, temps[] = {57,72,63};
  if (mode == DISPLAY_MODE_AI)
  {
    const AiReading sample[] = {{AI_RUN,28,62},{AI_IDLE,-1,46},{AI_OFF,-1,-1}};
    ai(id,sample[id],1);
  }
  else if (mode == DISPLAY_MODE_TREND)
  {
    History hist;
    for (int j = 0; j < 59; ++j)
    {
      int v = id==2 ? 42+j/3 : (j*7+id*21)%37 + (noise(j+72*id)%21) + 5 + (id==1 && j>20 ? 36:0);
      hist.add(v);
    }
    hist.add(load[id]);
    trend(id,load[id],temps[id],hist);
  }
  else if (mode == DISPLAY_MODE_DASHBOARD && id==0) usage(load);
  else
  {
    int part = mode == DISPLAY_MODE_SPLIT ? id : id-1;
    large(part,temps[part]);
  }
}
} // namespace panel
