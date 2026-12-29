//! ZOD Download Manager — Native Rust Core Engine CLI & IPC Bridge.

mod http_engine;
mod limiter;
mod md5;
mod publish;
mod sanitize;
mod segments;
mod sha256;

use std::env;
use std::path::Path;
use std::process;

fn json_escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn fail(msg: &str) -> ! {
    eprintln!("{{\"error\":{}}}", json_escape(msg));
    process::exit(1);
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        eprintln!(
            "ZDM Rust Core 2.0\nUsage:\n  zdm-core hash [--algo sha256|md5] <file>\n  zdm-core sanitize <name>\n  zdm-core plan <size> <connections>\n  zdm-core publish <part> <folder> <name>\n  zdm-core download --url <http://...> --folder <dir> [--name <n>] [--connections <n>] [--limit-kb <n>] [--sha256 <hex>]"
        );
        process::exit(2);
    }

    match args[1].as_str() {
        "hash" => {
            let (algo, file_path) = if args.len() >= 5 && args[2] == "--algo" {
                (args[3].to_ascii_lowercase(), args[4].as_str())
            } else if args.len() >= 3 {
                ("sha256".to_string(), args[2].as_str())
            } else {
                fail("missing file path");
            };
            let res = match algo.as_str() {
                "sha256" => sha256::hash_file(Path::new(file_path)),
                "md5" => md5::hash_file_md5(Path::new(file_path)),
                other => fail(&format!("unsupported rust hash algorithm: {}", other)),
            };
            match res {
                Ok(digest) => println!(
                    "{{\"algo\":{},\"digest\":{},\"sha256\":{}}}",
                    json_escape(&algo),
                    json_escape(&digest),
                    json_escape(&digest)
                ),
                Err(e) => fail(&e.to_string()),
            }
        }
        "sanitize" => {
            let input = args.get(2).map(|s| s.as_str()).unwrap_or("");
            let clean = sanitize::safe_name(input);
            println!("{{\"name\":{}}}", json_escape(&clean));
        }
        "plan" => {
            if args.len() < 4 {
                fail("usage: zdm-core plan <size> <connections>");
            }
            let size: u64 = args[2].parse().unwrap_or_else(|_| fail("invalid size"));
            let conns: usize = args[3]
                .parse()
                .unwrap_or_else(|_| fail("invalid connections"));
            let segs = segments::split_segments(size, conns);
            print!("[");
            for (i, s) in segs.iter().enumerate() {
                if i > 0 {
                    print!(",");
                }
                print!("{{\"start\":{},\"end\":{},\"done\":0}}", s.start, s.end);
            }
            println!("]");
        }
        "publish" => {
            if args.len() < 5 {
                fail("usage: zdm-core publish <part> <folder> <name>");
            }
            match publish::publish_file(Path::new(&args[2]), Path::new(&args[3]), &args[4]) {
                Ok(name) => println!("{{\"name\":{}}}", json_escape(&name)),
                Err(e) => fail(&e.to_string()),
            }
        }
        "download" => {
            let mut url = String::new();
            let mut folder = String::new();
            let mut name: Option<String> = None;
            let mut connections: usize = 8;
            let mut limit_kb: u64 = 0;
            let mut sha: Option<String> = None;

            let mut i = 2;
            while i < args.len() {
                match args[i].as_str() {
                    "--url" if i + 1 < args.len() => {
                        url = args[i + 1].clone();
                        i += 2;
                    }
                    "--folder" if i + 1 < args.len() => {
                        folder = args[i + 1].clone();
                        i += 2;
                    }
                    "--name" if i + 1 < args.len() => {
                        name = Some(args[i + 1].clone());
                        i += 2;
                    }
                    "--connections" if i + 1 < args.len() => {
                        connections = args[i + 1].parse().unwrap_or(8);
                        i += 2;
                    }
                    "--limit-kb" if i + 1 < args.len() => {
                        limit_kb = args[i + 1].parse().unwrap_or(0);
                        i += 2;
                    }
                    "--sha256" if i + 1 < args.len() => {
                        sha = Some(args[i + 1].clone());
                        i += 2;
                    }
                    other => fail(&format!("unknown argument: {}", other)),
                }
            }
            if url.is_empty() || folder.is_empty() {
                fail("--url and --folder are required");
            }
            match http_engine::download_http(
                &url,
                Path::new(&folder),
                name.as_deref(),
                connections,
                limit_kb,
                sha.as_deref(),
            ) {
                Ok(res) => println!(
                    "{{\"name\":{},\"size\":{},\"sha256\":{},\"segments\":{}}}",
                    json_escape(&res.name),
                    res.size,
                    json_escape(&res.sha256),
                    res.segments
                ),
                Err(e) => fail(&e),
            }
        }
        other => fail(&format!("unknown subcommand: {}", other)),
    }
}
