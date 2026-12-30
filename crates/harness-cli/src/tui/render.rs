use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};

/// Incremental line-level Markdown renderer for `Viewport::Inline` streaming:
/// commits completed lines to native terminal scrollback while keeping the
/// incomplete tail accessible for live viewport preview.
#[derive(Debug, Default)]
pub struct MarkdownStreamRenderer {
    in_code_block: bool,
    code_lang: String,
    pending: String,
}

impl MarkdownStreamRenderer {
    pub fn push_delta(&mut self, delta: &str) -> Vec<Line<'static>> {
        self.pending.push_str(delta);
        let mut out = Vec::new();
        while let Some(pos) = self.pending.find('\n') {
            let line = self.pending[..pos].trim_end_matches('\r').to_string();
            self.pending.drain(..=pos);
            out.push(self.render_line(&line));
        }
        out
    }

    pub fn flush(&mut self) -> Vec<Line<'static>> {
        if self.pending.is_empty() {
            return Vec::new();
        }
        let tail = std::mem::take(&mut self.pending);
        vec![self.render_line(tail.trim_end_matches('\r'))]
    }

    pub fn pending_tail(&self) -> &str {
        &self.pending
    }

    pub fn reset(&mut self) {
        self.in_code_block = false;
        self.code_lang.clear();
        self.pending.clear();
    }

    fn render_line(&mut self, line: &str) -> Line<'static> {
        let trimmed = line.trim_start();
        if let Some(after_fence) = trimmed.strip_prefix("```") {
            if self.in_code_block {
                self.in_code_block = false;
                self.code_lang.clear();
                return Line::from(Span::styled(
                    "  └────────────────────────────────────────",
                    Style::default().fg(Color::DarkGray),
                ));
            } else {
                self.in_code_block = true;
                self.code_lang = after_fence.trim().to_string();
                let header = if self.code_lang.is_empty() {
                    "  ┌─ code ─────────────────────────────────".to_string()
                } else {
                    format!("  ┌─ {} ────────────────────────────────", self.code_lang)
                };
                return Line::from(Span::styled(header, Style::default().fg(Color::DarkGray)));
            }
        }

        if self.in_code_block {
            let mut spans = vec![Span::styled("  │ ", Style::default().fg(Color::DarkGray))];
            spans.extend(highlight_code_line(&self.code_lang, line));
            return Line::from(spans);
        }

        // Markdown table row (`| a | b |`)
        if trimmed.starts_with('|') && trimmed.ends_with('|') && trimmed.len() >= 3 {
            let inner = &trimmed[1..trimmed.len() - 1];
            let is_sep = inner.split('|').all(|cell| {
                let c = cell.trim();
                !c.is_empty() && c.chars().all(|ch| ch == '-' || ch == ':')
            });
            if is_sep {
                let sep_bar = "─".repeat(trimmed.len().min(72));
                return Line::from(Span::styled(
                    format!("  {sep_bar}"),
                    Style::default().fg(Color::DarkGray),
                ));
            }
            let mut spans = vec![Span::styled("  │ ", Style::default().fg(Color::DarkGray))];
            for cell in inner.split('|') {
                spans.extend(parse_inline_spans(cell.trim()));
                spans.push(Span::styled(" │ ", Style::default().fg(Color::DarkGray)));
            }
            return Line::from(spans);
        }

        // Headings
        if let Some(h) = trimmed
            .strip_prefix("### ")
            .or_else(|| trimmed.strip_prefix("## "))
            .or_else(|| trimmed.strip_prefix("# "))
        {
            return Line::from(Span::styled(
                h.to_string(),
                Style::default()
                    .fg(Color::Cyan)
                    .add_modifier(Modifier::BOLD),
            ));
        }

        // Blockquote
        if let Some(q) = trimmed.strip_prefix("> ") {
            return Line::from(vec![
                Span::styled("  ▎ ", Style::default().fg(Color::DarkGray)),
                Span::styled(
                    q.to_string(),
                    Style::default()
                        .fg(Color::Gray)
                        .add_modifier(Modifier::ITALIC),
                ),
            ]);
        }

        // Horizontal rule
        if trimmed == "---" || trimmed == "***" || trimmed == "___" {
            return Line::from(Span::styled(
                "────────────────────────────────────────────",
                Style::default().fg(Color::DarkGray),
            ));
        }

        // Unordered bullet
        let indent_len = line.len().saturating_sub(trimmed.len());
        let indent = &line[..indent_len];
        if let Some(rest) = trimmed
            .strip_prefix("- ")
            .or_else(|| trimmed.strip_prefix("* "))
        {
            let mut spans = vec![
                Span::raw(indent.to_string()),
                Span::styled("• ", Style::default().fg(Color::Yellow)),
            ];
            spans.extend(parse_inline_spans(rest));
            return Line::from(spans);
        }

        // Ordered list (`1. `, `2. `)
        if let Some((num_part, rest)) = trimmed.split_once(". ")
            && !num_part.is_empty()
            && num_part.len() <= 3
            && num_part.chars().all(|c| c.is_ascii_digit())
        {
            let mut spans = vec![
                Span::raw(indent.to_string()),
                Span::styled(format!("{num_part}. "), Style::default().fg(Color::Yellow)),
            ];
            spans.extend(parse_inline_spans(rest));
            return Line::from(spans);
        }

        Line::from(parse_inline_spans(line))
    }
}

/// Parses inline `` `code` `` and `**bold**` segments into styled spans.
pub fn parse_inline_spans(text: &str) -> Vec<Span<'static>> {
    let mut spans = Vec::new();
    let chars: Vec<char> = text.chars().collect();
    let mut i = 0usize;
    let mut buf = String::new();

    while i < chars.len() {
        // Inline code: `...`
        if chars[i] == '`'
            && let Some(rel_end) = chars[i + 1..].iter().position(|&c| c == '`')
        {
            let end = i + 1 + rel_end;
            if !buf.is_empty() {
                spans.push(Span::raw(std::mem::take(&mut buf)));
            }
            let code: String = chars[i + 1..end].iter().collect();
            spans.push(Span::styled(code, Style::default().fg(Color::Yellow)));
            i = end + 1;
            continue;
        }

        // Bold: **...**
        if i + 1 < chars.len()
            && chars[i] == '*'
            && chars[i + 1] == '*'
            && let Some(rel_end) = chars[i + 2..]
                .windows(2)
                .position(|w| w[0] == '*' && w[1] == '*')
        {
            let end = i + 2 + rel_end;
            if !buf.is_empty() {
                spans.push(Span::raw(std::mem::take(&mut buf)));
            }
            let bold: String = chars[i + 2..end].iter().collect();
            spans.push(Span::styled(
                bold,
                Style::default().add_modifier(Modifier::BOLD),
            ));
            i = end + 2;
            continue;
        }

        buf.push(chars[i]);
        i += 1;
    }
    if !buf.is_empty() {
        spans.push(Span::raw(buf));
    }
    if spans.is_empty() {
        spans.push(Span::raw(String::new()));
    }
    spans
}

pub fn format_duration(ms: u64) -> String {
    if ms < 1000 {
        format!("{ms}ms")
    } else {
        format!("{:.1}s", ms as f64 / 1000.0)
    }
}

/// Renders a compact completed tool execution card (with colored diff for `apply_patch`
/// and concise preview lines for `bash`).
pub fn format_tool_end_lines(
    name: &str,
    arg_summary: &str,
    is_error: bool,
    duration_ms: u64,
    result_summary: &str,
    preview: &[String],
) -> Vec<Line<'static>> {
    let is_detached = result_summary.starts_with("detached ->");
    let (icon, icon_color) = if is_error {
        ("✗", Color::Red)
    } else if is_detached {
        ("⇄", Color::Magenta)
    } else {
        ("✓", Color::Green)
    };

    let dur = format_duration(duration_ms);
    let mut header_spans = vec![
        Span::styled(
            format!("  {icon} "),
            Style::default().fg(icon_color).add_modifier(Modifier::BOLD),
        ),
        Span::styled(
            format!("{name} "),
            Style::default()
                .fg(Color::Yellow)
                .add_modifier(Modifier::BOLD),
        ),
    ];
    if !arg_summary.is_empty() {
        header_spans.push(Span::raw(format!("{arg_summary} ")));
    }
    header_spans.push(Span::styled(
        format!("— {result_summary} ({dur})"),
        Style::default().fg(if is_error {
            Color::Red
        } else {
            Color::DarkGray
        }),
    ));

    let mut lines = vec![Line::from(header_spans)];

    if name == "apply_patch" && !preview.is_empty() {
        const MAX_DIFF_LINES: usize = 28;
        for raw in preview.iter().take(MAX_DIFF_LINES) {
            if raw == "*** Begin Patch" || raw == "*** End Patch" {
                continue;
            }
            let style = if raw.starts_with("*** ") {
                Style::default()
                    .fg(Color::Cyan)
                    .add_modifier(Modifier::BOLD)
            } else if raw.starts_with("@@") {
                Style::default().fg(Color::Magenta)
            } else if raw.starts_with('+') {
                Style::default().fg(Color::Green)
            } else if raw.starts_with('-') {
                Style::default().fg(Color::Red)
            } else {
                Style::default().fg(Color::DarkGray)
            };
            lines.push(Line::from(vec![
                Span::styled("    │ ", Style::default().fg(Color::DarkGray)),
                Span::styled(raw.clone(), style),
            ]));
        }
        if preview.len() > MAX_DIFF_LINES {
            lines.push(Line::from(Span::styled(
                format!(
                    "    … (+{} more patch lines)",
                    preview.len() - MAX_DIFF_LINES
                ),
                Style::default().fg(Color::DarkGray),
            )));
        }
    } else if !preview.is_empty() {
        let preview_color = if is_error {
            Color::Red
        } else {
            Color::DarkGray
        };
        for raw in preview {
            lines.push(Line::from(vec![
                Span::styled("    │ ", Style::default().fg(Color::DarkGray)),
                Span::styled(raw.clone(), Style::default().fg(preview_color)),
            ]));
        }
    }

    lines
}

pub fn format_thinking_lines(text: &str) -> Vec<Line<'static>> {
    text.lines()
        .map(|l| {
            Line::from(vec![
                Span::styled("  ⋯ ", Style::default().fg(Color::DarkGray)),
                Span::styled(
                    l.to_string(),
                    Style::default()
                        .fg(Color::DarkGray)
                        .add_modifier(Modifier::ITALIC),
                ),
            ])
        })
        .collect()
}

/// Renders unified `git diff` output with colored headers, hunks, and +/- lines.
pub fn format_git_diff_lines(diff: &str, max_lines: usize) -> Vec<Line<'static>> {
    let all: Vec<&str> = diff.lines().collect();
    let mut out = Vec::new();
    for raw in all.iter().take(max_lines) {
        let style = if raw.starts_with("diff --git")
            || raw.starts_with("+++ ")
            || raw.starts_with("--- ")
        {
            Style::default()
                .fg(Color::Cyan)
                .add_modifier(Modifier::BOLD)
        } else if raw.starts_with("@@") {
            Style::default().fg(Color::Magenta)
        } else if raw.starts_with('+') {
            Style::default().fg(Color::Green)
        } else if raw.starts_with('-') {
            Style::default().fg(Color::Red)
        } else {
            Style::default().fg(Color::DarkGray)
        };
        out.push(Line::from(vec![
            Span::styled("  │ ", Style::default().fg(Color::DarkGray)),
            Span::styled((*raw).to_string(), style),
        ]));
    }
    if all.len() > max_lines {
        out.push(Line::from(Span::styled(
            format!("  … (+{} more diff lines)", all.len() - max_lines),
            Style::default().fg(Color::DarkGray),
        )));
    }
    out
}

/// Zero-dependency lightweight syntax highlighter for fenced code blocks
/// (Rust, Python, TS/JS, Go, Bash, SQL, JSON/YAML) — keeps binary size & startup ~0 overhead.
pub fn highlight_code_line(lang: &str, line: &str) -> Vec<Span<'static>> {
    let l = lang.trim().to_ascii_lowercase();
    let hash_comments = matches!(
        l.as_str(),
        "py" | "python" | "sh" | "bash" | "zsh" | "yaml" | "yml" | "toml"
    );
    let slash_comments = matches!(
        l.as_str(),
        "" | "rs" | "rust" | "ts" | "tsx" | "js" | "jsx" | "go" | "c" | "cpp" | "java"
    );

    let mut spans = Vec::new();
    let chars: Vec<char> = line.chars().collect();
    let mut i = 0usize;
    let mut plain = String::new();

    while i < chars.len() {
        // Line comment (`//` or `#`)
        if (slash_comments && i + 1 < chars.len() && chars[i] == '/' && chars[i + 1] == '/')
            || (hash_comments && chars[i] == '#')
        {
            if !plain.is_empty() {
                spans.push(Span::styled(
                    std::mem::take(&mut plain),
                    Style::default().fg(Color::Gray),
                ));
            }
            let rest: String = chars[i..].iter().collect();
            spans.push(Span::styled(
                rest,
                Style::default()
                    .fg(Color::DarkGray)
                    .add_modifier(Modifier::ITALIC),
            ));
            break;
        }

        // Quoted string (`"..."` or `'...'`)
        if chars[i] == '"' || chars[i] == '\'' {
            let quote = chars[i];
            if !plain.is_empty() {
                spans.push(Span::styled(
                    std::mem::take(&mut plain),
                    Style::default().fg(Color::Gray),
                ));
            }
            let start = i;
            i += 1;
            while i < chars.len() {
                if chars[i] == '\\' && i + 1 < chars.len() {
                    i += 2;
                    continue;
                }
                if chars[i] == quote {
                    i += 1;
                    break;
                }
                i += 1;
            }
            let s: String = chars[start..i].iter().collect();
            spans.push(Span::styled(s, Style::default().fg(Color::Green)));
            continue;
        }

        // Identifier / keyword
        if chars[i].is_ascii_alphabetic() || chars[i] == '_' {
            let start = i;
            while i < chars.len() && (chars[i].is_ascii_alphanumeric() || chars[i] == '_') {
                i += 1;
            }
            let word: String = chars[start..i].iter().collect();
            if is_code_keyword(&word) {
                if !plain.is_empty() {
                    spans.push(Span::styled(
                        std::mem::take(&mut plain),
                        Style::default().fg(Color::Gray),
                    ));
                }
                spans.push(Span::styled(
                    word,
                    Style::default()
                        .fg(Color::LightBlue)
                        .add_modifier(Modifier::BOLD),
                ));
            } else {
                plain.push_str(&word);
            }
            continue;
        }

        // Numeric literal
        if chars[i].is_ascii_digit() {
            let start = i;
            while i < chars.len()
                && (chars[i].is_ascii_alphanumeric() || chars[i] == '.' || chars[i] == '_')
            {
                i += 1;
            }
            if !plain.is_empty() {
                spans.push(Span::styled(
                    std::mem::take(&mut plain),
                    Style::default().fg(Color::Gray),
                ));
            }
            let num: String = chars[start..i].iter().collect();
            spans.push(Span::styled(num, Style::default().fg(Color::Magenta)));
            continue;
        }

        plain.push(chars[i]);
        i += 1;
    }

    if !plain.is_empty() {
        spans.push(Span::styled(plain, Style::default().fg(Color::Gray)));
    }
    if spans.is_empty() {
        spans.push(Span::raw(String::new()));
    }
    spans
}

fn is_code_keyword(w: &str) -> bool {
    matches!(
        w,
        "fn" | "let"
            | "mut"
            | "pub"
            | "struct"
            | "enum"
            | "impl"
            | "trait"
            | "match"
            | "use"
            | "mod"
            | "async"
            | "await"
            | "return"
            | "if"
            | "else"
            | "for"
            | "while"
            | "loop"
            | "break"
            | "continue"
            | "def"
            | "class"
            | "import"
            | "from"
            | "with"
            | "try"
            | "except"
            | "raise"
            | "yield"
            | "const"
            | "var"
            | "function"
            | "export"
            | "interface"
            | "type"
            | "true"
            | "false"
            | "None"
            | "null"
            | "self"
            | "Self"
            | "Ok"
            | "Err"
            | "Some"
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn markdown_stream_renders_headings_codeblocks_tables_and_inline_spans() {
        let mut r = MarkdownStreamRenderer::default();
        let lines = r.push_delta(
            "# Title\n1. Use `cargo test` for **fast** check\n| col | val |\n|---|---|\n| a | 1 |\n```rust\nfn main() { let x = 42; // hi }\n```\ntail",
        );
        assert_eq!(lines.len(), 8);
        assert_eq!(r.pending_tail(), "tail");

        let code_line = &lines[6];
        assert!(
            code_line
                .spans
                .iter()
                .any(|s| s.content == "fn" && s.style.fg == Some(Color::LightBlue))
        );

        let flushed = r.flush();
        assert_eq!(flushed.len(), 1);
        assert_eq!(r.pending_tail(), "");
    }

    #[test]
    fn tool_end_formats_colored_apply_patch_diff() {
        let preview = vec![
            "*** Begin Patch".into(),
            "*** Update File: src/app.rs".into(),
            "@@".into(),
            "-let x = 1;".into(),
            "+let x = 2;".into(),
            "*** End Patch".into(),
        ];
        let lines = format_tool_end_lines(
            "apply_patch",
            "src/app.rs",
            false,
            14,
            "patched src/app.rs",
            &preview,
        );
        // Header + 4 visible diff lines (Begin/End Patch stripped)
        assert_eq!(lines.len(), 5);
        assert_eq!(lines[3].spans[1].style.fg, Some(Color::Red));
        assert_eq!(lines[4].spans[1].style.fg, Some(Color::Green));
    }
}
