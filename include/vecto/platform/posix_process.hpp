#pragma once

// Linux/macOS differences in the fork/exec helpers that run Vecto's worker processes.
#include <fcntl.h>
#include <signal.h>
#include <sys/socket.h>
#include <unistd.h>
#if defined(__linux__)
#include <sys/prctl.h>
#endif

namespace vecto::platform {

// In a forked child: asks the kernel to SIGKILL it when the forking thread exits.
// Async-signal-safe. macOS has no equivalent; there the parent's process owner kills
// and reaps the child, so this reports success.
[[nodiscard]] inline bool kill_child_with_parent() noexcept {
#if defined(__linux__)
  return prctl(PR_SET_PDEATHSIG, SIGKILL) == 0;
#else
  return true;
#endif
}

// socketpair(AF_UNIX, SOCK_STREAM) whose descriptors are close-on-exec. Linux sets
// the flag atomically; macOS has no SOCK_CLOEXEC, so it is set right after.
[[nodiscard]] inline int stream_socketpair_cloexec(int descriptors[2]) noexcept {
#if defined(__linux__)
  return socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, descriptors);
#else
  if (socketpair(AF_UNIX, SOCK_STREAM, 0, descriptors) != 0) return -1;
  for (int i = 0; i < 2; ++i) {
    if (fcntl(descriptors[i], F_SETFD, FD_CLOEXEC) != 0) {
      close(descriptors[0]);
      close(descriptors[1]);
      return -1;
    }
  }
  return 0;
#endif
}

}  // namespace vecto::platform
