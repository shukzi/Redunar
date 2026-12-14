pub const MOD_CONTROL: u8 = 1 << 0;
pub const MOD_SHIFT: u8 = 1 << 1;
pub const MOD_ALT: u8 = 1 << 2;
pub const MOD_META: u8 = 1 << 3;

/// Parse the same Linux key codes during settings validation and activation.
///
/// # Errors
/// Reject unsupported keys and incomplete or ambiguous chords.
pub fn chord(shortcut: &str) -> Result<(u16, u8), String> {
    let normalized = shortcut.replace(['<', '>'], "+").replace(' ', "");
    let mut code = 0;
    let mut modifiers = 0;
    for part in normalized.split('+').filter(|part| !part.is_empty()) {
        match part.to_ascii_lowercase().as_str() {
            "ctrl" | "control" => modifiers |= MOD_CONTROL,
            "shift" => modifiers |= MOD_SHIFT,
            "alt" => modifiers |= MOD_ALT,
            "super" | "meta" | "win" => modifiers |= MOD_META,
            key if code == 0 => {
                code = key_code(key).ok_or_else(|| "unsupported shortcut key".to_owned())?;
            }
            _ => return Err("shortcut contains more than one non-modifier key".to_owned()),
        }
    }
    if code == 0 {
        return Err("shortcut has no key".to_owned());
    }
    Ok((code, modifiers))
}

fn key_code(key: &str) -> Option<u16> {
    let code = match key {
        "1" => 2,
        "2" => 3,
        "3" => 4,
        "4" => 5,
        "5" => 6,
        "6" => 7,
        "7" => 8,
        "8" => 9,
        "9" => 10,
        "0" => 11,
        "tab" => 15,
        "q" => 16,
        "w" => 17,
        "e" => 18,
        "r" => 19,
        "t" => 20,
        "y" => 21,
        "u" => 22,
        "i" => 23,
        "o" => 24,
        "p" => 25,
        "a" => 30,
        "s" => 31,
        "d" => 32,
        "f" => 33,
        "g" => 34,
        "h" => 35,
        "j" => 36,
        "k" => 37,
        "l" => 38,
        "z" => 44,
        "x" => 45,
        "c" => 46,
        "v" => 47,
        "b" => 48,
        "n" => 49,
        "m" => 50,
        "space" => 57,
        "enter" | "return" => 28,
        "f1" => 59,
        "f2" => 60,
        "f3" => 61,
        "f4" => 62,
        "f5" => 63,
        "f6" => 64,
        "f7" => 65,
        "f8" => 66,
        "f9" => 67,
        "f10" => 68,
        "f11" => 87,
        "f12" => 88,
        _ => return None,
    };
    Some(code)
}
