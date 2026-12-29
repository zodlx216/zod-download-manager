//! Byte-range segment planner and validator.

pub const MIN_SEGMENT: u64 = 256 * 1024;
pub const MAX_CONN: usize = 32;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Segment {
    pub start: u64,
    pub end: u64, // inclusive
    pub done: u64,
}

impl Segment {
    pub fn len(&self) -> u64 {
        self.end - self.start + 1
    }
}

pub fn split_segments(size: u64, connections: usize) -> Vec<Segment> {
    if size == 0 {
        return Vec::new();
    }
    let capped = connections.clamp(1, MAX_CONN) as u64;
    let count = (size / MIN_SEGMENT).min(capped).max(1);
    let step = size / count;
    let mut out = Vec::with_capacity(count as usize);
    for i in 0..count {
        let start = i * step;
        let end = if i == count - 1 {
            size - 1
        } else {
            (i + 1) * step - 1
        };
        out.push(Segment { start, end, done: 0 });
    }
    out
}

#[allow(dead_code)]
pub fn valid_segments(segments: &[Segment], size: u64) -> bool {
    if segments.is_empty() || size == 0 {
        return false;
    }
    let mut expected = 0u64;
    for s in segments {
        if s.start != expected || s.end < s.start || s.end >= size {
            return false;
        }
        if s.done > s.len() {
            return false;
        }
        expected = s.end + 1;
    }
    expected == size
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_split_and_validate() {
        let segs = split_segments(3 * 1024 * 1024 + 123, 8);
        assert_eq!(segs.len(), 8);
        assert!(valid_segments(&segs, 3 * 1024 * 1024 + 123));

        let small = split_segments(100, 8);
        assert_eq!(small.len(), 1);
        assert_eq!(small[0], Segment { start: 0, end: 99, done: 0 });
        assert!(valid_segments(&small, 100));
    }
}
