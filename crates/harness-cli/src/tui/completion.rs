use crate::tui::catalog::{ModelCatalog, connectable_providers};
use crate::tui::input::InputBuffer;
use crate::tui::sessions::{SessionSummary, discover_recent_sessions, sessions_root_dir};
use harness_core::AgentKernel;
use harness_protocol::ThinkingLevel;
use harness_providers::AuthStore;
use ignore::WalkBuilder;
use std::path::Path;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CompletionItem {
    pub label: String,
    pub description: String,
    pub replacement: String,
    pub auto_submit_on_enter: bool,
}

#[derive(Debug, Clone)]
pub struct CompletionPopup {
    pub title: String,
    pub items: Vec<CompletionItem>,
    pub selected: usize,
    pub replace_start: usize,
    pub replace_end: usize,
}

impl CompletionPopup {
    pub fn select_next(&mut self) {
        if !self.items.is_empty() {
            self.selected = (self.selected + 1) % self.items.len();
        }
    }

    pub fn select_prev(&mut self) {
        if !self.items.is_empty() {
            self.selected = if self.selected == 0 {
                self.items.len() - 1
            } else {
                self.selected - 1
            };
        }
    }

    pub fn selected_item(&self) -> Option<&CompletionItem> {
        self.items.get(self.selected)
    }
}

const SLASH_COMMANDS: &[(&str, &str)] = &[
    (
        "/connect",
        "Connect a provider (OAuth login or masked API key)",
    ),
    ("/disconnect", "Remove saved credentials for a provider"),
    (
        "/model",
        "Switch provider & model (model only; or `/model refresh`)",
    ),
    (
        "/thinking",
        "Adjust thinking level supported by the current model",
    ),
    (
        "/trace",
        "Toggle thinking trace visibility in chat (Ctrl+T)",
    ),
    ("/resume", "Resume a recent workspace session"),
    ("/diff", "Show colored git diff for current workspace"),
    ("/tree", "Show session branch tree"),
    ("/fork", "Fork active branch (/fork <id-prefix>)"),
    ("/compact", "Compact earlier messages to free context"),
    ("/eval", "Run isolated Claude CLI diff audit (/eval [spec])"),
    ("/skills", "List discovered SKILL.md entries"),
    (
        "/copy",
        "Copy last assistant response to clipboard (OSC 52)",
    ),
    ("/mouse", "Toggle mouse wheel capture vs native drag select"),
    ("/clear", "Clear conversation viewport (Ctrl+L)"),
    ("/help", "Show all commands and keybindings"),
    ("/quit", "Exit ah cleanly"),
];

fn describe_thinking_level(level: ThinkingLevel) -> &'static str {
    match level {
        ThinkingLevel::Off => "Disable reasoning tokens",
        ThinkingLevel::Minimal => "Minimal reasoning budget",
        ThinkingLevel::Low => "Fast low-latency reasoning",
        ThinkingLevel::Medium => "Balanced reasoning depth",
        ThinkingLevel::High => "Deep reasoning budget",
        ThinkingLevel::Xhigh => "Extra-high reasoning budget",
        ThinkingLevel::Max => "Maximum reasoning budget",
    }
}

/// Cached workspace relative file index (`.gitignore`-respecting via `ignore`).
#[derive(Debug, Default)]
pub struct FileIndex {
    files: Vec<String>,
}

impl FileIndex {
    pub fn scan(cwd: &Path) -> Self {
        let mut files = Vec::new();
        let walker = WalkBuilder::new(cwd)
            .hidden(false)
            .git_ignore(true)
            .git_global(true)
            .git_exclude(true)
            .max_depth(Some(6))
            .filter_entry(|e| {
                let name = e.file_name().to_string_lossy();
                name != ".git" && name != "target" && name != "node_modules" && name != ".venv"
            })
            .build();

        for entry in walker.flatten() {
            if entry.file_type().is_some_and(|ft| ft.is_file())
                && let Ok(rel) = entry.path().strip_prefix(cwd)
            {
                let rel_str = rel.to_string_lossy().replace('\\', "/");
                if !rel_str.is_empty() {
                    files.push(rel_str);
                    if files.len() >= 800 {
                        break;
                    }
                }
            }
        }
        files.sort();
        Self { files }
    }

    #[cfg(test)]
    pub fn from_vec(files: Vec<String>) -> Self {
        Self { files }
    }
}

pub fn compute_completion(
    input: &InputBuffer,
    kernel: &AgentKernel,
    auth: &AuthStore,
    catalog: &ModelCatalog,
    file_index: &FileIndex,
) -> Option<CompletionPopup> {
    let text = input.text();
    let before: String = text.chars().take(input.cursor()).collect();
    if before.starts_with("/resume ") {
        let sessions = discover_recent_sessions(&sessions_root_dir(), kernel.cwd(), 10);
        return compute_resume_completion(&before, input.cursor(), &sessions);
    }
    let active = kernel.active_model();
    let supported_levels = catalog.supported_thinking_levels(&active.provider, &active.model_id);
    let skills: Vec<(String, String)> = kernel
        .skills()
        .list()
        .into_iter()
        .map(|s| (s.name.clone(), s.description.clone()))
        .collect();
    compute_completion_with_state(
        input,
        catalog,
        auth,
        &active.model_id,
        &supported_levels,
        &skills,
        file_index,
    )
}

fn compute_resume_completion(
    before_cursor: &str,
    cursor: usize,
    sessions: &[SessionSummary],
) -> Option<CompletionPopup> {
    let query = before_cursor
        .strip_prefix("/resume ")
        .unwrap_or("")
        .trim()
        .to_ascii_lowercase();
    let replace_start = "/resume ".chars().count();
    let items: Vec<CompletionItem> = sessions
        .iter()
        .filter(|s| {
            query.is_empty()
                || s.short_id.to_ascii_lowercase().contains(&query)
                || s.preview.to_ascii_lowercase().contains(&query)
        })
        .take(10)
        .map(|s| CompletionItem {
            label: format!("{} ({}m)", s.short_id, s.message_count),
            description: format!("{} · {}", s.created_label, s.preview),
            replacement: s.short_id.clone(),
            auto_submit_on_enter: true,
        })
        .collect();
    if items.is_empty() {
        return None;
    }
    Some(CompletionPopup {
        title: "Recent Sessions (↑↓ move · Enter resume)".into(),
        items,
        selected: 0,
        replace_start,
        replace_end: cursor,
    })
}

pub fn compute_completion_with_state(
    input: &InputBuffer,
    catalog: &ModelCatalog,
    auth: &AuthStore,
    active_model_id: &str,
    supported_thinking: &[ThinkingLevel],
    skills: &[(String, String)],
    file_index: &FileIndex,
) -> Option<CompletionPopup> {
    let text = input.text();
    let cursor = input.cursor();
    let before_cursor: String = text.chars().take(cursor).collect();

    // 0a. `/connect <provider>` completion
    if let Some(rest) = before_cursor.strip_prefix("/connect ") {
        let q = rest.trim().to_ascii_lowercase();
        let replace_start = "/connect ".chars().count();
        let items: Vec<CompletionItem> = connectable_providers()
            .into_iter()
            .filter(|p| {
                q.is_empty() || p.id.contains(&q) || p.label.to_ascii_lowercase().contains(&q)
            })
            .map(|p| {
                let status = if auth.is_connected(&p.id) {
                    "● connected"
                } else {
                    "○ not connected"
                };
                CompletionItem {
                    label: p.id.clone(),
                    description: format!("{status} · {} ({})", p.label, p.auth_hint),
                    replacement: p.id,
                    auto_submit_on_enter: true,
                }
            })
            .collect();
        if !items.is_empty() {
            return Some(CompletionPopup {
                title: "Connect Provider (↑↓ move · Enter connect)".into(),
                items,
                selected: 0,
                replace_start,
                replace_end: cursor,
            });
        }
        return None;
    }

    // 0b. `/disconnect <provider>` completion
    if let Some(rest) = before_cursor.strip_prefix("/disconnect ") {
        let q = rest.trim().to_ascii_lowercase();
        let replace_start = "/disconnect ".chars().count();
        let items: Vec<CompletionItem> = connectable_providers()
            .into_iter()
            .filter(|p| auth.is_connected(&p.id) && (q.is_empty() || p.id.contains(&q)))
            .map(|p| CompletionItem {
                label: p.id.clone(),
                description: format!("Remove saved credentials for {}", p.label),
                replacement: p.id,
                auto_submit_on_enter: true,
            })
            .collect();
        if !items.is_empty() {
            return Some(CompletionPopup {
                title: "Disconnect Provider (↑↓ move · Enter remove)".into(),
                items,
                selected: 0,
                replace_start,
                replace_end: cursor,
            });
        }
        return None;
    }

    // 0c. `/thinking <level>` or `/effort <level>` — ONLY levels supported by active model!
    if let Some((prefix, rest)) = before_cursor
        .strip_prefix("/thinking ")
        .map(|r| ("/thinking ", r))
        .or_else(|| {
            before_cursor
                .strip_prefix("/effort ")
                .map(|r| ("/effort ", r))
        })
    {
        let query = rest.trim().to_ascii_lowercase();
        let replace_start = prefix.chars().count();
        if supported_thinking.is_empty() {
            return Some(CompletionPopup {
                title: format!("Thinking ({active_model_id}: not supported)"),
                items: vec![CompletionItem {
                    label: "off".into(),
                    description: "This model does not support adjustable thinking".into(),
                    replacement: "off".into(),
                    auto_submit_on_enter: true,
                }],
                selected: 0,
                replace_start,
                replace_end: cursor,
            });
        }
        let items: Vec<CompletionItem> = supported_thinking
            .iter()
            .filter(|lvl| query.is_empty() || lvl.as_str().starts_with(&query))
            .map(|&lvl| CompletionItem {
                label: lvl.as_str().to_string(),
                description: describe_thinking_level(lvl).to_string(),
                replacement: lvl.as_str().to_string(),
                auto_submit_on_enter: true,
            })
            .collect();
        if !items.is_empty() {
            return Some(CompletionPopup {
                title: format!("Thinking for {active_model_id} (↑↓ move · Enter apply)"),
                items,
                selected: 0,
                replace_start,
                replace_end: cursor,
            });
        }
        return None;
    }

    // 1. `/model <provider>/<model>` — pure model selection (no `#thinking` clutter!)
    if let Some(rest) = before_cursor.strip_prefix("/model ") {
        let query = rest.trim();
        let q_lower = query.to_ascii_lowercase();
        let replace_start = "/model ".chars().count();

        // Step 1: Empty query -> ordered Providers (connected first) + refresh option
        if q_lower.is_empty() {
            let mut items: Vec<CompletionItem> = catalog
                .ordered_providers(auth)
                .into_iter()
                .map(|(p, connected, count)| {
                    let badge = if connected {
                        "● connected"
                    } else {
                        "○ /connect"
                    };
                    CompletionItem {
                        label: format!("{}/", p.id),
                        description: format!("{badge} · {} ({count} models)", p.label),
                        replacement: format!("{}/", p.id),
                        auto_submit_on_enter: false,
                    }
                })
                .collect();
            items.push(CompletionItem {
                label: "refresh".into(),
                description: "Fetch latest public models & pricing now".into(),
                replacement: "refresh".into(),
                auto_submit_on_enter: true,
            });
            return Some(CompletionPopup {
                title: "Step 1/2: Provider (↑↓ move · Enter open models)".into(),
                items,
                selected: 0,
                replace_start,
                replace_end: cursor,
            });
        }

        // Step 2: `<provider>/<subquery>` -> pure models inside that provider
        if let Some((prov_prefix, model_q)) = q_lower.split_once('/') {
            let matching_models: Vec<CompletionItem> = catalog
                .models
                .iter()
                .filter(|m| {
                    m.provider == prov_prefix
                        && (model_q.is_empty() || m.model_id.to_ascii_lowercase().contains(model_q))
                })
                .take(40)
                .map(|m| CompletionItem {
                    label: m.model_id.clone(),
                    description: m.format_note(),
                    replacement: m.canonical_key(),
                    auto_submit_on_enter: true,
                })
                .collect();
            if !matching_models.is_empty() {
                let total = matching_models.len();
                return Some(CompletionPopup {
                    title: format!(
                        "Step 2/2: {prov_prefix} ({total} models · ↑↓ scroll · Enter switch)"
                    ),
                    items: matching_models,
                    selected: 0,
                    replace_start,
                    replace_end: cursor,
                });
            }
        }

        // Check `refresh` subcommand match
        if "refresh".starts_with(&q_lower) {
            return Some(CompletionPopup {
                title: "Model Catalog Action".into(),
                items: vec![CompletionItem {
                    label: "refresh".into(),
                    description: "Fetch latest models from models.dev & connected APIs".into(),
                    replacement: "refresh".into(),
                    auto_submit_on_enter: true,
                }],
                selected: 0,
                replace_start,
                replace_end: cursor,
            });
        }

        // Match provider prefix first, then direct model substring search
        let matching_providers: Vec<CompletionItem> = catalog
            .ordered_providers(auth)
            .into_iter()
            .filter(|(p, _, _)| p.id.starts_with(&q_lower))
            .map(|(p, connected, count)| {
                let badge = if connected {
                    "● connected"
                } else {
                    "○ /connect"
                };
                CompletionItem {
                    label: format!("{}/", p.id),
                    description: format!("{badge} · {} ({count} models)", p.label),
                    replacement: format!("{}/", p.id),
                    auto_submit_on_enter: false,
                }
            })
            .collect();
        if !matching_providers.is_empty() {
            return Some(CompletionPopup {
                title: "Step 1/2: Provider (↑↓ move · Enter open models)".into(),
                items: matching_providers,
                selected: 0,
                replace_start,
                replace_end: cursor,
            });
        }

        let direct_models: Vec<CompletionItem> = catalog
            .models
            .iter()
            .filter(|m| m.canonical_key().to_ascii_lowercase().contains(&q_lower))
            .take(25)
            .map(|m| CompletionItem {
                label: m.canonical_key(),
                description: m.format_note(),
                replacement: m.canonical_key(),
                auto_submit_on_enter: true,
            })
            .collect();
        if !direct_models.is_empty() {
            return Some(CompletionPopup {
                title: format!(
                    "Matching Models ({} · ↑↓ scroll · Enter switch)",
                    direct_models.len()
                ),
                items: direct_models,
                selected: 0,
                replace_start,
                replace_end: cursor,
            });
        }
        return None;
    }

    let (tok_start, tok_end, tok) = input.token_before_cursor()?;

    // 2. `/skill:<query>` completion
    if let Some(skill_query) = tok.strip_prefix("/skill:") {
        let q = skill_query.to_ascii_lowercase();
        let items: Vec<CompletionItem> = skills
            .iter()
            .filter(|(name, _)| q.is_empty() || name.to_ascii_lowercase().contains(&q))
            .take(12)
            .map(|(name, desc)| CompletionItem {
                label: format!("/skill:{name}"),
                description: truncate_desc(desc, 48),
                replacement: format!("/skill:{name} "),
                auto_submit_on_enter: false,
            })
            .collect();
        if !items.is_empty() {
            return Some(CompletionPopup {
                title: "Skills (↑↓ move · Tab/Enter fill)".into(),
                items,
                selected: 0,
                replace_start: tok_start,
                replace_end: tok_end,
            });
        }
        return None;
    }

    // 3. Top-level `/` slash command completion
    if tok_start == 0 && tok.starts_with('/') {
        let q = tok.to_ascii_lowercase();
        let mut items: Vec<CompletionItem> = SLASH_COMMANDS
            .iter()
            .filter(|(cmd, _)| cmd.starts_with(&q))
            .map(|(cmd, desc)| {
                let needs_arg = matches!(
                    *cmd,
                    "/connect"
                        | "/disconnect"
                        | "/model"
                        | "/thinking"
                        | "/resume"
                        | "/fork"
                        | "/eval"
                );
                CompletionItem {
                    label: (*cmd).to_string(),
                    description: (*desc).to_string(),
                    replacement: if needs_arg {
                        format!("{cmd} ")
                    } else {
                        (*cmd).to_string()
                    },
                    auto_submit_on_enter: !needs_arg,
                }
            })
            .collect();
        if "/skill:".starts_with(&q) && !skills.is_empty() {
            items.push(CompletionItem {
                label: "/skill:".into(),
                description: "Invoke a discovered SKILL.md".into(),
                replacement: "/skill:".into(),
                auto_submit_on_enter: false,
            });
        }
        if !items.is_empty() {
            return Some(CompletionPopup {
                title: "Commands (↑↓ move · Enter run/select · Tab fill)".into(),
                items,
                selected: 0,
                replace_start: tok_start,
                replace_end: tok_end,
            });
        }
        return None;
    }

    // 4. `@<path>` workspace file mention completion
    if let Some(file_query) = tok.strip_prefix('@') {
        let q = file_query.to_ascii_lowercase();
        let mut scored: Vec<(usize, &String)> = file_index
            .files
            .iter()
            .filter_map(|path| {
                if q.is_empty() {
                    return Some((0, path));
                }
                let lower = path.to_ascii_lowercase();
                if lower.starts_with(&q) {
                    Some((0, path))
                } else if lower.contains(&q) {
                    Some((1, path))
                } else {
                    None
                }
            })
            .collect();
        scored.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| a.1.len().cmp(&b.1.len())));
        let items: Vec<CompletionItem> = scored
            .into_iter()
            .take(12)
            .map(|(_, path)| CompletionItem {
                label: format!("@{path}"),
                description: "file".into(),
                replacement: format!("@{path} "),
                auto_submit_on_enter: false,
            })
            .collect();
        if !items.is_empty() {
            return Some(CompletionPopup {
                title: "Files (↑↓ move · Tab/Enter insert)".into(),
                items,
                selected: 0,
                replace_start: tok_start,
                replace_end: tok_end,
            });
        }
    }

    None
}

fn truncate_desc(s: &str, max_chars: usize) -> String {
    let mut chars = s.chars();
    let head: String = chars.by_ref().take(max_chars).collect();
    if chars.next().is_some() {
        format!("{head}…")
    } else {
        head
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use harness_protocol::CatalogConfig;

    #[test]
    fn separates_pure_model_picker_from_per_model_thinking_picker() {
        let tmp = tempfile::tempdir().unwrap();
        let auth = AuthStore::new(tmp.path().join("auth.json"));
        let cat = ModelCatalog::load_local(&CatalogConfig::default(), false);
        let skills = vec![(
            "diagnosing-bugs".to_string(),
            "4-step debugging".to_string(),
        )];
        let files = FileIndex::from_vec(vec!["Cargo.toml".into()]);

        // `/model openai-codex/` shows pure model IDs without `#medium` suffix
        let mut buf = InputBuffer::default();
        buf.insert_str("/model openai-codex/");
        let pop = compute_completion_with_state(
            &buf,
            &cat,
            &auth,
            "gpt-6.2-sol",
            &cat.supported_thinking_levels("openai-codex", "gpt-6.2-sol"),
            &skills,
            &files,
        )
        .unwrap();
        assert!(pop.items.iter().all(|i| !i.label.contains('#')));
        assert!(pop.items.iter().any(|i| i.label == "gpt-6.2-sol"));
        assert!(pop.items.iter().any(|i| i.label == "gpt-6.1-terra"));

        // `/thinking ` for deepseek-v4.1-flash shows ONLY off/low/medium/high (no xhigh/max)
        buf.clear();
        buf.insert_str("/thinking ");
        let ds_levels = cat.supported_thinking_levels("opencode-go", "deepseek-v4.1-flash");
        let pop = compute_completion_with_state(
            &buf,
            &cat,
            &auth,
            "deepseek-v4.1-flash",
            &ds_levels,
            &skills,
            &files,
        )
        .unwrap();
        let labels: Vec<&str> = pop.items.iter().map(|i| i.label.as_str()).collect();
        assert_eq!(labels, vec!["off", "low", "medium", "high"]);

        // `/thinking ` for openai-codex/gpt-6.3-astra shows low..max (no off)
        let codex_levels = cat.supported_thinking_levels("openai-codex", "gpt-6.3-astra");
        let pop = compute_completion_with_state(
            &buf,
            &cat,
            &auth,
            "gpt-6.3-astra",
            &codex_levels,
            &skills,
            &files,
        )
        .unwrap();
        let labels: Vec<&str> = pop.items.iter().map(|i| i.label.as_str()).collect();
        assert!(labels.contains(&"xhigh") && labels.contains(&"max"));
        assert!(!labels.contains(&"off"));
    }
}
