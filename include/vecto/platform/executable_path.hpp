#pragma once

#include <filesystem>
#include <system_error>

#if defined(__APPLE__)
#include <mach-o/dyld.h>
#include <cstdint>
#include <string>
#endif

namespace vecto::platform {

// The running executable on Linux and macOS, or an empty path (with `error` set) when
// it cannot be determined. Helper executables and runtime files sit beside it.
// Linux reads /proc/self/exe; macOS asks dyld and resolves symlinks.
[[nodiscard]] inline std::filesystem::path current_executable(std::error_code& error) {
#if defined(__APPLE__)
  std::uint32_t size{};
  _NSGetExecutablePath(nullptr, &size);
  std::string path(size, '\0');
  if (_NSGetExecutablePath(path.data(), &size) != 0) {
    error = std::make_error_code(std::errc::no_such_file_or_directory);
    return {};
  }
  path.resize(path.find('\0'));
  return std::filesystem::canonical(path, error);
#else
  return std::filesystem::read_symlink("/proc/self/exe", error);
#endif
}

// As above, throwing std::filesystem::filesystem_error on failure.
[[nodiscard]] inline std::filesystem::path current_executable() {
  std::error_code error;
  auto path = current_executable(error);
  if (error) throw std::filesystem::filesystem_error("Cannot locate the Vecto executable", error);
  return path;
}

}  // namespace vecto::platform
