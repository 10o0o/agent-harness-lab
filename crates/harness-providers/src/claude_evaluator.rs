use crate::traits::{DelegatedEvaluator, ProviderError};
use async_trait::async_trait;
use harness_protocol::{EvalStreamEvent, EvalVerdict};
use serde_json::Value;
use std::path::Path;
use std::process::Stdio;
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::process::Command;
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

/// Sanctioned Claude Pro/Max subscription bridge via the unmodified official `claude` CLI
/// (`claude -p --output-format stream-json --permission-mode plan`).
/// Strictly isolated to independent diff evaluation (`/eval`, `--eval`) — never extracts OAuth tokens.
pub struct ClaudeCliEvaluator {
    binary: String,
    model: String,
}

impl ClaudeCliEvaluator {
    pub fn new(binary: impl Into<String>, model: impl Into<String>) -> Self {
        Self {
            binary: binary.into(),
            model: model.into(),
        }
    }

    pub fn build_eval_prompt(spec_summary: &str, git_diff: &str, verify_summary: &str) -> String {
        let diff_trimmed: String = git_diff.chars().take(48_000).collect();
        format!(
            "You are an independent, read-only senior code evaluator. Do NOT edit files.\n\
             Audit the change strictly against the spec and verification summary below.\n\
             Output concise Korean findings and end with a single verdict line: `VERDICT: PASS` or `VERDICT: FAIL`.\n\n\
             ## Spec / Task\n{spec_summary}\n\n\
             ## Verification Output\n{verify_summary}\n\n\
             ## Git Diff\n```diff\n{diff_trimmed}\n```\n"
        )
    }

    pub fn parse_verdict(raw_output: &str, model: &str) -> EvalVerdict {
        let upper = raw_output.to_ascii_uppercase();
        let passed = upper.contains("VERDICT: PASS") && !upper.contains("VERDICT: FAIL");
        let summary = raw_output
            .lines()
            .rev()
            .find(|l| !l.trim().is_empty())
            .unwrap_or("(no evaluator output)")
            .to_string();
        EvalVerdict {
            passed,
            summary,
            raw_output: raw_output.to_string(),
            model: model.to_string(),
        }
    }
}

#[async_trait]
impl DelegatedEvaluator for ClaudeCliEvaluator {
    async fn evaluate_diff(
        &self,
        cwd: &Path,
        spec_summary: &str,
        git_diff: &str,
        verify_summary: &str,
        event_tx: mpsc::UnboundedSender<EvalStreamEvent>,
        cancel: CancellationToken,
    ) -> Result<EvalVerdict, ProviderError> {
        let prompt = Self::build_eval_prompt(spec_summary, git_diff, verify_summary);
        let mut child = Command::new(&self.binary)
            .current_dir(cwd)
            .args([
                "-p",
                "--output-format",
                "stream-json",
                "--verbose",
                "--permission-mode",
                "plan",
                "--model",
                &self.model,
            ])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true)
            .spawn()
            .map_err(|e| {
                ProviderError::Transport(format!(
                    "failed to spawn official '{}' CLI (ensure `claude` is installed and signed in via `claude auth login`): {e}",
                    self.binary
                ))
            })?;

        if let Some(mut stdin) = child.stdin.take() {
            let _ = stdin.write_all(prompt.as_bytes()).await;
            let _ = stdin.shutdown().await;
        }

        let stdout = child
            .stdout
            .take()
            .ok_or_else(|| ProviderError::Transport("claude stdout unavailable".into()))?;
        let mut reader = BufReader::new(stdout).lines();
        let mut accumulated = String::new();

        loop {
            let next = tokio::select! {
                _ = cancel.cancelled() => {
                    let _ = child.kill().await;
                    return Err(ProviderError::Cancelled);
                }
                line = reader.next_line() => line.map_err(|e| ProviderError::Transport(e.to_string()))?,
            };
            let Some(line) = next else { break };
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            if let Ok(val) = serde_json::from_str::<Value>(trimmed) {
                if let Some(ev_type) = val["type"].as_str() {
                    match ev_type {
                        "assistant" => {
                            if let Some(blocks) = val["message"]["content"].as_array() {
                                for b in blocks {
                                    match b["type"].as_str().unwrap_or("") {
                                        "text" => {
                                            if let Some(t) = b["text"].as_str() {
                                                accumulated.push_str(t);
                                                accumulated.push('\n');
                                                let _ = event_tx
                                                    .send(EvalStreamEvent::Text(t.to_string()));
                                            }
                                        }
                                        "thinking" => {
                                            if let Some(t) = b["thinking"].as_str() {
                                                let _ = event_tx
                                                    .send(EvalStreamEvent::Thinking(t.to_string()));
                                            }
                                        }
                                        "tool_use" => {
                                            let name = b["name"].as_str().unwrap_or("tool");
                                            let _ = event_tx.send(EvalStreamEvent::ToolUse {
                                                name: name.to_string(),
                                                summary: b["input"].to_string(),
                                            });
                                        }
                                        _ => {}
                                    }
                                }
                            }
                        }
                        "result" => {
                            if let Some(res_text) = val["result"].as_str()
                                && accumulated.trim().is_empty()
                            {
                                accumulated.push_str(res_text);
                                let _ = event_tx.send(EvalStreamEvent::Text(res_text.to_string()));
                            }
                        }
                        _ => {}
                    }
                }
            } else {
                accumulated.push_str(trimmed);
                accumulated.push('\n');
            }
        }

        let status = child
            .wait()
            .await
            .map_err(|e| ProviderError::Transport(e.to_string()))?;
        if !status.success() && accumulated.trim().is_empty() {
            return Err(ProviderError::Transport(format!(
                "claude evaluator exited with status {status}"
            )));
        }
        Ok(Self::parse_verdict(&accumulated, &self.model))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_pass_and_fail_verdicts() {
        let ok = ClaudeCliEvaluator::parse_verdict("검토 완료: 문제 없음\nVERDICT: PASS", "opus");
        assert!(ok.passed);
        let fail =
            ClaudeCliEvaluator::parse_verdict("누락된 엣지케이스 발견\nVERDICT: FAIL", "opus");
        assert!(!fail.passed);
    }
}
