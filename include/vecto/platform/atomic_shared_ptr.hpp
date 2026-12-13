#pragma once

#include <atomic>
#include <memory>
#include <mutex>
#include <utility>

namespace vecto::platform {

#if defined(__cpp_lib_atomic_shared_ptr)
template <class T>
using atomic_shared_ptr = std::atomic<std::shared_ptr<T>>;
#else
// libc++ (macOS) lacks std::atomic<std::shared_ptr<T>> (P0718). The same operations,
// guarded by a mutex: the pointer is only swapped, never dereferenced, under the lock.
template <class T>
class atomic_shared_ptr {
 public:
  atomic_shared_ptr() noexcept = default;
  atomic_shared_ptr(std::shared_ptr<T> value) noexcept : value_(std::move(value)) {}
  atomic_shared_ptr(const atomic_shared_ptr&) = delete;
  atomic_shared_ptr& operator=(const atomic_shared_ptr&) = delete;

  [[nodiscard]] std::shared_ptr<T> load(std::memory_order = std::memory_order_seq_cst) const noexcept {
    std::lock_guard lock(mutex_);
    return value_;
  }
  void store(std::shared_ptr<T> value, std::memory_order = std::memory_order_seq_cst) noexcept {
    std::shared_ptr<T> previous;  // Released outside the lock.
    std::lock_guard lock(mutex_);
    previous = std::exchange(value_, std::move(value));
  }
  std::shared_ptr<T> exchange(std::shared_ptr<T> value, std::memory_order = std::memory_order_seq_cst) noexcept {
    std::lock_guard lock(mutex_);
    return std::exchange(value_, std::move(value));
  }
  bool compare_exchange_strong(std::shared_ptr<T>& expected, std::shared_ptr<T> desired,
                               std::memory_order = std::memory_order_seq_cst) noexcept {
    std::shared_ptr<T> previous;
    std::lock_guard lock(mutex_);
    if (value_.get() == expected.get() && !value_.owner_before(expected) && !expected.owner_before(value_)) {
      previous = std::exchange(value_, std::move(desired));
      return true;
    }
    expected = value_;
    return false;
  }
  operator std::shared_ptr<T>() const noexcept { return load(); }

 private:
  mutable std::mutex mutex_;
  std::shared_ptr<T> value_;
};
#endif

}  // namespace vecto::platform
