use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct TokenUsage {
    #[serde(default)]
    pub input: u64,
    #[serde(default)]
    pub output: u64,
    #[serde(default)]
    pub reasoning: u64,
    #[serde(default, rename = "cacheRead")]
    pub cache_read: u64,
    #[serde(default, rename = "cacheWrite")]
    pub cache_write: u64,
}

impl TokenUsage {
    pub fn total_prompt(&self) -> u64 {
        self.input + self.cache_read + self.cache_write
    }

    pub fn total(&self) -> u64 {
        self.input + self.output + self.reasoning + self.cache_read + self.cache_write
    }

    pub fn add_assign(&mut self, other: &Self) {
        self.input = self.input.saturating_add(other.input);
        self.output = self.output.saturating_add(other.output);
        self.reasoning = self.reasoning.saturating_add(other.reasoning);
        self.cache_read = self.cache_read.saturating_add(other.cache_read);
        self.cache_write = self.cache_write.saturating_add(other.cache_write);
    }
}

#[derive(Debug, Clone, Default)]
pub struct CacheMeter {
    pub turns: usize,
    pub total: TokenUsage,
    pub max_context_tokens: u64,
}

impl CacheMeter {
    pub fn record(&mut self, usage: &TokenUsage) {
        self.turns += 1;
        self.total.add_assign(usage);
        self.max_context_tokens = self.max_context_tokens.max(usage.total_prompt());
    }

    pub fn hit_rate_pct(&self) -> f64 {
        let prompt = self.total.total_prompt();
        if prompt == 0 {
            0.0
        } else {
            (self.total.cache_read as f64 / prompt as f64) * 100.0
        }
    }

    pub fn format_badge(&self) -> String {
        if self.turns == 0 {
            "cache: --".to_string()
        } else {
            format!(
                "cache: {:.1}% ({}t, peak {}k)",
                self.hit_rate_pct(),
                self.turns,
                self.max_context_tokens / 1000
            )
        }
    }
}
