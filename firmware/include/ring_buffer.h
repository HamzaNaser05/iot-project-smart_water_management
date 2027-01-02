// Fixed-size FIFO that overwrites the oldest entry when full.
// Used to keep telemetry/alerts while the broker is unreachable (no heap allocation).
#pragma once
#include <stddef.h>

template <typename T, size_t N>
class RingBuffer {
 public:
  // Returns false if an old entry had to be dropped to make room.
  bool push(const T &item) {
    bool dropped = full();
    buf_[head_] = item;
    head_ = (head_ + 1) % N;
    if (dropped) {
      tail_ = (tail_ + 1) % N;
      dropped_++;
    } else {
      count_++;
    }
    return !dropped;
  }

  bool peek(T &out) const {
    if (empty()) return false;
    out = buf_[tail_];
    return true;
  }

  void pop() {
    if (empty()) return;
    tail_ = (tail_ + 1) % N;
    count_--;
  }

  bool empty() const { return count_ == 0; }
  bool full() const { return count_ == N; }
  size_t size() const { return count_; }
  size_t droppedTotal() const { return dropped_; }

 private:
  T buf_[N];
  size_t head_ = 0, tail_ = 0, count_ = 0, dropped_ = 0;
};
