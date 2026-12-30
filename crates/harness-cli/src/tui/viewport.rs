use crate::tui::completion::CompletionPopup;
use crate::tui::input::InputBuffer;
use anyhow::Result;
use crossterm::terminal::{BeginSynchronizedUpdate, EndSynchronizedUpdate};
use ratatui::Terminal;
use ratatui::layout::{Constraint, Direction, Layout, Rect};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, Borders, Paragraph, Wrap};
use std::io;

const SPINNER_FRAMES: &[&str] = &["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];
const MAX_TRANSCRIPT_LINES: usize = 6000;

/// Scrollable in-memory transcript rendered inside the full-screen `AlternateScreen` viewport.
#[derive(Debug, Default)]
pub struct Transcript {
    lines: Vec<Line<'static>>,
    /// Distance in visual rows above the bottom (`0` = pinned to latest output).
    scroll_from_bottom: usize,
    last_max_scroll: usize,
}

impl Transcript {
    pub fn push_line(&mut self, line: Line<'static>) {
        self.lines.push(line);
        self.trim_cap();
    }

    pub fn push_lines(&mut self, lines: Vec<Line<'static>>) {
        if lines.is_empty() {
            return;
        }
        self.lines.extend(lines);
        self.trim_cap();
    }

    pub fn clear(&mut self) {
        self.lines.clear();
        self.scroll_from_bottom = 0;
        self.last_max_scroll = 0;
    }

    pub fn scroll_up(&mut self, rows: usize) {
        self.scroll_from_bottom = self
            .scroll_from_bottom
            .saturating_add(rows)
            .min(self.last_max_scroll);
    }

    pub fn scroll_down(&mut self, rows: usize) {
        self.scroll_from_bottom = self.scroll_from_bottom.saturating_sub(rows);
    }

    pub fn scroll_to_bottom(&mut self) {
        self.scroll_from_bottom = 0;
    }

    pub fn is_pinned_bottom(&self) -> bool {
        self.scroll_from_bottom == 0
    }

    pub fn scroll_badge(&self) -> String {
        if self.scroll_from_bottom == 0 {
            "bottom".to_string()
        } else {
            format!("↑{}", self.scroll_from_bottom)
        }
    }

    fn trim_cap(&mut self) {
        if self.lines.len() > MAX_TRANSCRIPT_LINES {
            let excess = self.lines.len() - MAX_TRANSCRIPT_LINES;
            self.lines.drain(..excess);
        }
    }
}

pub struct ScreenState<'a> {
    pub header_model: String,
    pub header_thinking: String,
    pub header_thinking_supported: bool,
    pub header_right: String,
    pub status_bar: String,
    pub status_warn: bool,
    pub busy: bool,
    pub queued_count: usize,
    pub spinner_tick: usize,
    pub live_headline: String,
    pub live_tail: String,
    pub hint_bar: String,
    pub input: &'a InputBuffer,
    pub secret_prompt_provider: Option<&'a str>,
    pub completion: Option<&'a CompletionPopup>,
}

pub fn draw_screen<B: ratatui::backend::Backend>(
    terminal: &mut Terminal<B>,
    transcript: &mut Transcript,
    state: &ScreenState<'_>,
) -> Result<()> {
    let _ = crossterm::execute!(io::stdout(), BeginSynchronizedUpdate);
    let res = terminal.draw(|frame| {
        let area = frame.area();
        if area.height < 8 || area.width < 20 {
            let msg = Paragraph::new("Terminal too small (min 20x8)");
            frame.render_widget(msg, area);
            return;
        }

        let input_inner_width = area.width.saturating_sub(2).max(1);
        let (_, _, visual_input_rows) = state.input.visual_cursor_and_rows(input_inner_width);
        let max_rows = if state.busy { 4 } else { 6 };
        let input_box_height = visual_input_rows.clamp(1, max_rows) + 2;

        let pop_height = if !state.busy
            && let Some(pop) = state.completion
        {
            (pop.items.len() as u16).clamp(1, 7) + 2
        } else {
            0
        };

        let activity_height = if state.busy { 1u16 } else { 0u16 };

        let mut constraints = vec![
            Constraint::Length(1), // top header bar
            Constraint::Min(3),    // scrollable transcript
        ];
        if activity_height > 0 {
            constraints.push(Constraint::Length(activity_height));
        }
        if pop_height > 0 {
            constraints.push(Constraint::Length(pop_height));
        }
        constraints.push(Constraint::Length(1)); // status bar
        constraints.push(Constraint::Length(input_box_height)); // prompt input
        constraints.push(Constraint::Length(1)); // keybinding hint bar

        let chunks = Layout::default()
            .direction(Direction::Vertical)
            .constraints(constraints)
            .split(area);

        let mut idx = 0usize;
        render_header_bar(
            frame,
            chunks[idx],
            &state.header_model,
            &state.header_thinking,
            state.header_thinking_supported,
            &state.header_right,
        );
        idx += 1;

        render_transcript(frame, chunks[idx], transcript, state.busy, &state.live_tail);
        idx += 1;

        if activity_height > 0 {
            render_activity_bar(frame, chunks[idx], state.spinner_tick, &state.live_headline);
            idx += 1;
        }

        if pop_height > 0
            && let Some(pop) = state.completion
        {
            render_completion_popup(frame, chunks[idx], pop);
            idx += 1;
        }

        render_status_bar(
            frame,
            chunks[idx],
            &state.status_bar,
            state.busy || state.status_warn,
        );
        idx += 1;

        render_prompt_box(
            frame,
            chunks[idx],
            state.input,
            state.busy,
            state.queued_count,
            state.secret_prompt_provider,
        );
        idx += 1;

        render_hint_bar(frame, chunks[idx], &state.hint_bar);
    });
    let _ = crossterm::execute!(io::stdout(), EndSynchronizedUpdate);
    res?;
    Ok(())
}

fn render_header_bar(
    frame: &mut ratatui::Frame<'_>,
    area: Rect,
    model_badge: &str,
    thinking_badge: &str,
    thinking_supported: bool,
    right: &str,
) {
    let base = Style::default()
        .fg(Color::White)
        .bg(Color::DarkGray)
        .add_modifier(Modifier::BOLD);
    let model_style = Style::default()
        .fg(Color::Black)
        .bg(Color::Cyan)
        .add_modifier(Modifier::BOLD);
    let thinking_style = if thinking_supported {
        Style::default()
            .fg(Color::Black)
            .bg(Color::Yellow)
            .add_modifier(Modifier::BOLD)
    } else {
        Style::default().fg(Color::Gray).bg(Color::DarkGray)
    };

    let mw = unicode_width::UnicodeWidthStr::width(model_badge);
    let tw = unicode_width::UnicodeWidthStr::width(thinking_badge);
    let rw = unicode_width::UnicodeWidthStr::width(right);
    let total_w = area.width as usize;

    // Model badge + separate Thinking badge always come first and are never dropped.
    let mut spans = vec![
        Span::styled(model_badge.to_string(), model_style),
        Span::styled(" ", base),
        Span::styled(thinking_badge.to_string(), thinking_style),
    ];
    let used = mw + 1 + tw;
    if used + rw <= total_w {
        let pad = total_w - used - rw;
        spans.push(Span::styled(" ".repeat(pad), base));
        spans.push(Span::styled(right.to_string(), base));
    } else if used < total_w {
        let rem = total_w - used;
        let clipped: String = right.chars().take(rem).collect();
        let cw = unicode_width::UnicodeWidthStr::width(clipped.as_str());
        spans.push(Span::styled(clipped, base));
        spans.push(Span::styled(" ".repeat(rem.saturating_sub(cw)), base));
    }

    frame.render_widget(Paragraph::new(Line::from(spans)), area);
}

fn render_transcript(
    frame: &mut ratatui::Frame<'_>,
    area: Rect,
    transcript: &mut Transcript,
    busy: bool,
    live_tail: &str,
) {
    let width = area.width.max(1) as usize;
    let height = area.height as usize;

    let mut wrapped: Vec<Line<'static>> = Vec::with_capacity(transcript.lines.len() + 2);
    for line in &transcript.lines {
        wrap_styled_line(line, width, &mut wrapped);
    }
    if busy && !live_tail.is_empty() {
        let live = Line::from(vec![
            Span::raw(live_tail.to_string()),
            Span::styled("▍", Style::default().fg(Color::Cyan)),
        ]);
        wrap_styled_line(&live, width, &mut wrapped);
    }

    let total_visual_rows = wrapped.len();
    let max_scroll = total_visual_rows.saturating_sub(height);
    transcript.last_max_scroll = max_scroll;
    transcript.scroll_from_bottom = transcript.scroll_from_bottom.min(max_scroll);

    let scroll_y = max_scroll.saturating_sub(transcript.scroll_from_bottom);
    let end = (scroll_y + height).min(total_visual_rows);
    let slice: Vec<Line<'static>> = wrapped[scroll_y..end].to_vec();

    frame.render_widget(Paragraph::new(slice), area);
}

fn wrap_styled_line(line: &Line<'_>, max_width: usize, out: &mut Vec<Line<'static>>) {
    if line.spans.is_empty() {
        out.push(Line::from(""));
        return;
    }
    let mut cur_spans: Vec<Span<'static>> = Vec::new();
    let mut cur_width: usize = 0;

    for span in &line.spans {
        let style = span.style;
        let mut chunk = String::new();
        for ch in span.content.chars() {
            let cw = unicode_width::UnicodeWidthChar::width(ch).unwrap_or(1);
            if cur_width + cw > max_width && cur_width > 0 {
                if !chunk.is_empty() {
                    cur_spans.push(Span::styled(std::mem::take(&mut chunk), style));
                }
                out.push(Line::from(std::mem::take(&mut cur_spans)));
                cur_width = 0;
            }
            chunk.push(ch);
            cur_width += cw;
        }
        if !chunk.is_empty() {
            cur_spans.push(Span::styled(chunk, style));
        }
    }
    out.push(Line::from(cur_spans));
}

fn render_activity_bar(
    frame: &mut ratatui::Frame<'_>,
    area: Rect,
    spinner_tick: usize,
    headline: &str,
) {
    let spinner = SPINNER_FRAMES[spinner_tick % SPINNER_FRAMES.len()];
    let line = Line::from(vec![
        Span::styled(
            format!(" {spinner} "),
            Style::default()
                .fg(Color::Yellow)
                .add_modifier(Modifier::BOLD),
        ),
        Span::styled(headline.to_string(), Style::default().fg(Color::Cyan)),
    ]);
    frame.render_widget(Paragraph::new(line), area);
}

fn render_status_bar(frame: &mut ratatui::Frame<'_>, area: Rect, text: &str, busy: bool) {
    let style = if busy {
        Style::default()
            .fg(Color::Black)
            .bg(Color::Yellow)
            .add_modifier(Modifier::BOLD)
    } else {
        Style::default()
            .fg(Color::Black)
            .bg(Color::Cyan)
            .add_modifier(Modifier::BOLD)
    };
    let padded = pad_to_width(text, area.width as usize);
    frame.render_widget(
        Paragraph::new(Line::from(Span::styled(padded, style))),
        area,
    );
}

fn render_hint_bar(frame: &mut ratatui::Frame<'_>, area: Rect, text: &str) {
    frame.render_widget(
        Paragraph::new(Line::from(Span::styled(
            text.to_string(),
            Style::default().fg(Color::DarkGray),
        ))),
        area,
    );
}

fn render_completion_popup(frame: &mut ratatui::Frame<'_>, area: Rect, pop: &CompletionPopup) {
    let visible_slots = area.height.saturating_sub(2).max(1) as usize;
    let start = if pop.selected >= visible_slots {
        pop.selected + 1 - visible_slots
    } else {
        0
    };
    let end = (start + visible_slots).min(pop.items.len());
    let lines: Vec<Line<'_>> = pop.items[start..end]
        .iter()
        .enumerate()
        .map(|(offset, item)| {
            let idx = start + offset;
            let selected = idx == pop.selected;
            let marker = if selected { "▸ " } else { "  " };
            let label_style = if selected {
                Style::default()
                    .fg(Color::Black)
                    .bg(Color::Cyan)
                    .add_modifier(Modifier::BOLD)
            } else {
                Style::default().fg(Color::Cyan)
            };
            let desc_style = if selected {
                Style::default().fg(Color::Black).bg(Color::Cyan)
            } else {
                Style::default().fg(Color::DarkGray)
            };
            Line::from(vec![
                Span::styled(marker, label_style),
                Span::styled(format!("{:<28} ", item.label), label_style),
                Span::styled(item.description.clone(), desc_style),
            ])
        })
        .collect();

    let widget = Paragraph::new(lines).block(
        Block::default()
            .borders(Borders::ALL)
            .border_style(Style::default().fg(Color::DarkGray))
            .title(format!(" {} ", pop.title)),
    );
    frame.render_widget(widget, area);
}

fn render_prompt_box(
    frame: &mut ratatui::Frame<'_>,
    area: Rect,
    input: &InputBuffer,
    busy: bool,
    queued_count: usize,
    secret_prompt_provider: Option<&str>,
) {
    let inner_width = area.width.saturating_sub(2).max(1);
    let inner_height = area.height.saturating_sub(2).max(1);

    if let Some(prov) = secret_prompt_provider {
        let masked_len = input.text().chars().count();
        let masked = "•".repeat(masked_len);
        let title = format!(" Connect {prov}: paste API key (masked · Enter save · Esc cancel) ");
        let prompt_widget = Paragraph::new(masked)
            .block(
                Block::default()
                    .borders(Borders::ALL)
                    .border_style(Style::default().fg(Color::Magenta))
                    .title(title),
            )
            .wrap(Wrap { trim: false });
        frame.render_widget(prompt_widget, area);
        let col = (masked_len as u16).min(inner_width.saturating_sub(1));
        frame.set_cursor_position((area.x.saturating_add(1).saturating_add(col), area.y + 1));
        return;
    }

    let (cursor_row, cursor_col, _total_rows) = input.visual_cursor_and_rows(inner_width);
    let scroll_y = cursor_row.saturating_sub(inner_height.saturating_sub(1));

    let (title, border_color) = if busy {
        let q = if queued_count > 0 {
            format!(" | queued: {queued_count}")
        } else {
            String::new()
        };
        (
            format!(" Type-ahead (Enter queue next{q} · Esc/Ctrl+C cancel) "),
            Color::Yellow,
        )
    } else {
        (
            " Prompt (Enter send · Shift+Enter newline · / commands · @ files) ".to_string(),
            Color::Blue,
        )
    };
    let prompt_widget = Paragraph::new(input.text())
        .block(
            Block::default()
                .borders(Borders::ALL)
                .border_style(Style::default().fg(border_color))
                .title(title),
        )
        .wrap(Wrap { trim: false })
        .scroll((scroll_y, 0));
    frame.render_widget(prompt_widget, area);

    let x = area
        .x
        .saturating_add(1)
        .saturating_add(cursor_col)
        .min(area.right().saturating_sub(2));
    let y = area
        .y
        .saturating_add(1)
        .saturating_add(cursor_row.saturating_sub(scroll_y))
        .min(area.bottom().saturating_sub(2));
    frame.set_cursor_position((x, y));
}

fn pad_to_width(s: &str, width: usize) -> String {
    let w = unicode_width::UnicodeWidthStr::width(s);
    if w >= width {
        s.to_string()
    } else {
        format!("{s}{}", " ".repeat(width - w))
    }
}
