// BCM2837 PWM 블록과 PWM 클럭을 전원 투입 값으로 되돌린다(imom CHG-061 절차).
// 32비트 단위로만 접근한다. GPIO 와 다른 클럭은 건드리지 않는다. root 로 /dev/mem 사용.
// --mem FILE 은 mock 시험용(오프셋은 주변장치 base 기준).
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <cstdint>
#include <cstdio>
#include <cstring>

namespace {
const off_t kPeriBase = 0x3F000000;  // Pi 2/3 전용
const off_t kPwm = 0x20C000, kClock = 0x101000;
const uint32_t kPass = 0x5A000000, kEnab = 1u << 4, kKill = 1u << 5, kBusy = 1u << 7;

volatile uint32_t *Map(int fd, off_t offset) {
  void *p = mmap(nullptr, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, offset);
  return p == MAP_FAILED ? nullptr : static_cast<volatile uint32_t *>(p);
}
}  // namespace

int main(int argc, char **argv) {
  const bool mock = argc == 3 && strcmp(argv[1], "--mem") == 0;
  if (argc != 1 && !mock) return 2;
  if (!mock) {
    char model[128] = {0};
    FILE *f = fopen("/proc/device-tree/model", "r");
    if (!f || !fgets(model, sizeof model, f) || !strstr(model, "Raspberry Pi 3")) {
      fprintf(stderr, "unsupported board\n");
      return 2;
    }
    fclose(f);
  }
  const int fd = open(mock ? argv[2] : "/dev/mem", O_RDWR | O_SYNC);
  if (fd < 0) { perror("open"); return 1; }
  const off_t base = mock ? 0 : kPeriBase;
  volatile uint32_t *pwm = Map(fd, base + kPwm);
  volatile uint32_t *cm = Map(fd, base + kClock);
  if (!pwm || !cm) { perror("mmap"); return 1; }

  pwm[0] = 0;        // CTL: 채널 정지
  pwm[2] = 0;        // DMAC: DMA 요청 해제
  pwm[0] = 1u << 6;  // CTL.CLRF1: FIFO 비움
  usleep(10);
  pwm[1] = 0x1FC;    // STA: 오류 비트 지움(1 을 써서 해제)
  pwm[0] = 0;
  pwm[4] = 0x20;     // RNG1
  const int ctl = 0xA0 / 4;
  cm[ctl] = kPass | ((cm[ctl] & ~kEnab) & 0x00FFFFFF) | kKill;
  usleep(100);
  cm[ctl] = kPass;   // 클럭 끔
  if (!mock && (cm[ctl] & kBusy)) { fprintf(stderr, "PWM clock still busy\n"); return 1; }
  return 0;
}
