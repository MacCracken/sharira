//! Optional tracing-subscriber initialization (feature: `logging`).

use tracing_subscriber::EnvFilter;

/// Error returned by [`try_init`], e.g. when a global tracing subscriber is already set.
pub type InitError = Box<dyn std::error::Error + Send + Sync + 'static>;

/// Initialize the sharira tracing subscriber.
///
/// Reads the `SHARIRA_LOG` environment variable for filter directives
/// (e.g. `SHARIRA_LOG=debug`). Falls back to `warn` level if unset or invalid.
///
/// Does nothing if a global subscriber is already installed (for example by the
/// host application) — it never panics. Use [`try_init`] to observe that case.
pub fn init() {
    let _ = try_init();
}

/// Initialize the sharira tracing subscriber, reporting whether it was installed.
///
/// Same configuration as [`init`]. Returns an error if a global subscriber has
/// already been set.
///
/// ```
/// // The first call may succeed; any later call reports the existing subscriber.
/// let _ = sharira::logging::try_init();
/// assert!(sharira::logging::try_init().is_err());
/// ```
pub fn try_init() -> Result<(), InitError> {
    let filter = EnvFilter::try_from_env("SHARIRA_LOG").unwrap_or_else(|_| EnvFilter::new("warn"));
    tracing_subscriber::fmt().with_env_filter(filter).try_init()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn repeated_init_does_not_panic() {
        // Regression: `init()` used `.init()`, which panics when a global
        // subscriber already exists.
        init();
        init();
        assert!(try_init().is_err());
    }
}
