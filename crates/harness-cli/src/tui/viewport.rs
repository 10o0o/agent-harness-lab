use crate::tui::completion::CompletionPopup;
use crate::tui::input::InputBuffer;
use crate::tui::suggestions::SuggestionPicker;
use anyhow::Result;
use crossterm::terminal::{BeginSynchronizedUpdate, EndSynchronizedUpdate};
use ratatui::Terminal;
use ratatui::layout::{Constraint, Direction, Layout, Rect};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{
    Block, BorderType, Borders, Paragraph, Scrollbar, ScrollbarOrientation, ScrollbarState,
};
use std::io;
use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

/// Modern muted TrueColor palette (transparent terminal background preserved).
pub mod theme {
    use ratatui::style::Color;

    pub const ACCENT: Color = Color::Rgb(56, 189, 248); // Sky 400
    pub const AMBER: Color = Color::Rgb(251, 191, 36); // Amber 400
    pub const GREEN: Color = Color::Rgb(74, 222, 128); // Green 400
    pub const RED: Color = Color::Rgb(248, 113, 113); // Red 400
    pub const PURPLE: Color = Color::Rgb(192, 132, 252); // Purple 400
    pub const TEXT: Color = Color::Rgb(226, 232, 240); // Slate 200
    pub const MUTED: Color = Color::Rgb(148, 163, 184); // Slate 400
    pub const DIM: Color = Color::Rgb(100, 116, 139); // Slate 500
    pub const BORDER: Color = Color::Rgb(71, 85, 105); // Slate 600
    pub const SEL_BG: Color = Color::Rgb(30, 41, 59); // Slate 800
}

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
    pub status_left: String,
    pub status_right: String,
    pub status_warn: bool,
    pub busy: bool,
    pub queued_count: usize,
    pub spinner_tick: usize,
    pub live_headline: String,
    pub live_preview: &'a [Line<'static>],
    pub live_tail: String,
    pub input: &'a InputBuffer,
    pub secret_prompt_provider: Option<&'a str>,
    pub completion: Option<&'a CompletionPopup>,
    pub suggestions: Option<&'a SuggestionPicker>,
    pub pending_approval: Option<(&'a str, &'a str)>,
}

pub fn draw_screen<B: ratatui::backend::Backend>(
    terminal: &mut Terminal<B>,
    transcript: &mut Transcript,
    state: &ScreenState<'_>,
) -> Result<()> {
    let _ = crossterm::execute!(io::stdout(), BeginSynchronizedUpdate);
    let res = terminal.draw(|frame| {
        let area = frame.area();
        if area.height < 9 || area.width < 24 {
            let msg = Paragraph::new("Terminal too small (min 24x9)")
                .style(Style::default().fg(theme::MUTED));
            frame.render_widget(msg, area);
            return;
        }

        // Inner width accounting for 1-col horizontal padding, borders, and `❯ ` prefix (2 cols).
        let padded_width = area.width.saturating_sub(2).max(10);
        let input_text_width = padded_width.saturating_sub(4).max(4);
        let (_, _, visual_input_rows) = state.input.visual_cursor_and_rows(input_text_width);
        let max_rows = if state.busy { 4 } else { 6 };
        let input_box_height = visual_input_rows.clamp(1, max_rows) + 2;

        let pop_height = if !state.busy {
            if let Some(pop) = state.completion {
                (pop.items.len() as u16).clamp(1, 7) + 2
            } else if let Some(sug) = state.suggestions {
                (sug.options.len() as u16).clamp(1, 6) + 2
            } else {
                0
            }
        } else {
            0
        };

        let approval_height = if state.pending_approval.is_some() {
            5u16
        } else {
            0u16
        };
        let activity_height = if state.busy && approval_height == 0 {
            1u16
        } else {
            0u16
        };

        let mut constraints = vec![
            Constraint::Length(1), // clean top header bar (transparent bg)
            Constraint::Length(1), // subtle hairline separator
            Constraint::Min(3),    // scrollable transcript + scrollbar
        ];
        if activity_height > 0 {
            constraints.push(Constraint::Length(activity_height));
        }
        if approval_height > 0 {
            constraints.push(Constraint::Length(approval_height));
        }
        if pop_height > 0 {
            constraints.push(Constraint::Length(pop_height));
        }
        constraints.push(Constraint::Length(input_box_height)); // rounded prompt input
        constraints.push(Constraint::Length(1)); // clean bottom meta bar

        let chunks = Layout::default()
            .direction(Direction::Vertical)
            .constraints(constraints)
            .split(area);

        let mut idx = 0usize;
        render_header_bar(
            frame,
            inset_h(chunks[idx], 1),
            &state.header_model,
            &state.header_thinking,
            state.header_thinking_supported,
            &state.header_right,
        );
        idx += 1;

        render_hairline(frame, inset_h(chunks[idx], 1));
        idx += 1;

        render_transcript(
            frame,
            inset_h(chunks[idx], 1),
            transcript,
            state.busy,
            state.live_preview,
            &state.live_tail,
        );
        idx += 1;

        if activity_height > 0 {
            render_activity_bar(
                frame,
                inset_h(chunks[idx], 1),
                state.spinner_tick,
                &state.live_headline,
                state.queued_count,
            );
            idx += 1;
        }

        if let Some((tool_name, summary)) = state.pending_approval {
            render_approval_card(frame, inset_h(chunks[idx], 1), tool_name, summary);
            idx += 1;
        }

        if pop_height > 0 {
            if let Some(pop) = state.completion {
                render_completion_popup(frame, inset_h(chunks[idx], 1), pop);
            } else if let Some(sug) = state.suggestions {
                render_suggestion_picker(frame, inset_h(chunks[idx], 1), sug);
            }
            idx += 1;
        }

        render_prompt_box(
            frame,
            inset_h(chunks[idx], 1),
            state.input,
            state.busy,
            state.queued_count,
            state.secret_prompt_provider,
        );
        idx += 1;

        render_footer_bar(
            frame,
            inset_h(chunks[idx], 1),
            &state.status_left,
            &state.status_right,
            state.busy,
            state.status_warn,
        );
    });
    let _ = crossterm::execute!(io::stdout(), EndSynchronizedUpdate);
    res?;
    Ok(())
}

fn inset_h(area: Rect, pad: u16) -> Rect {
    if area.width <= pad * 2 + 4 {
        return area;
    }
    Rect {
        x: area.x + pad,
        y: area.y,
        width: area.width - pad * 2,
        height: area.height,
    }
}

fn render_hairline(frame: &mut ratatui::Frame<'_>, area: Rect) {
    let line = "─".repeat(area.width as usize);
    frame.render_widget(
        Paragraph::new(Line::from(Span::styled(
            line,
            Style::default().fg(theme::BORDER),
        ))),
        area,
    );
}

fn render_header_bar(
    frame: &mut ratatui::Frame<'_>,
    area: Rect,
    model_label: &str,
    thinking_label: &str,
    thinking_supported: bool,
    right: &str,
) {
    let total_w = area.width as usize;
    let brand = "ah";
    let sep = " · ";
    let th_style = if thinking_supported {
        Style::default()
            .fg(theme::AMBER)
            .add_modifier(Modifier::BOLD)
    } else {
        Style::default().fg(theme::DIM)
    };

    // Always prioritize model + thinking; truncate right repo label gracefully with `…` if narrow.
    let left_prefix_w = brand.width() + sep.width();
    let th_w = sep.width() + thinking_label.width();
    let max_model_w = total_w.saturating_sub(left_prefix_w + th_w).max(8);
    let model_fit = truncate_to_width(model_label.trim(), max_model_w);

    let mut spans = vec![
        Span::styled(
            brand,
            Style::default()
                .fg(theme::ACCENT)
                .add_modifier(Modifier::BOLD),
        ),
        Span::styled(sep, Style::default().fg(theme::DIM)),
        Span::styled(
            model_fit.clone(),
            Style::default()
                .fg(theme::TEXT)
                .add_modifier(Modifier::BOLD),
        ),
        Span::styled(sep, Style::default().fg(theme::DIM)),
        Span::styled(thinking_label.trim().to_string(), th_style),
    ];

    let left_used = left_prefix_w + model_fit.width() + th_w;
    let rem = total_w.saturating_sub(left_used);
    if rem >= 6 && !right.trim().is_empty() {
        let right_fit = truncate_to_width(right.trim(), rem.saturating_sub(2));
        let pad = rem.saturating_sub(right_fit.width());
        spans.push(Span::raw(" ".repeat(pad)));
        spans.push(Span::styled(right_fit, Style::default().fg(theme::DIM)));
    }

    frame.render_widget(Paragraph::new(Line::from(spans)), area);
}

fn render_transcript(
    frame: &mut ratatui::Frame<'_>,
    area: Rect,
    transcript: &mut Transcript,
    busy: bool,
    live_preview: &[Line<'static>],
    live_tail: &str,
) {
    let text_area = Rect {
        width: area.width.saturating_sub(2).max(1),
        ..area
    };
    let width = text_area.width as usize;
    let height = text_area.height as usize;

    let mut wrapped: Vec<Line<'static>> =
        Vec::with_capacity(transcript.lines.len() + live_preview.len() + 2);
    for line in &transcript.lines {
        wrap_styled_line(line, width, &mut wrapped);
    }
    if busy {
        for line in live_preview {
            wrap_styled_line(line, width, &mut wrapped);
        }
        if !live_tail.is_empty() {
            let live = Line::from(vec![
                Span::styled(live_tail.to_string(), Style::default().fg(theme::TEXT)),
                Span::styled("▍", Style::default().fg(theme::ACCENT)),
            ]);
            wrap_styled_line(&live, width, &mut wrapped);
        }
    }

    let total_visual_rows = wrapped.len();
    let max_scroll = total_visual_rows.saturating_sub(height);
    transcript.last_max_scroll = max_scroll;
    transcript.scroll_from_bottom = transcript.scroll_from_bottom.min(max_scroll);

    let scroll_y = max_scroll.saturating_sub(transcript.scroll_from_bottom);
    let end = (scroll_y + height).min(total_visual_rows);
    let slice: Vec<Line<'static>> = wrapped[scroll_y..end].to_vec();

    frame.render_widget(Paragraph::new(slice), text_area);

    if max_scroll > 0 {
        let mut sb_state = ScrollbarState::new(max_scroll + 1).position(scroll_y);
        let scrollbar = Scrollbar::new(ScrollbarOrientation::VerticalRight)
            .begin_symbol(None)
            .end_symbol(None)
            .track_symbol(Some("│"))
            .thumb_symbol("┃")
            .track_style(Style::default().fg(theme::BORDER))
            .thumb_style(Style::default().fg(theme::MUTED));
        frame.render_stateful_widget(scrollbar, area, &mut sb_state);
    }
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
            let cw = ch.width().unwrap_or(1);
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
    queued_count: usize,
) {
    let spinner = SPINNER_FRAMES[spinner_tick % SPINNER_FRAMES.len()];
    let mut spans = vec![
        Span::styled(
            format!("{spinner} "),
            Style::default()
                .fg(theme::AMBER)
                .add_modifier(Modifier::BOLD),
        ),
        Span::styled(
            truncate_to_width(headline, area.width.saturating_sub(18) as usize),
            Style::default().fg(theme::ACCENT),
        ),
    ];
    if queued_count > 0 {
        spans.push(Span::styled(
            format!("  · queued: {queued_count}"),
            Style::default().fg(theme::AMBER),
        ));
    }
    frame.render_widget(Paragraph::new(Line::from(spans)), area);
}

fn render_footer_bar(
    frame: &mut ratatui::Frame<'_>,
    area: Rect,
    left: &str,
    right: &str,
    busy: bool,
    warn: bool,
) {
    let total_w = area.width as usize;
    let left_color = if busy || warn {
        theme::AMBER
    } else {
        theme::MUTED
    };

    let right_w = right.width();
    let show_right = !right.is_empty() && total_w > right_w + 14;
    let max_left = if show_right {
        total_w.saturating_sub(right_w + 2)
    } else {
        total_w
    };
    let left_fit = truncate_to_width(left.trim(), max_left);

    let mut spans = vec![Span::styled(
        left_fit.clone(),
        Style::default().fg(left_color),
    )];
    if show_right {
        let pad = total_w.saturating_sub(left_fit.width() + right_w);
        spans.push(Span::raw(" ".repeat(pad)));
        spans.push(Span::styled(
            right.to_string(),
            Style::default().fg(theme::DIM),
        ));
    }
    frame.render_widget(Paragraph::new(Line::from(spans)), area);
}

fn render_approval_card(
    frame: &mut ratatui::Frame<'_>,
    area: Rect,
    tool_name: &str,
    summary: &str,
) {
    let inner_w = area.width.saturating_sub(4) as usize;
    let clean_summary = summary.replace('\n', " ↵ ");
    let lines = vec![
        Line::from(vec![
            Span::styled("  ", Style::default()),
            Span::styled(
                truncate_to_width(&clean_summary, inner_w),
                Style::default()
                    .fg(theme::TEXT)
                    .add_modifier(Modifier::BOLD),
            ),
        ]),
        Line::from(""),
        Line::from(vec![
            Span::styled("  ", Style::default()),
            Span::styled(
                "[y / Enter]",
                Style::default()
                    .fg(theme::GREEN)
                    .add_modifier(Modifier::BOLD),
            ),
            Span::styled(" Allow once   ", Style::default().fg(theme::MUTED)),
            Span::styled(
                "[a]",
                Style::default()
                    .fg(theme::ACCENT)
                    .add_modifier(Modifier::BOLD),
            ),
            Span::styled(
                " Allow always (session)   ",
                Style::default().fg(theme::MUTED),
            ),
            Span::styled(
                "[n / Esc]",
                Style::default().fg(theme::RED).add_modifier(Modifier::BOLD),
            ),
            Span::styled(" Deny", Style::default().fg(theme::MUTED)),
        ]),
    ];

    let title = format!(" Approval Required · {tool_name} ");
    let widget = Paragraph::new(lines).block(
        Block::default()
            .borders(Borders::ALL)
            .border_type(BorderType::Rounded)
            .border_style(Style::default().fg(theme::AMBER))
            .title(Span::styled(
                title,
                Style::default()
                    .fg(theme::AMBER)
                    .add_modifier(Modifier::BOLD),
            )),
    );
    frame.render_widget(widget, area);
}

fn render_completion_popup(frame: &mut ratatui::Frame<'_>, area: Rect, pop: &CompletionPopup) {
    let inner_w = area.width.saturating_sub(2) as usize;
    let visible_slots = area.height.saturating_sub(2).max(1) as usize;
    let start = if pop.selected >= visible_slots {
        pop.selected + 1 - visible_slots
    } else {
        0
    };
    let end = (start + visible_slots).min(pop.items.len());

    // Dynamic column width based on visible labels (prevents wasted padding & text clipping).
    let max_label_w = pop.items[start..end]
        .iter()
        .map(|i| i.label.width())
        .max()
        .unwrap_or(10)
        .clamp(10, (inner_w / 2).clamp(10, 34));

    let lines: Vec<Line<'_>> = pop.items[start..end]
        .iter()
        .enumerate()
        .map(|(offset, item)| {
            let idx = start + offset;
            let selected = idx == pop.selected;
            let row_bg = if selected {
                theme::SEL_BG
            } else {
                Color::Reset
            };

            let bar_span = if selected {
                Span::styled(
                    "▎",
                    Style::default()
                        .fg(theme::ACCENT)
                        .bg(row_bg)
                        .add_modifier(Modifier::BOLD),
                )
            } else {
                Span::styled(" ", Style::default().bg(row_bg))
            };

            let active_span = if item.is_active {
                Span::styled(
                    "● ",
                    Style::default()
                        .fg(theme::GREEN)
                        .bg(row_bg)
                        .add_modifier(Modifier::BOLD),
                )
            } else {
                Span::styled("  ", Style::default().bg(row_bg))
            };

            let label_fit = pad_or_truncate(&item.label, max_label_w);
            let label_style = if selected {
                Style::default()
                    .fg(theme::TEXT)
                    .bg(row_bg)
                    .add_modifier(Modifier::BOLD)
            } else if item.is_active {
                Style::default()
                    .fg(theme::ACCENT)
                    .bg(row_bg)
                    .add_modifier(Modifier::BOLD)
            } else {
                Style::default().fg(theme::ACCENT).bg(row_bg)
            };

            let prefix_used = 1 + 2 + max_label_w + 2; // bar + active + label + gap
            let desc_budget = inner_w.saturating_sub(prefix_used);
            let desc_fit = truncate_to_width(&item.description, desc_budget);
            let desc_pad = desc_budget.saturating_sub(desc_fit.width());
            let desc_style = Style::default()
                .fg(if selected { theme::TEXT } else { theme::DIM })
                .bg(row_bg);

            Line::from(vec![
                bar_span,
                active_span,
                Span::styled(label_fit, label_style),
                Span::styled("  ", Style::default().bg(row_bg)),
                Span::styled(desc_fit, desc_style),
                Span::styled(" ".repeat(desc_pad), Style::default().bg(row_bg)),
            ])
        })
        .collect();

    let count_hint = if pop.items.len() > visible_slots {
        format!(" {}/{} ", pop.selected + 1, pop.items.len())
    } else {
        String::new()
    };
    let title = format!(" {} {count_hint}", pop.title);

    let widget = Paragraph::new(lines).block(
        Block::default()
            .borders(Borders::ALL)
            .border_type(BorderType::Rounded)
            .border_style(Style::default().fg(theme::BORDER))
            .title(Span::styled(title, Style::default().fg(theme::MUTED))),
    );
    frame.render_widget(widget, area);
}

fn render_suggestion_picker(frame: &mut ratatui::Frame<'_>, area: Rect, sug: &SuggestionPicker) {
    let inner_w = area.width.saturating_sub(2) as usize;
    let visible_slots = area.height.saturating_sub(2).max(1) as usize;
    let start = if sug.selected >= visible_slots {
        sug.selected + 1 - visible_slots
    } else {
        0
    };
    let end = (start + visible_slots).min(sug.options.len());

    let max_label_w = sug.options[start..end]
        .iter()
        .map(|o| o.label.width())
        .max()
        .unwrap_or(10)
        .clamp(10, (inner_w / 2).clamp(10, 32));

    let lines: Vec<Line<'_>> = sug.options[start..end]
        .iter()
        .enumerate()
        .map(|(offset, opt)| {
            let idx = start + offset;
            let selected = idx == sug.selected;
            let row_bg = if selected {
                theme::SEL_BG
            } else {
                Color::Reset
            };

            let bar_span = if selected {
                Span::styled(
                    "▎ ",
                    Style::default()
                        .fg(theme::AMBER)
                        .bg(row_bg)
                        .add_modifier(Modifier::BOLD),
                )
            } else {
                Span::styled("  ", Style::default().bg(row_bg))
            };

            let label_fit = pad_or_truncate(&opt.label, max_label_w);
            let label_style = if selected {
                Style::default()
                    .fg(theme::TEXT)
                    .bg(row_bg)
                    .add_modifier(Modifier::BOLD)
            } else {
                Style::default().fg(theme::AMBER).bg(row_bg)
            };

            let prefix_used = 2 + max_label_w + 2;
            let detail_budget = inner_w.saturating_sub(prefix_used);
            let detail_fit = truncate_to_width(&opt.detail, detail_budget);
            let detail_pad = detail_budget.saturating_sub(detail_fit.width());
            let detail_style = Style::default()
                .fg(if selected { theme::TEXT } else { theme::DIM })
                .bg(row_bg);

            Line::from(vec![
                bar_span,
                Span::styled(label_fit, label_style),
                Span::styled("  ", Style::default().bg(row_bg)),
                Span::styled(detail_fit, detail_style),
                Span::styled(" ".repeat(detail_pad), Style::default().bg(row_bg)),
            ])
        })
        .collect();

    let title = format!(
        " {} · ↑↓ move · Enter send · Tab edit · Esc dismiss ",
        sug.title
    );
    let widget = Paragraph::new(lines).block(
        Block::default()
            .borders(Borders::ALL)
            .border_type(BorderType::Rounded)
            .border_style(Style::default().fg(theme::AMBER))
            .title(Span::styled(
                truncate_to_width(&title, inner_w),
                Style::default().fg(theme::AMBER),
            )),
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
    let inner_width = area.width.saturating_sub(2).max(4);
    let inner_height = area.height.saturating_sub(2).max(1);

    if let Some(prov) = secret_prompt_provider {
        let masked_len = input.text().chars().count();
        let masked = "•".repeat(masked_len);
        let title = format!(" Connect {prov} · paste API key (Enter save · Esc cancel) ");
        let body = if masked_len == 0 {
            Line::from(vec![
                Span::styled(
                    "❯ ",
                    Style::default()
                        .fg(theme::PURPLE)
                        .add_modifier(Modifier::BOLD),
                ),
                Span::styled(
                    "Paste secret key (masked)…",
                    Style::default().fg(theme::DIM),
                ),
            ])
        } else {
            Line::from(vec![
                Span::styled(
                    "❯ ",
                    Style::default()
                        .fg(theme::PURPLE)
                        .add_modifier(Modifier::BOLD),
                ),
                Span::styled(masked, Style::default().fg(theme::TEXT)),
            ])
        };
        let prompt_widget = Paragraph::new(body).block(
            Block::default()
                .borders(Borders::ALL)
                .border_type(BorderType::Rounded)
                .border_style(Style::default().fg(theme::PURPLE))
                .title(Span::styled(title, Style::default().fg(theme::PURPLE))),
        );
        frame.render_widget(prompt_widget, area);
        let col = (masked_len as u16).min(inner_width.saturating_sub(3));
        frame.set_cursor_position((area.x.saturating_add(3).saturating_add(col), area.y + 1));
        return;
    }

    let text_width = inner_width.saturating_sub(2).max(1);
    let (cursor_row, cursor_col, _total_rows) = input.visual_cursor_and_rows(text_width);
    let scroll_y = cursor_row.saturating_sub(inner_height.saturating_sub(1));

    let border_color = if busy { theme::AMBER } else { theme::BORDER };
    let prompt_color = if busy { theme::AMBER } else { theme::ACCENT };

    let mut block = Block::default()
        .borders(Borders::ALL)
        .border_type(BorderType::Rounded)
        .border_style(Style::default().fg(border_color));
    if busy {
        let q = if queued_count > 0 {
            format!(" · queued: {queued_count}")
        } else {
            String::new()
        };
        block = block.title(Span::styled(
            format!(" Type-ahead{q} "),
            Style::default().fg(theme::AMBER),
        ));
    }

    let content_lines: Vec<Line<'static>> = if input.is_empty() {
        let placeholder = if busy {
            "Type next instruction & press Enter to queue…"
        } else {
            "Ask anything, / for commands, @ for files…"
        };
        vec![Line::from(vec![
            Span::styled(
                "❯ ",
                Style::default()
                    .fg(prompt_color)
                    .add_modifier(Modifier::BOLD),
            ),
            Span::styled(
                truncate_to_width(placeholder, text_width as usize),
                Style::default().fg(theme::DIM),
            ),
        ])]
    } else {
        let raw_text = input.text();
        let mut lines = Vec::new();
        for (idx, logical) in raw_text.split('\n').enumerate() {
            let prefix = if idx == 0 { "❯ " } else { "  " };
            let mut wrapped = Vec::new();
            wrap_styled_line(
                &Line::from(Span::styled(
                    logical.to_string(),
                    Style::default().fg(theme::TEXT),
                )),
                text_width as usize,
                &mut wrapped,
            );
            for (wi, mut wline) in wrapped.into_iter().enumerate() {
                let p = if idx == 0 && wi == 0 { prefix } else { "  " };
                wline.spans.insert(
                    0,
                    Span::styled(
                        p.to_string(),
                        Style::default()
                            .fg(prompt_color)
                            .add_modifier(Modifier::BOLD),
                    ),
                );
                lines.push(wline);
            }
        }
        lines
    };

    let prompt_widget = Paragraph::new(content_lines)
        .block(block)
        .scroll((scroll_y, 0));
    frame.render_widget(prompt_widget, area);

    let x = area
        .x
        .saturating_add(3) // 1 border + 2 (`❯ `)
        .saturating_add(cursor_col)
        .min(area.right().saturating_sub(2));
    let y = area
        .y
        .saturating_add(1)
        .saturating_add(cursor_row.saturating_sub(scroll_y))
        .min(area.bottom().saturating_sub(2));
    frame.set_cursor_position((x, y));
}

pub fn truncate_to_width(s: &str, max_width: usize) -> String {
    if max_width == 0 {
        return String::new();
    }
    if s.width() <= max_width {
        return s.to_string();
    }
    if max_width == 1 {
        return "…".to_string();
    }
    let target = max_width - 1;
    let mut out = String::new();
    let mut w = 0usize;
    for ch in s.chars() {
        let cw = ch.width().unwrap_or(1);
        if w + cw > target {
            break;
        }
        out.push(ch);
        w += cw;
    }
    out.push('…');
    out
}

fn pad_or_truncate(s: &str, width: usize) -> String {
    let fitted = truncate_to_width(s, width);
    let pad = width.saturating_sub(fitted.width());
    if pad > 0 {
        format!("{fitted}{}", " ".repeat(pad))
    } else {
        fitted
    }
}
