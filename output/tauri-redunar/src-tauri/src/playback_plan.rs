//! Inspect stream headers before choosing whether playback needs conversion.
use super::*;

const PROBE_LIMIT: u64 = 16 * 1024;
const PROBE_TIMEOUT: Duration = Duration::from_secs(2);

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(super) enum Plan {
    Direct,
    Remux,
    Normalize,
}

pub(super) fn inspect(file: &File, cancelled: &AtomicBool) -> Plan {
    probe(file, cancelled)
        .and_then(|bytes| classify(&bytes))
        .map(|()| {
            if indexed_mp4(file).unwrap_or(false) {
                Plan::Direct
            } else {
                Plan::Remux
            }
        })
        .unwrap_or(Plan::Normalize)
}

fn probe(file: &File, cancelled: &AtomicBool) -> Option<Vec<u8>> {
    if cancelled.load(Ordering::Acquire) {
        return None;
    }
    let mut child = crate::media_tools::ffprobe()
        .ok()?
        .args([
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-probesize",
            "2097152",
            "-analyzeduration",
            "1000000",
            "-show_entries",
            "stream=codec_type,codec_name,start_time",
            "-of",
            "json",
            "/proc/self/fd/0",
        ])
        .stdin(Stdio::from(file.try_clone().ok()?))
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .ok()?;
    let stdout = child.stdout.take().expect("piped stream inspection");
    let reader = std::thread::spawn(move || {
        let mut bytes = Vec::new();
        stdout.take(PROBE_LIMIT + 1).read_to_end(&mut bytes).ok()?;
        Some(bytes)
    });
    let started = Instant::now();
    let success = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status.success(),
            Ok(None) if !cancelled.load(Ordering::Acquire) && started.elapsed() < PROBE_TIMEOUT => {
                std::thread::sleep(Duration::from_millis(10));
            }
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                break false;
            }
        }
    };
    let bytes = reader.join().ok()??;
    (success && bytes.len() as u64 <= PROBE_LIMIT).then_some(bytes)
}

fn classify(bytes: &[u8]) -> Option<()> {
    let value: serde_json::Value = serde_json::from_slice(bytes).ok()?;
    let streams = value["streams"].as_array()?;
    if streams.is_empty() || streams.len() > 8 {
        return None;
    }
    let mut videos = 0;
    for stream in streams {
        match (
            stream["codec_type"].as_str()?,
            stream["codec_name"].as_str()?,
        ) {
            ("video", "h264") => videos += 1,
            ("audio", "aac" | "opus") => {}
            _ => return None,
        }
        // Keep the existing silence-padding path for delayed tracks. Allow
        // one audio encoder priming interval before zero, but no video preroll.
        let start = stream["start_time"].as_str()?.parse::<f64>().ok()?;
        let minimum = if stream["codec_type"] == "audio" {
            -0.025
        } else {
            0.0
        };
        if !start.is_finite() || !(minimum..=0.05).contains(&start) {
            return None;
        }
    }
    (videos == 1).then_some(())
}

// Fragmented recordings have no sample index in moov. Remux them so WebKit
// can seek without scanning all the media. Skip payloads using descriptor
// reads: neither a large mdat nor a large index is loaded into memory.
fn indexed_mp4(file: &File) -> io::Result<bool> {
    let size = file.metadata()?.len();
    let mut offset = 0;
    let mut brand = false;
    let mut movie = false;
    for _ in 0..64 {
        if offset == size {
            return Ok(brand && movie);
        }
        let (kind, content, end) = mp4_box(file, offset, size)?;
        match &kind {
            b"ftyp" => brand = true,
            b"moof" => return Ok(false),
            b"moov" => {
                let mut child = content;
                for _ in 0..64 {
                    if child == end {
                        break;
                    }
                    let (kind, _, next) = mp4_box(file, child, end)?;
                    if kind == *b"mvex" {
                        return Ok(false);
                    }
                    child = next;
                }
                if child != end {
                    return Ok(false);
                }
                movie = true;
            }
            _ => {}
        }
        offset = end;
    }
    Ok(false)
}

fn mp4_box(file: &File, offset: u64, limit: u64) -> io::Result<([u8; 4], u64, u64)> {
    let invalid = || io::Error::new(io::ErrorKind::InvalidData, "Invalid MP4 box");
    if limit.saturating_sub(offset) < 8 {
        return Err(invalid());
    }
    let mut header = [0; 8];
    file.read_exact_at(&mut header, offset)?;
    let short = u32::from_be_bytes(header[..4].try_into().unwrap());
    let (length, header_size) = match short {
        0 => (limit - offset, 8),
        1 => {
            if limit - offset < 16 {
                return Err(invalid());
            }
            let mut large = [0; 8];
            file.read_exact_at(&mut large, offset + 8)?;
            (u64::from_be_bytes(large), 16)
        }
        length => (u64::from(length), 8),
    };
    if length < header_size || length > limit - offset {
        return Err(invalid());
    }
    Ok((
        header[4..].try_into().unwrap(),
        offset + header_size,
        offset + length,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_known_codecs_with_aligned_timestamps_skip_normalization() {
        for audio in ["aac", "opus"] {
            let bytes = format!(
                r#"{{"streams":[{{"codec_type":"video","codec_name":"h264","start_time":"0"}},{{"codec_type":"audio","codec_name":"{audio}","start_time":"-0.007"}}]}}"#
            );
            assert_eq!(classify(bytes.as_bytes()), Some(()));
        }
        for audio in ["0.25", "3.0", "NaN", "-1", "inf"] {
            let bytes = format!(
                r#"{{"streams":[{{"codec_type":"video","codec_name":"h264","start_time":"0"}},{{"codec_type":"audio","codec_name":"aac","start_time":"{audio}"}}]}}"#
            );
            assert_eq!(classify(bytes.as_bytes()), None);
        }
        for bytes in [
            r#"{}"#,
            r#"{"streams":[]}"#,
            r#"{"streams":[{"codec_type":"video","codec_name":"h264"}]}"#,
            r#"{"streams":[{"codec_type":"audio","codec_name":"aac","start_time":"0"}]}"#,
            r#"{"streams":[{"codec_type":"video","codec_name":"hevc","start_time":"0"}]}"#,
            r#"{"streams":[{"codec_type":"video","codec_name":"h264","start_time":"2"}]}"#,
            "invalid json",
        ] {
            assert_eq!(classify(bytes.as_bytes()), None);
        }
    }

    #[test]
    fn index_detection_skips_large_payloads_and_rejects_fragmented_or_invalid_boxes() {
        let directory = private_temporary_directory().unwrap();
        let path = directory.join("clip.mp4");
        let temporary = TemporaryPlayback { directory, path };
        let file = File::create(&temporary.path).unwrap();
        let payload_end = 1024 * 1024 * 1024_u64;
        file.set_len(payload_end + 8).unwrap();
        file.write_all_at(b"\0\0\0\x08ftyp", 0).unwrap();
        file.write_all_at(&((payload_end - 8) as u32).to_be_bytes(), 8)
            .unwrap();
        file.write_all_at(b"mdat", 12).unwrap();
        file.write_all_at(b"\0\0\0\x08moov", payload_end).unwrap();
        drop(file);
        assert!(indexed_mp4(&File::open(&temporary.path).unwrap()).unwrap());

        for bytes in [
            b"\0\0\0\x08ftyp\0\0\0\x10moov\0\0\0\x08mvex".as_slice(),
            b"\0\0\0\x08ftyp\0\0\0\x08moof\0\0\0\x08moov",
            b"\0\0\0\x08ftyp\0\0\0\x08mdat",
            b"\0\0\0\x04moov",
            b"\0\0\0\x01moov\xff\xff\xff\xff\xff\xff\xff\xff",
            b"\0\0\0\x08ftyp\0\0\0\x10moov\0\0\0\x09trak",
        ] {
            fs::write(&temporary.path, bytes).unwrap();
            assert!(!indexed_mp4(&File::open(&temporary.path).unwrap()).unwrap_or(false));
        }
        fs::write(
            &temporary.path,
            b"\0\0\0\x01ftyp\0\0\0\0\0\0\0\x10\0\0\0\0moov",
        )
        .unwrap();
        assert!(indexed_mp4(&File::open(&temporary.path).unwrap()).unwrap());
    }
}
