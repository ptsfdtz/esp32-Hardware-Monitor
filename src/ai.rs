use crate::logging::log_line;
use crate::paths::app_dir;
use std::fs;
use std::io::{self, BufRead, BufReader, Write};
use std::os::windows::process::CommandExt;
use std::path::Path;
use std::process::{Command, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};
use windows_sys::Win32::System::Threading::CREATE_NO_WINDOW;

const COLLECTOR: &[u8] = include_bytes!("../scripts/ai_monitor.py");
type Latest = Arc<Mutex<Option<(Instant, String)>>>;

pub struct AiFeed {
    pub device: String,
    latest: Latest,
}

impl AiFeed {
    // Opt in by pairing a USB serial number. Never send usage to generic UARTs.
    pub fn start() -> Option<Self> {
        let dir = app_dir().ok()?;
        let device = fs::read_to_string(dir.join("ai-device.txt")).ok()?;
        let device = device.trim().to_owned();
        if device.is_empty() {
            return None;
        }
        let path = dir.join("ai_monitor.py");
        if fs::read(&path).ok().as_deref() != Some(COLLECTOR) {
            fs::write(&path, COLLECTOR).ok()?;
        }
        let latest = Latest::default();
        let output = latest.clone();
        thread::spawn(move || loop {
            if collect(&path, &output).is_err() {
                log_line("AI collector unavailable, retrying in 60s");
            }
            thread::sleep(Duration::from_secs(60));
        });
        Some(Self { device, latest })
    }

    pub fn frame(&self) -> Option<String> {
        let guard = self.latest.lock().ok()?;
        let (stamp, frame) = guard.as_ref()?;
        (stamp.elapsed() < Duration::from_secs(5)).then(|| frame.clone())
    }
}

fn valid_frame(line: &str) -> bool {
    let Some(body) = line.strip_prefix("AI=") else {
        return false;
    };
    let mut rows = body.split('|');
    for _ in 0..3 {
        let Some(row) = rows.next() else { return false };
        let mut fields = row.split(',').map(|s| s.parse::<i16>());
        if !matches!(fields.next(), Some(Ok(0..=6)))
            || !matches!(fields.next(), Some(Ok(-1..=100)))
            || !matches!(fields.next(), Some(Ok(-1..=100)))
            || fields.next().is_some()
        {
            return false;
        }
    }
    rows.next().is_none()
}

fn collect(path: &Path, latest: &Latest) -> io::Result<()> {
    let launcher = std::env::var_os("SystemRoot")
        .map(std::path::PathBuf::from)
        .unwrap_or_default()
        .join("py.exe");
    let mut child = Command::new(launcher)
        .args(["-3", "-I", "-B", "-u"])
        .arg(path)
        .arg("--pipe")
        .current_dir(path.parent().unwrap())
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()?;
    let mut input = child.stdin.take().unwrap();
    let mut reader = BufReader::new(child.stdout.take().unwrap());
    let result = (|| loop {
        input.write_all(b"\n")?;
        let mut data = String::new();
        if reader.read_line(&mut data)? == 0 || !valid_frame(data.trim_end()) {
            return Err(io::ErrorKind::InvalidData.into());
        }
        *latest.lock().unwrap() = Some((Instant::now(), data));
        thread::sleep(Duration::from_secs(1));
    })();
    drop(input);
    let _ = child.kill();
    let _ = child.wait();
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_accept_numeric_three_panel_frames() {
        assert!(valid_frame("AI=2,-1,5|1,0,0|0,-1,-1"));
        for bad in [
            "AI=1,1,1",
            "AI=2,100,5|1,0,101|0,-1,-1",
            "AI=2,-1,5|1,0,0|0,-1,-1\nCPU=99",
            "AI=7,0,1|1,1,1|1,1,1",
        ] {
            assert!(!valid_frame(bad));
        }
    }
}
