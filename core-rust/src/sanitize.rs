//! Cross-platform filename sanitizer safe for Windows, macOS, and Linux.

fn is_reserved_windows_name(name: &str) -> bool {
    let stem = name.split('.').next().unwrap_or("").to_ascii_uppercase();
    matches!(
        stem.as_str(),
        "CON"
            | "PRN"
            | "AUX"
            | "NUL"
            | "COM0"
            | "COM1"
            | "COM2"
            | "COM3"
            | "COM4"
            | "COM5"
            | "COM6"
            | "COM7"
            | "COM8"
            | "COM9"
            | "LPT0"
            | "LPT1"
            | "LPT2"
            | "LPT3"
            | "LPT4"
            | "LPT5"
            | "LPT6"
            | "LPT7"
            | "LPT8"
            | "LPT9"
    )
}

pub fn safe_name(raw: &str) -> String {
    let normalized = raw.replace('\\', "/");
    let leaf = normalized.rsplit('/').next().unwrap_or("");
    let cleaned: String = leaf
        .chars()
        .map(|c| {
            let code = c as u32;
            if matches!(c, '<' | '>' | ':' | '"' | '|' | '?' | '*') || code <= 0x1f || code == 0x7f
            {
                '_'
            } else {
                c
            }
        })
        .collect();

    let trimmed = cleaned.trim_matches(|c| c == ' ' || c == '.');
    let (stem_str, ext_str) = match trimmed.rfind('.') {
        Some(idx) if idx > 0 => (&trimmed[..idx], &trimmed[idx..]),
        _ => (trimmed, ""),
    };

    let stem: String = stem_str.chars().take(150).collect();
    let ext: String = ext_str.chars().take(20).collect();
    let combined = format!("{}{}", stem, ext);
    let mut final_name = combined
        .trim_matches(|c| c == ' ' || c == '.')
        .to_string();

    if is_reserved_windows_name(&final_name) {
        final_name = format!("_{}", final_name);
    }
    if final_name.is_empty() {
        "download".to_string()
    } else {
        final_name
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_safe_name() {
        assert_eq!(safe_name(r"..\..\Windows\evil.exe"), "evil.exe");
        assert_eq!(safe_name("../.."), "download");
        assert_eq!(safe_name("CON.txt"), "_CON.txt");
        assert_eq!(safe_name("CON"), "_CON");
        let long_space = format!("{} bbb", "a".repeat(149));
        assert_eq!(safe_name(&long_space), "a".repeat(149));
        assert_eq!(safe_name("hello:world?.zip"), "hello_world_.zip");
    }
}
