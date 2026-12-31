//! Shared premultiplied RGBA pixels for the native Replay confirmation.
//! The fixed template includes shadow padding. Only the second line changes.
pub const WIDTH: usize = 224;
pub const HEIGHT: usize = 88;
pub const BYTES: usize = WIDTH * HEIGHT * 4;
pub const LIFETIME: u64 = 3_000_000_000;
const ALPHABET: &str = "0123456789 sec·MB<.";
const GLYPH: usize = 1 + 14 * 20;
const TEMPLATE: &[u8; BYTES + 19 * GLYPH] = include_bytes!("notice.rgba");

/// Whole seconds and decimal MB. Zero means unavailable, one means below
/// one unit, and larger codes store the rounded measurement plus one.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub struct Receipt {
    seconds: u16,
    megabytes: u16,
}
impl Receipt {
    #[must_use]
    pub fn new(duration_ns: Option<u64>, bytes: u64) -> Self {
        fn units(n: u64, unit: u64) -> u16 {
            match n {
                0 => 0,
                n if n < unit => 1,
                n => u16::try_from(n.saturating_add(unit / 2) / unit + 1).unwrap_or_default(),
            }
        }
        Self {
            seconds: units(duration_ns.unwrap_or_default(), 1_000_000_000),
            megabytes: units(bytes, 1_000_000),
        }
    }
    #[must_use]
    pub fn encode(self) -> [u8; 4] {
        let [a, b] = self.seconds.to_le_bytes();
        let [c, d] = self.megabytes.to_le_bytes();
        [a, b, c, d]
    }
    #[must_use]
    pub fn decode([a, b, c, d]: [u8; 4]) -> Self {
        Self {
            seconds: u16::from_le_bytes([a, b]),
            megabytes: u16::from_le_bytes([c, d]),
        }
    }
    /// Reuse the backing allocation across saves. No font or image decoding
    /// occurs in the game and animation never changes the cached pixels.
    pub fn paint(self, pixels: &mut [u8]) {
        if pixels.len() != BYTES {
            return;
        }
        pixels.copy_from_slice(&TEMPLATE[..BYTES]);
        let mut x = 80;
        let mut glyph = |ch: char| {
            let Some(i) = ALPHABET.chars().position(|v| v == ch) else {
                return;
            };
            let mask = &TEMPLATE[BYTES + i * GLYPH..];
            for (j, &alpha) in mask[1..GLYPH].iter().enumerate() {
                if alpha == 0 {
                    continue;
                }
                let index = ((j / 14 + 46) * WIDTH + x + j % 14) * 4;
                for (p, fg) in pixels[index..index + 3].iter_mut().zip([167u16; 3]) {
                    let a = u16::from(alpha);
                    *p = u8::try_from((fg * a + u16::from(*p) * (255 - a)) / 255)
                        .unwrap_or_default();
                }
            }
            x += usize::from(mask[0]);
        };
        self.label(&mut glyph);
    }

    /// The Vulkan text fallback uses the same units and rounding as the surface.
    pub fn label(self, mut glyph: impl FnMut(char)) {
        let mut value = |n: u16, suffix: &str| {
            if n == 1 {
                glyph('<');
                glyph('1');
            } else {
                let n = n - 1;
                for place in [10000, 1000, 100, 10, 1] {
                    if n >= place {
                        glyph(char::from(
                            b'0' + u8::try_from(n / place % 10).unwrap_or_default(),
                        ));
                    }
                }
            }
            for ch in suffix.chars() {
                glyph(ch);
            }
        };
        if self.seconds != 0 {
            value(
                self.seconds,
                if self.megabytes == 0 {
                    " sec"
                } else {
                    " sec · "
                },
            );
        }
        if self.megabytes != 0 {
            value(self.megabytes, " MB");
        }
    }
}

/// A short ease at each end of the three-second notice. Full opacity stays
/// constant between the two transitions for command buffer reuse.
#[must_use]
pub fn opacity(remaining: u64) -> u8 {
    let t = remaining
        .min(LIFETIME.saturating_sub(remaining))
        .min(180_000_000)
        / 1_000_000;
    u8::try_from(255 * t * (360 - t) / (180 * 180)).unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn actual_clip_window_and_decimal_size() {
        let receipt = Receipt::new(Some(29_995_000_000), 48_012_000);
        assert_eq!(receipt.encode(), [31, 0, 49, 0]);
        assert_eq!(Receipt::decode(receipt.encode()), receipt);
        assert_eq!(Receipt::new(Some(20), 100).encode(), [1, 0, 1, 0]);
        assert_eq!(Receipt::new(None, 0), Receipt::default());
        let mut pixels = vec![0; BYTES];
        Receipt::decode([255; 4]).paint(&mut pixels);
        receipt.paint(&mut pixels);
        assert_eq!(&pixels[..WIDTH * 45 * 4], &TEMPLATE[..WIDTH * 45 * 4]);
        assert_ne!(&pixels[..], &TEMPLATE[..BYTES]);
        let mut line = String::new();
        receipt.label(|ch| line.push(ch));
        assert_eq!(line, "30 sec · 48 MB");
        let p = (40 * WIDTH + 68) * 4;
        assert_eq!(&pixels[p..p + 4], &[20, 20, 20, 255]);
        if let Some(path) = std::env::var_os("REDUNAR_NOTICE_RGBA") {
            std::fs::write(path, pixels).unwrap();
        }
    }
    #[test]
    fn fade_has_stable_middle() {
        assert_eq!(
            [0, 90_000_000, 180_000_000, LIFETIME / 2, LIFETIME].map(opacity),
            [0, 191, 255, 255, 0]
        );
    }
}
