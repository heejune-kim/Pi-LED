// pi-led-daemon: Unix 소켓으로 RGB888 프레임을 받아 출력한다(docs/PROTOCOL.md).
// 기본 빌드는 mock 출력, -DPI_LED_HUB75 는 librgbmatrix 출력.
#include <arpa/inet.h>
#include <fcntl.h>
#include <grp.h>
#include <poll.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#ifdef PI_LED_HUB75
#include "led-matrix.h"
#endif

namespace {

const size_t kHeader = 20;
volatile sig_atomic_t g_stop = 0;
// HW PWM 이 멈추면 SwapOnVSync 가 돌아오지 않는다. 종료해 ExecStopPost 가 원복하게 한다.
void OnHang(int) { _exit(3); }
void OnSignal(int) { g_stop = 1; }

long long NowMs() {
  timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return ts.tv_sec * 1000LL + ts.tv_nsec / 1000000;
}

struct Config {
  std::string socket_path, mock_path, pwm_mode = "managed-hardware", group;
  int width = 64, height = 32, brightness = 10, timeout_ms = 2000;
};

#ifdef PI_LED_HUB75
class Output {
 public:
  bool Open(const Config &c) {
    rgb_matrix::RGBMatrix::Options o;
    o.hardware_mapping = "regular";
    o.rows = c.height;
    o.cols = c.width;
    o.chain_length = 1;
    o.parallel = 1;
    o.brightness = c.brightness;
    o.disable_hardware_pulsing = c.pwm_mode == "software";
    rgb_matrix::RuntimeOptions r;
    r.drop_privileges = 1;
    matrix_ = rgb_matrix::RGBMatrix::CreateFromOptions(o, r);
    if (!matrix_) return false;
    back_ = matrix_->CreateFrameCanvas();
    return true;
  }
  void Present(const uint8_t *rgb, int w, int h) {
    for (int y = 0; y < h; ++y)
      for (int x = 0; x < w; ++x) {
        const uint8_t *p = rgb + (y * w + x) * 3;
        back_->SetPixel(x, y, p[0], p[1], p[2]);
      }
    back_ = matrix_->SwapOnVSync(back_);
  }
  void Close() {
    if (matrix_) matrix_->Clear();
    delete matrix_;
    matrix_ = nullptr;
  }

 private:
  rgb_matrix::RGBMatrix *matrix_ = nullptr;
  rgb_matrix::FrameCanvas *back_ = nullptr;
};
#else
class Output {
 public:
  bool Open(const Config &c) { path_ = c.mock_path; return !path_.empty(); }
  void Present(const uint8_t *rgb, int w, int h) {
    const std::string tmp = path_ + ".tmp";
    FILE *f = fopen(tmp.c_str(), "wb");
    if (!f) return;
    const size_t n = static_cast<size_t>(w) * h * 3;
    const bool ok = fwrite(rgb, 1, n, f) == n;
    if (fclose(f) == 0 && ok) rename(tmp.c_str(), path_.c_str());
  }
  void Close() {}

 private:
  std::string path_;
};
#endif

// 0: 더 필요, 1: 프레임 하나를 latest 에 복사, -1: 규약 위반
int Parse(std::vector<uint8_t> &in, const Config &c, std::vector<uint8_t> &latest,
          unsigned long *received) {
  const size_t payload = latest.size();
  size_t used = 0;
  int result = 0;
  while (in.size() - used >= kHeader) {
    const uint8_t *h = in.data() + used;
    uint16_t width, height;
    uint32_t length;
    memcpy(&width, h + 8, 2);
    memcpy(&height, h + 10, 2);
    memcpy(&length, h + 16, 4);
    if (memcmp(h, "PLED", 4) != 0 || h[4] != 1 || h[5] != 0 || ntohs(width) != c.width ||
        ntohs(height) != c.height || ntohl(length) != payload)
      return -1;
    if (in.size() - used < kHeader + payload) break;
    memcpy(latest.data(), h + kHeader, payload);  // 최신 프레임만 남긴다
    used += kHeader + payload;
    ++*received;
    result = 1;
  }
  in.erase(in.begin(), in.begin() + used);
  return result;
}

int Listen(const Config &c) {
  sockaddr_un addr;
  memset(&addr, 0, sizeof addr);
  addr.sun_family = AF_UNIX;
  if (c.socket_path.size() >= sizeof addr.sun_path) return -1;
  memcpy(addr.sun_path, c.socket_path.c_str(), c.socket_path.size());
  // 잠금을 먼저 잡아 출력 프로세스를 하나로 제한한다.
  const std::string lock = c.socket_path + ".lock";
  const int lock_fd = open(lock.c_str(), O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
  if (lock_fd < 0 || flock(lock_fd, LOCK_EX | LOCK_NB) != 0) {
    fprintf(stderr, "another daemon holds %s\n", lock.c_str());
    return -1;
  }
  struct stat st;
  if (lstat(c.socket_path.c_str(), &st) == 0) {
    if (!S_ISSOCK(st.st_mode)) return -1;
    unlink(c.socket_path.c_str());
  }
  const int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
  const mode_t old = umask(0177);
  const bool bound = fd >= 0 && bind(fd, reinterpret_cast<sockaddr *>(&addr), sizeof addr) == 0;
  umask(old);
  if (!bound) return -1;
  if (!c.group.empty()) {
    const group *g = getgrnam(c.group.c_str());
    if (!g || chown(c.socket_path.c_str(), static_cast<uid_t>(-1), g->gr_gid) != 0 ||
        chmod(c.socket_path.c_str(), 0660) != 0)
      return -1;
  }
  return listen(fd, 1) == 0 ? fd : -1;
}

bool ParseArgs(int argc, char **argv, Config *c) {
  for (int i = 1; i + 1 < argc; i += 2) {
    const std::string k = argv[i], v = argv[i + 1];
    if (k == "--socket") c->socket_path = v;
    else if (k == "--mock") c->mock_path = v;
    else if (k == "--group") c->group = v;
    else if (k == "--pwm-mode") c->pwm_mode = v;
    else if (k == "--width") c->width = atoi(v.c_str());
    else if (k == "--height") c->height = atoi(v.c_str());
    else if (k == "--brightness") c->brightness = atoi(v.c_str());
    else if (k == "--timeout-ms") c->timeout_ms = atoi(v.c_str());
    else return false;
  }
  // managed-hardware 의 모듈 준비/원복은 pi_led.system.audio_pwm 이 맡는다. 데몬은 모듈을 바꾸지 않는다.
  return argc % 2 == 1 && !c->socket_path.empty() && c->width >= 16 && c->width <= 256 &&
         c->height >= 16 && c->height <= 128 && c->brightness >= 1 && c->brightness <= 100 &&
         c->timeout_ms >= 100 && (c->pwm_mode == "software" || c->pwm_mode == "hardware" ||
          c->pwm_mode == "managed-hardware");
}

}  // namespace

int main(int argc, char **argv) {
  Config c;
  if (!ParseArgs(argc, argv, &c)) {
    fprintf(stderr,
            "usage: pi-led-daemon --socket PATH [--mock FILE] [--group NAME] [--width N]\n"
            "  [--height N] [--brightness 1..100] [--timeout-ms N] [--pwm-mode managed-hardware|hardware|software]\n");
    return 2;
  }
  struct sigaction sa;
  memset(&sa, 0, sizeof sa);
  sa.sa_handler = OnSignal;
  sigaction(SIGINT, &sa, nullptr);
  sigaction(SIGTERM, &sa, nullptr);

  // 소켓은 권한을 낮추기 전에 만든다.
  const int server = Listen(c);
  if (server < 0) {
    perror("listen");
    return 1;
  }
  Output out;
  if (!out.Open(c)) {
    fprintf(stderr, "output init failed\n");
    return 1;
  }

  signal(SIGALRM, OnHang);
  std::vector<uint8_t> in, latest(static_cast<size_t>(c.width) * c.height * 3, 0);
  const std::vector<uint8_t> blank(latest.size(), 0);
  unsigned long received = 0, presented = 0, rejected = 0, timeouts = 0;
  long long last_frame = NowMs(), last_report = last_frame;
  bool lit = false;
  int client = -1;
  alarm(10);  // 초기화 성공 확인: 빈 프레임 두 번이 갱신돼야 한다
  out.Present(blank.data(), c.width, c.height);
  out.Present(blank.data(), c.width, c.height);
  alarm(0);
  fprintf(stderr, "ready %dx%d\n", c.width, c.height);

  while (!g_stop) {
    pollfd fds[2] = {{server, POLLIN, 0}, {client, POLLIN, 0}};
    if (poll(fds, 2, 100) < 0 && errno != EINTR) break;
    bool fresh = false;
    if (client >= 0 && (fds[1].revents & (POLLIN | POLLHUP | POLLERR))) {
      uint8_t chunk[65536];
      bool drop = false;
      // 쌓인 데이터를 읽되 상한을 두어 출력이 굶지 않게 한다.
      for (int i = 0; i < 8 && !drop; ++i) {
        const ssize_t n = recv(client, chunk, sizeof chunk, MSG_DONTWAIT);
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) break;
        if (n <= 0) { drop = true; break; }
        in.insert(in.end(), chunk, chunk + n);
        const int r = Parse(in, c, latest, &received);
        if (r < 0) { drop = true; ++rejected; }
        if (r > 0) fresh = true;
      }
      if (drop) {
        close(client);
        client = -1;
        in.clear();
      }
    }
    if (fds[0].revents & POLLIN) {
      const int next = accept(server, nullptr, nullptr);
      if (next >= 0) {  // 새 렌더러가 이전 연결을 대체한다
        if (client >= 0) close(client);
        client = next;
        in.clear();
      }
    }
    const long long now = NowMs();
    alarm(10);
    if (fresh) {
      out.Present(latest.data(), c.width, c.height);
      ++presented;
      last_frame = now;
      lit = true;
    } else if (lit && now - last_frame >= c.timeout_ms) {
      out.Present(blank.data(), c.width, c.height);
      lit = false;
      ++timeouts;
    }
    alarm(0);
    if (now - last_report >= 60000) {
      fprintf(stderr, "received=%lu presented=%lu rejected=%lu timeouts=%lu\n", received,
              presented, rejected, timeouts);
      last_report = now;
    }
  }

  alarm(5);
  out.Present(blank.data(), c.width, c.height);
  out.Close();
  alarm(0);
  fprintf(stderr, "stopped received=%lu presented=%lu rejected=%lu timeouts=%lu\n", received,
          presented, rejected, timeouts);
  unlink(c.socket_path.c_str());  // 권한을 낮춘 뒤에는 실패할 수 있고 다음 시작 때 정리한다
  return 0;
}
