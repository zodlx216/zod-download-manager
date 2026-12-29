//! Collision-free atomic file publisher.

use std::fs::{self, OpenOptions};
use std::io;
use std::path::Path;

pub fn publish_file(part: &Path, folder: &Path, name: &str) -> io::Result<String> {
    let (stem, ext) = match name.rfind('.') {
        Some(idx) if idx > 0 => (&name[..idx], &name[idx..]),
        _ => (name, ""),
    };

    for i in 0..10_000u32 {
        let candidate = if i == 0 {
            name.to_string()
        } else {
            format!("{} ({}){}", stem, i, ext)
        };
        let target = folder.join(&candidate);

        // Prefer atomic hard-link + remove to avoid leaving a 0-byte placeholder window.
        match fs::hard_link(part, &target) {
            Ok(()) => {
                let _ = fs::remove_file(part);
                return Ok(candidate);
            }
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
            Err(_) => {
                // Fallback for filesystems without hard-link support (e.g., FAT32/exFAT).
                match OpenOptions::new().create_new(true).write(true).open(&target) {
                    Ok(f) => drop(f),
                    Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                    Err(e) => return Err(e),
                }
                if let Err(e) = fs::rename(part, &target) {
                    let _ = fs::remove_file(&target);
                    return Err(e);
                }
                return Ok(candidate);
            }
        }
    }
    Err(io::Error::new(
        io::ErrorKind::AlreadyExists,
        "too many files with the same name",
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_publish_never_overwrites() {
        let dir = std::env::temp_dir().join(format!("zdm_pub_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();

        fs::write(dir.join("file.bin"), b"original").unwrap();
        let part = dir.join(".zdm-1.part");
        fs::write(&part, b"downloaded").unwrap();

        let published = publish_file(&part, &dir, "file.bin").unwrap();
        assert_eq!(published, "file (1).bin");
        assert_eq!(fs::read(dir.join("file.bin")).unwrap(), b"original");
        assert_eq!(fs::read(dir.join("file (1).bin")).unwrap(), b"downloaded");
        let _ = fs::remove_dir_all(&dir);
    }
}
