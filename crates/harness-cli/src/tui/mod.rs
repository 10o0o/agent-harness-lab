mod input;

use anyhow::Result;
use crossterm::event::{
    DisableBracketedPaste, EnableBracketedPaste, Event, EventStream, KeyCode, KeyEvent,
    KeyModifiers,
};
use crossterm::terminal::{disable_raw_mode, enable_raw_mode};
use futures::StreamExt;
use harness_core::AgentKernel;
use harness_protocol::{EvalStreamEvent, StreamDelta};
use harness_providers::AuthStore;
use input::InputBuffer;
use ratatui::backend::CrosstermBackend;
use ratatui::layout::{Constraint, Direction, Layout};
use ratatui::style::{Color, Modifier, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::{Block, Borders, Paragraph, Wrap};
use ratatui::{Terminal, TerminalOptions, Viewport};
use std::io;
use std::process::Command;
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

/// `codex-tui`-inspired inline-viewport `ratatui` TUI:
/// - Keeps OS terminal native scrollback, copy-paste, and resize via `Viewport::Inline` + `insert_before`.
/// - Renders live streaming text/thinking/tools, bottom status bar (profile/model/cache%/verify),
///   and CJK-aware multiline prompt editor.
pub async fn run_inline_tui(kernel: &mut AgentKernel, auth_store: &AuthStore) -> Result<()> {
    enable_raw_mode()?;
    let mut stdout = io::stdout();
    crossterm::execute!(stdout, EnableBracketedPaste)?;
    let backend = CrosstermBackend::new(stdout);
    let mut terminal = Terminal::with_options(
        backend,
        TerminalOptions {
            viewport: Viewport::Inline(7),
        },
    )?;

    let res = tui_loop(&mut terminal, kernel, auth_store).await;

    disable_raw_mode()?;
    crossterm::execute!(terminal.backend_mut(), DisableBracketedPaste)?;
    terminal.show_cursor()?;
    println!();
    res
}

async fn tui_loop<B: ratatui::backend::Backend>(
    terminal: &mut Terminal<B>,
    kernel: &mut AgentKernel,
    _auth_store: &AuthStore,
) -> Result<()> {
    let mut input = InputBuffer::default();
    let mut status_note =
        "Ready | /model /fork /tree /compact /eval /skills /help /quit | !<cmd>".to_string();
    let mut events = EventStream::new();

    emit_history_lines(
        terminal,
        vec![
            Line::from(vec![
                Span::styled(
                    "ah ",
                    Style::default()
                        .fg(Color::Cyan)
                        .add_modifier(Modifier::BOLD),
                ),
                Span::raw(format!(
                    "profile={} | model={} | eval={}:{}",
                    kernel.route().profile_name,
                    kernel.active_model().display_with_thinking(),
                    kernel.route().evaluator_cmd,
                    kernel.route().evaluator_model
                )),
            ]),
            Line::from(Span::styled(
                "Inline viewport mode active (native terminal scrollback & mouse copy preserved).",
                Style::default().fg(Color::DarkGray),
            )),
        ],
    )?;

    loop {
        draw_viewport(terminal, kernel, &input, &status_note, false)?;

        let Some(ev_res) = events.next().await else {
            break;
        };
        let ev = ev_res?;
        match ev {
            Event::Paste(pasted) => {
                input.insert_str(&pasted);
            }
            Event::Key(key) => match handle_key(&mut input, key) {
                KeyAction::Continue => {}
                KeyAction::Quit => break,
                KeyAction::Submit(text) => {
                    let trimmed = text.trim();
                    if trimmed.is_empty() {
                        continue;
                    }
                    if trimmed == "/quit" || trimmed == "/exit" {
                        break;
                    }
                    if let Some(shell_cmd) = trimmed.strip_prefix('!') {
                        run_user_shell_escape(terminal, shell_cmd.trim())?;
                        status_note = format!("Ran shell: {}", shell_cmd.trim());
                        continue;
                    }
                    if trimmed.starts_with('/') && !trimmed.starts_with("/skill:") {
                        status_note = handle_slash_command(terminal, kernel, trimmed).await?;
                        continue;
                    }

                    emit_history_lines(
                        terminal,
                        vec![Line::from(vec![
                            Span::styled(
                                "you> ",
                                Style::default()
                                    .fg(Color::Green)
                                    .add_modifier(Modifier::BOLD),
                            ),
                            Span::raw(trimmed.to_string()),
                        ])],
                    )?;

                    status_note = "Streaming turn (Ctrl+C to cancel)...".to_string();
                    draw_viewport(terminal, kernel, &input, &status_note, true)?;

                    let cancel = CancellationToken::new();
                    let (dtx, mut drx) = mpsc::unbounded_channel();
                    let run_fut = kernel.run_prompt(trimmed, dtx, None, cancel.clone());
                    tokio::pin!(run_fut);

                    let mut line_buf = String::new();
                    let report = loop {
                        tokio::select! {
                            res = &mut run_fut => {
                                break res;
                            }
                            Some(delta) = drx.recv() => {
                                match delta {
                                    StreamDelta::TextDelta(t) => {
                                        line_buf.push_str(&t);
                                        if let Some(pos) = line_buf.rfind('\n') {
                                            let complete = line_buf[..pos].to_string();
                                            line_buf = line_buf[pos + 1..].to_string();
                                            let lines: Vec<Line> = complete.lines().map(|l| Line::from(l.to_string())).collect();
                                            emit_history_lines(terminal, lines)?;
                                        }
                                    }
                                    StreamDelta::ToolCallStart { name, .. } => {
                                        emit_history_lines(terminal, vec![Line::from(Span::styled(
                                            format!("  [tool] {name}"),
                                            Style::default().fg(Color::Yellow),
                                        ))])?;
                                    }
                                    StreamDelta::BackgroundNotice(msg) => {
                                        let first = msg.lines().next().unwrap_or("");
                                        emit_history_lines(terminal, vec![Line::from(Span::styled(
                                            format!("  [bg-push] {first}"),
                                            Style::default().fg(Color::Magenta),
                                        ))])?;
                                    }
                                    StreamDelta::Status(s) => {
                                        emit_history_lines(terminal, vec![Line::from(Span::styled(
                                            format!("  [status] {s}"),
                                            Style::default().fg(Color::DarkGray),
                                        ))])?;
                                    }
                                    _ => {}
                                }
                            }
                            Some(Ok(Event::Key(k))) = events.next() => {
                                if k.code == KeyCode::Char('c') && k.modifiers.contains(KeyModifiers::CONTROL) {
                                    cancel.cancel();
                                    emit_history_lines(terminal, vec![Line::from(Span::styled(
                                        "  [cancelling active turn...]",
                                        Style::default().fg(Color::Red),
                                    ))])?;
                                }
                            }
                        }
                    };

                    if !line_buf.is_empty() {
                        emit_history_lines(terminal, vec![Line::from(line_buf)])?;
                    }

                    match report {
                        Ok(rep) => {
                            status_note = format!(
                                "Done ({} steps, in={} cache_read={} out={})",
                                rep.telemetry.steps,
                                rep.usage.input,
                                rep.usage.cache_read,
                                rep.usage.output
                            );
                        }
                        Err(e) => {
                            emit_history_lines(
                                terminal,
                                vec![Line::from(Span::styled(
                                    format!("[error] {e}"),
                                    Style::default().fg(Color::Red),
                                ))],
                            )?;
                            status_note = format!("Error: {e}");
                        }
                    }
                }
            },
            Event::Resize(_, _) => {}
            _ => {}
        }
    }
    Ok(())
}

enum KeyAction {
    Continue,
    Quit,
    Submit(String),
}

fn handle_key(input: &mut InputBuffer, key: KeyEvent) -> KeyAction {
    if key.modifiers.contains(KeyModifiers::CONTROL) {
        match key.code {
            KeyCode::Char('c') | KeyCode::Char('d') => return KeyAction::Quit,
            KeyCode::Char('u') => {
                input.clear();
                return KeyAction::Continue;
            }
            KeyCode::Char('w') => {
                input.delete_word_backward();
                return KeyAction::Continue;
            }
            KeyCode::Char('a') => {
                input.move_home();
                return KeyAction::Continue;
            }
            KeyCode::Char('e') => {
                input.move_end();
                return KeyAction::Continue;
            }
            _ => {}
        }
    }
    match key.code {
        KeyCode::Enter => {
            if key.modifiers.contains(KeyModifiers::SHIFT)
                || key.modifiers.contains(KeyModifiers::ALT)
            {
                input.insert_char('\n');
                KeyAction::Continue
            } else {
                KeyAction::Submit(input.take_text())
            }
        }
        KeyCode::Backspace => {
            input.backspace();
            KeyAction::Continue
        }
        KeyCode::Delete => {
            input.delete();
            KeyAction::Continue
        }
        KeyCode::Left => {
            input.move_left();
            KeyAction::Continue
        }
        KeyCode::Right => {
            input.move_right();
            KeyAction::Continue
        }
        KeyCode::Home => {
            input.move_home();
            KeyAction::Continue
        }
        KeyCode::End => {
            input.move_end();
            KeyAction::Continue
        }
        KeyCode::Char(c) => {
            input.insert_char(c);
            KeyAction::Continue
        }
        _ => KeyAction::Continue,
    }
}

async fn handle_slash_command<B: ratatui::backend::Backend>(
    terminal: &mut Terminal<B>,
    kernel: &mut AgentKernel,
    cmd: &str,
) -> Result<String> {
    let mut parts = cmd.splitn(2, char::is_whitespace);
    let head = parts.next().unwrap_or("");
    let arg = parts.next().unwrap_or("").trim();

    match head {
        "/help" => {
            emit_history_lines(
                terminal,
                vec![Line::from(
                    "Commands: /model <provider/model#level> | /tree | /fork <id> | /compact | /eval [spec] | /skills | /skill:<name> | !<shell> | /quit",
                )],
            )?;
            Ok("Displayed help".into())
        }
        "/model" => {
            if arg.is_empty() {
                Ok(format!(
                    "Current model: {}",
                    kernel.active_model().display_with_thinking()
                ))
            } else {
                kernel.switch_model(arg).await?;
                Ok(format!(
                    "Switched model to {}",
                    kernel.active_model().display_with_thinking()
                ))
            }
        }
        "/tree" => {
            let summary = kernel.session().format_tree_summary();
            let lines: Vec<Line> = summary.lines().map(|l| Line::from(l.to_string())).collect();
            emit_history_lines(terminal, lines)?;
            Ok("Rendered session tree".into())
        }
        "/fork" => {
            if arg.is_empty() {
                Ok("Usage: /fork <entry-id-prefix>".into())
            } else {
                let target = kernel
                    .session()
                    .entries()
                    .iter()
                    .find(|e| e.id.starts_with(arg))
                    .map(|e| e.id.clone());
                if let Some(full_id) = target {
                    kernel.session_mut().fork_to(&full_id)?;
                    Ok(format!("Forked active branch to {}", &full_id[..8]))
                } else {
                    Ok(format!("No entry matching '{arg}'"))
                }
            }
        }
        "/compact" => {
            let dropped = kernel.compact_now(8).await?;
            Ok(format!("Compacted {dropped} earlier messages"))
        }
        "/skills" => {
            let list: Vec<Line> = kernel
                .skills()
                .list()
                .into_iter()
                .map(|s| Line::from(format!("  /skill:{} — {}", s.name, s.description)))
                .collect();
            if list.is_empty() {
                emit_history_lines(
                    terminal,
                    vec![Line::from("  (no skills found in ~/.agents/skills)")],
                )?;
            } else {
                emit_history_lines(terminal, list)?;
            }
            Ok("Listed available skills".into())
        }
        "/eval" => {
            let spec = if arg.is_empty() {
                "Audit current git diff for correctness, edge cases, and regressions."
            } else {
                arg
            };
            let (etx, mut erx) = mpsc::unbounded_channel();
            let res = kernel
                .evaluate_with_claude(spec, etx, CancellationToken::new())
                .await;
            let mut out_lines = Vec::new();
            while let Ok(ev) = erx.try_recv() {
                if let EvalStreamEvent::Text(t) = ev {
                    for l in t.lines() {
                        out_lines.push(Line::from(Span::styled(
                            format!("[claude-eval] {l}"),
                            Style::default().fg(Color::Cyan),
                        )));
                    }
                }
            }
            if !out_lines.is_empty() {
                emit_history_lines(terminal, out_lines)?;
            }
            match res {
                Ok(v) => Ok(format!(
                    "Claude eval ({}): {}",
                    v.model,
                    if v.passed { "PASS" } else { "FAIL" }
                )),
                Err(e) => Ok(format!("Claude eval error: {e}")),
            }
        }
        _ => Ok(format!("Unknown command '{head}' (try /help)")),
    }
}

fn run_user_shell_escape<B: ratatui::backend::Backend>(
    terminal: &mut Terminal<B>,
    cmd: &str,
) -> Result<()> {
    let out = Command::new("bash").args(["-c", cmd]).output()?;
    let combined = format!(
        "{}{}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    let mut lines = vec![Line::from(Span::styled(
        format!("$ {cmd} [exit={}]", out.status.code().unwrap_or(1)),
        Style::default().fg(Color::Yellow),
    ))];
    for l in combined.lines().take(30) {
        lines.push(Line::from(l.to_string()));
    }
    emit_history_lines(terminal, lines)
}

fn emit_history_lines<B: ratatui::backend::Backend>(
    terminal: &mut Terminal<B>,
    lines: Vec<Line<'_>>,
) -> Result<()> {
    if lines.is_empty() {
        return Ok(());
    }
    let height = lines.len().min(40) as u16;
    terminal.insert_before(height, |buf| {
        Paragraph::new(lines)
            .wrap(Wrap { trim: false })
            .render_ref(buf.area, buf);
    })?;
    Ok(())
}

trait RenderRefCompat {
    fn render_ref(self, area: ratatui::layout::Rect, buf: &mut ratatui::buffer::Buffer);
}

impl<'a> RenderRefCompat for Paragraph<'a> {
    fn render_ref(self, area: ratatui::layout::Rect, buf: &mut ratatui::buffer::Buffer) {
        use ratatui::widgets::Widget;
        self.render(area, buf);
    }
}

fn draw_viewport<B: ratatui::backend::Backend>(
    terminal: &mut Terminal<B>,
    kernel: &AgentKernel,
    input: &InputBuffer,
    status_note: &str,
    busy: bool,
) -> Result<()> {
    let telem = kernel.telemetry();
    let status_bar = format!(
        " {} | {} | {} | {} | shadow:{}/{} | {} ",
        kernel.route().profile_name,
        kernel.active_model().display_with_thinking(),
        kernel.cache_meter().format_badge(),
        kernel.verify_state().format_badge(),
        telem.shadow_coalesce_hits,
        telem.shadow_launches,
        status_note
    );

    let title = if busy {
        " Running (Ctrl+C cancel) "
    } else {
        " Prompt (Enter send, Shift+Enter newline) "
    };
    draw_viewport_parts(terminal, &status_bar, title, input, busy)
}

fn draw_viewport_parts<B: ratatui::backend::Backend>(
    terminal: &mut Terminal<B>,
    status_bar: &str,
    title: &str,
    input: &InputBuffer,
    busy: bool,
) -> Result<()> {
    terminal.draw(|frame| {
        let chunks = Layout::default()
            .direction(Direction::Vertical)
            .constraints([Constraint::Length(1), Constraint::Min(3)])
            .split(frame.area());

        let bar = Paragraph::new(Line::from(Span::styled(
            status_bar.to_string(),
            Style::default()
                .fg(Color::Black)
                .bg(if busy { Color::Yellow } else { Color::Cyan }),
        )));
        frame.render_widget(bar, chunks[0]);

        let prompt_widget = Paragraph::new(input.text())
            .block(Block::default().borders(Borders::ALL).title(title))
            .wrap(Wrap { trim: false });
        frame.render_widget(prompt_widget, chunks[1]);

        if !busy {
            let (row, col) = input.cursor_row_col();
            let x = chunks[1]
                .x
                .saturating_add(1)
                .saturating_add(col)
                .min(chunks[1].right().saturating_sub(2));
            let y = chunks[1]
                .y
                .saturating_add(1)
                .saturating_add(row)
                .min(chunks[1].bottom().saturating_sub(2));
            frame.set_cursor_position((x, y));
        }
    })?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use ratatui::backend::TestBackend;

    #[test]
    fn renders_inline_status_bar_and_korean_prompt_cleanly() {
        let backend = TestBackend::new(80, 6);
        let mut terminal = Terminal::new(backend).unwrap();
        let mut input = InputBuffer::default();
        input.insert_str("한글 테스트 프롬프트");
        draw_viewport_parts(
            &mut terminal,
            " canonical | openai-codex/gpt-6.2-sol#medium | cache: 94.5% | verify: ok ",
            " Prompt ",
            &input,
            false,
        )
        .unwrap();
        let buf = terminal.backend().buffer();
        // Ratatui stores a trailing blank continuation cell after each 2-column CJK glyph.
        let mut collapsed = String::new();
        let mut skip_next = false;
        for cell in &buf.content {
            if skip_next {
                skip_next = false;
                continue;
            }
            let sym = cell.symbol();
            collapsed.push_str(sym);
            if sym
                .chars()
                .next()
                .and_then(unicode_width::UnicodeWidthChar::width)
                == Some(2)
            {
                skip_next = true;
            }
        }
        assert!(collapsed.contains("cache: 94.5%"));
        assert!(collapsed.contains("한글 테스트 프롬프트"));
    }
}
