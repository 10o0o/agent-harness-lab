use unicode_width::UnicodeWidthChar;

/// Multiline UTF-8 / Korean CJK-aware input editor buffer for `ratatui` `Viewport::Inline`.
/// Computes display columns via `unicode-width` so 2-cell Korean characters align cleanly.
#[derive(Debug, Default, Clone)]
pub struct InputBuffer {
    chars: Vec<char>,
    cursor: usize,
}

impl InputBuffer {
    pub fn text(&self) -> String {
        self.chars.iter().collect()
    }

    pub fn clear(&mut self) {
        self.chars.clear();
        self.cursor = 0;
    }

    pub fn take_text(&mut self) -> String {
        let out = self.text();
        self.clear();
        out
    }

    pub fn insert_char(&mut self, c: char) {
        self.chars.insert(self.cursor, c);
        self.cursor += 1;
    }

    pub fn insert_str(&mut self, s: &str) {
        for c in s.chars() {
            if c == '\r' {
                continue;
            }
            self.insert_char(c);
        }
    }

    pub fn backspace(&mut self) {
        if self.cursor > 0 {
            self.cursor -= 1;
            self.chars.remove(self.cursor);
        }
    }

    pub fn delete(&mut self) {
        if self.cursor < self.chars.len() {
            self.chars.remove(self.cursor);
        }
    }

    pub fn move_left(&mut self) {
        if self.cursor > 0 {
            self.cursor -= 1;
        }
    }

    pub fn move_right(&mut self) {
        if self.cursor < self.chars.len() {
            self.cursor += 1;
        }
    }

    pub fn move_home(&mut self) {
        while self.cursor > 0 && self.chars[self.cursor - 1] != '\n' {
            self.cursor -= 1;
        }
    }

    pub fn move_end(&mut self) {
        while self.cursor < self.chars.len() && self.chars[self.cursor] != '\n' {
            self.cursor += 1;
        }
    }

    pub fn delete_word_backward(&mut self) {
        while self.cursor > 0 && self.chars[self.cursor - 1].is_whitespace() {
            self.backspace();
        }
        while self.cursor > 0 && !self.chars[self.cursor - 1].is_whitespace() {
            self.backspace();
        }
    }

    /// Returns `(row, display_col)` of the cursor for `ratatui::Frame::set_cursor_position`,
    /// accurately accounting for 2-column CJK / Hangul glyphs.
    pub fn cursor_row_col(&self) -> (u16, u16) {
        let mut row = 0u16;
        let mut col = 0u16;
        for &c in &self.chars[..self.cursor] {
            if c == '\n' {
                row = row.saturating_add(1);
                col = 0;
            } else {
                col = col.saturating_add(c.width().unwrap_or(1) as u16);
            }
        }
        (row, col)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tracks_korean_cjk_display_columns_and_multiline_paste() {
        let mut buf = InputBuffer::default();
        buf.insert_str("한글 a");
        // '한'(2) + '글'(2) + ' '(1) + 'a'(1) == 6 display columns
        assert_eq!(buf.cursor_row_col(), (0, 6));

        buf.move_left();
        buf.move_left();
        buf.backspace(); // removes '글'
        assert_eq!(buf.text(), "한 a");
        assert_eq!(buf.cursor_row_col(), (0, 2));

        buf.move_end();
        buf.insert_str("\n둘째줄");
        assert_eq!(buf.cursor_row_col(), (1, 6));
    }
}
