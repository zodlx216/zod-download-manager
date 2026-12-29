//! Shared bandwidth limiter with instant wakeup on rate changes.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Condvar, Mutex};
use std::time::{Duration, Instant};

struct State {
    rate: u64, // bytes per second (0 = unlimited)
    next: Option<Instant>,
    gen: u64,
}

pub struct Limiter {
    inner: Mutex<State>,
    cv: Condvar,
}

impl Limiter {
    pub fn new(bytes_per_sec: u64) -> Self {
        Self {
            inner: Mutex::new(State {
                rate: bytes_per_sec,
                next: None,
                gen: 0,
            }),
            cv: Condvar::new(),
        }
    }

    #[allow(dead_code)]
    pub fn set(&self, bytes_per_sec: u64) {
        let mut st = self.inner.lock().unwrap();
        st.rate = bytes_per_sec;
        st.next = None;
        st.gen = st.gen.wrapping_add(1);
        self.cv.notify_all();
    }

    pub fn chunk_size(&self) -> usize {
        let st = self.inner.lock().unwrap();
        if st.rate > 0 {
            ((st.rate / 10).clamp(1024, 65536)) as usize
        } else {
            65536
        }
    }

    pub fn wait(&self, bytes: usize, cancel: &AtomicBool) {
        let mut st = self.inner.lock().unwrap();
        loop {
            if cancel.load(Ordering::Relaxed) || st.rate == 0 {
                return;
            }
            let now = Instant::now();
            let base = match st.next {
                Some(t) if t > now => t,
                _ => now,
            };
            let ahead = base.saturating_duration_since(now);
            let gen = st.gen;
            if ahead > Duration::from_millis(500) {
                let (guard, _) = self
                    .cv
                    .wait_timeout(st, Duration::from_millis(500))
                    .unwrap();
                st = guard;
                if st.gen != gen {
                    continue;
                }
                continue;
            }
            let need = Duration::from_secs_f64(bytes as f64 / st.rate as f64);
            let target = base + need;
            st.next = Some(target);
            let sleep_dur = target.saturating_duration_since(Instant::now());
            if sleep_dur.is_zero() {
                return;
            }
            let _ = self.cv.wait_timeout(st, sleep_dur).unwrap();
            return;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;
    use std::thread;

    #[test]
    fn test_immediate_wakeup_on_unlimited() {
        let lim = Arc::new(Limiter::new(1024));
        let cancel = Arc::new(AtomicBool::new(false));
        let lim_c = lim.clone();
        let cancel_c = cancel.clone();
        let start = Instant::now();
        let handle = thread::spawn(move || {
            lim_c.wait(10 * 1024, &cancel_c);
        });
        thread::sleep(Duration::from_millis(50));
        lim.set(0);
        handle.join().unwrap();
        assert!(start.elapsed() < Duration::from_millis(500));
    }
}
