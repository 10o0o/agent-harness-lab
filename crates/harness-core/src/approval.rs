use harness_protocol::ApprovalMode;
use std::collections::HashSet;
use tokio::sync::{mpsc, oneshot};
use tokio_util::sync::CancellationToken;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ApprovalDecision {
    AllowOnce,
    AllowAlways,
    Deny,
}

#[derive(Debug)]
pub struct ApprovalRequest {
    pub tool_name: String,
    pub summary: String,
    pub respond: oneshot::Sender<ApprovalDecision>,
}

#[derive(Debug, Default)]
pub struct ApprovalGate {
    mode: ApprovalMode,
    always_allowed: HashSet<String>,
    tx: Option<mpsc::UnboundedSender<ApprovalRequest>>,
}

impl ApprovalGate {
    pub fn new(mode: ApprovalMode) -> Self {
        Self {
            mode,
            always_allowed: HashSet::new(),
            tx: None,
        }
    }

    pub fn mode(&self) -> ApprovalMode {
        self.mode
    }

    pub fn set_mode(&mut self, mode: ApprovalMode) {
        self.mode = mode;
        self.always_allowed.clear();
    }

    pub fn set_sender(&mut self, tx: Option<mpsc::UnboundedSender<ApprovalRequest>>) {
        self.tx = tx;
    }

    pub fn needs_approval(&self, tool_name: &str) -> bool {
        if self.always_allowed.contains(tool_name) {
            return false;
        }
        match self.mode {
            ApprovalMode::FullAuto => false,
            ApprovalMode::AutoEdit => tool_name == "bash",
            ApprovalMode::Suggest => matches!(tool_name, "bash" | "apply_patch"),
        }
    }

    /// Requests interactive approval if required by the active `ApprovalMode`.
    /// Returns `Ok(true)` if approved, `Ok(false)` if denied or cancelled.
    pub async fn check(
        &mut self,
        tool_name: &str,
        summary: &str,
        cancel: CancellationToken,
    ) -> bool {
        if !self.needs_approval(tool_name) {
            return true;
        }
        let Some(tx) = &self.tx else {
            return true;
        };
        let (rtx, rrx) = oneshot::channel();
        if tx
            .send(ApprovalRequest {
                tool_name: tool_name.to_string(),
                summary: summary.to_string(),
                respond: rtx,
            })
            .is_err()
        {
            return false;
        }
        let decision = tokio::select! {
            _ = cancel.cancelled() => ApprovalDecision::Deny,
            res = rrx => res.unwrap_or(ApprovalDecision::Deny),
        };
        match decision {
            ApprovalDecision::AllowOnce => true,
            ApprovalDecision::AllowAlways => {
                self.always_allowed.insert(tool_name.to_string());
                true
            }
            ApprovalDecision::Deny => false,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn enforces_modes_and_caches_allow_always() {
        let mut gate = ApprovalGate::new(ApprovalMode::AutoEdit);
        assert!(!gate.needs_approval("read"));
        assert!(!gate.needs_approval("apply_patch"));
        assert!(gate.needs_approval("bash"));

        let (tx, mut rx) = mpsc::unbounded_channel();
        gate.set_sender(Some(tx));

        // 1. Deny blocks execution
        let h = tokio::spawn(async move {
            let req = rx.recv().await.unwrap();
            assert_eq!(req.tool_name, "bash");
            let _ = req.respond.send(ApprovalDecision::Deny);
            rx
        });
        assert!(
            !gate
                .check("bash", "rm -rf /tmp/x", CancellationToken::new())
                .await
        );
        let mut rx = h.await.unwrap();

        // 2. AllowAlways caches tool for rest of session
        let h2 = tokio::spawn(async move {
            let req = rx.recv().await.unwrap();
            let _ = req.respond.send(ApprovalDecision::AllowAlways);
        });
        assert!(
            gate.check("bash", "cargo test", CancellationToken::new())
                .await
        );
        h2.await.unwrap();
        assert!(!gate.needs_approval("bash"));

        // 3. Switching mode clears always_allowed cache
        gate.set_mode(ApprovalMode::Suggest);
        assert!(gate.needs_approval("apply_patch"));
        assert!(gate.needs_approval("bash"));
    }
}
