use serde::{Deserialize, Serialize};
use tracing::trace;

/// Three-compartment fatigue model (Xia & Frey-Law 2008).
///
/// Motor units exist in three pools:
/// - **Resting (MR)**: available but not recruited
/// - **Active (MA)**: currently producing force
/// - **Fatigued (MF)**: exhausted, recovering
///
/// MR + MA + MF = 1.0 (conservation)
///
/// The active pool tracks the target load (activation demand, fraction of
/// maximum voluntary contraction) for as long as enough resting units remain;
/// residual capacity is MA + MR. Loads at or below `R / (F + R)` (≈ 18% MVC
/// with the default rates) are sustainable indefinitely; heavier loads fail
/// after an endurance time that falls with load (≈ 2 min at 50% MVC, ≈ 30 s at
/// 80% MVC), matching the shape of Rohmert's endurance curve.
///
/// # Usage
///
/// ```rust
/// use sharira::FatigueState;
///
/// let mut fatigue = FatigueState::fresh();
/// // Simulate 10 seconds at 80% activation, 10ms steps
/// for _ in 0..1000 {
///     fatigue.update(0.8, 0.01);
/// }
/// let capacity = fatigue.capacity();
/// assert!(capacity < 1.0); // fatigue has set in
/// assert!(fatigue.time_to_exhaustion(0.8) < 30.0); // seconds left at this load
/// ```
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FatigueState {
    /// MR: resting motor units (0-1).
    pub resting: f32,
    /// MA: active motor units (0-1).
    pub active: f32,
    /// MF: fatigued motor units (0-1).
    pub fatigued: f32,
    /// F: fatigue rate constant (1/s, typ. 0.009).
    pub fatigue_rate: f32,
    /// R: recovery rate constant (1/s, typ. 0.002).
    pub recovery_rate: f32,
}

impl FatigueState {
    /// Default fatigue rate constant F (1/s).
    pub const DEFAULT_FATIGUE_RATE: f32 = 0.009;
    /// Default recovery rate constant R (1/s).
    pub const DEFAULT_RECOVERY_RATE: f32 = 0.002;
    /// Recruitment / relaxation rate of the motor-unit controller,
    /// `L_D = L_R` in Xia & Frey-Law 2008 (1/s).
    pub const RECRUITMENT_RATE: f32 = 10.0;

    /// Fresh (unfatigued) state. All motor units resting.
    #[must_use]
    pub fn fresh() -> Self {
        Self::with_rates(Self::DEFAULT_FATIGUE_RATE, Self::DEFAULT_RECOVERY_RATE)
    }

    /// Create with custom fatigue/recovery rates (1/s).
    #[must_use]
    pub fn with_rates(fatigue_rate: f32, recovery_rate: f32) -> Self {
        Self {
            resting: 1.0,
            active: 0.0,
            fatigued: 0.0,
            fatigue_rate,
            recovery_rate,
        }
    }

    /// Advance the motor-unit pools by `dt` seconds at a target load.
    ///
    /// `activation_demand` is the target load TL as a fraction of maximum
    /// voluntary contraction (clamped 0-1; NaN = 0). Three-compartment ODE
    /// (Xia & Frey-Law 2008):
    /// ```text
    /// dMA/dt = C(t) − F·MA
    /// dMR/dt = −C(t) + R·MF
    /// dMF/dt = F·MA − R·MF
    /// ```
    /// with the recruitment controller
    /// ```text
    /// C(t) = L·(TL − MA)   while enough resting units remain (or when relaxing)
    /// C(t) = L·MR          when the resting pool is too small to reach TL
    /// ```
    /// where `L` = [`Self::RECRUITMENT_RATE`].
    ///
    /// Integrated with implicit Euler in each regime, which conserves
    /// MR + MA + MF exactly and keeps every pool in [0, 1] at any timestep.
    /// Non-positive or NaN `dt` is a no-op.
    pub fn update(&mut self, activation_demand: f32, dt: f32) {
        if dt.is_nan() || dt <= 0.0 {
            return;
        }

        let target = if activation_demand.is_nan() {
            0.0
        } else {
            activation_demand.clamp(0.0, 1.0)
        };
        let f = non_negative(self.fatigue_rate);
        let r = non_negative(self.recovery_rate);
        let l = Self::RECRUITMENT_RATE;

        let (mr, ma, mf) = (self.resting, self.active, self.fatigued);

        // Regime 1: C = L·(TL − MA_new). Implicit Euler:
        //   MA_new = (MA + dt·L·TL) / (1 + dt·(L + F))
        //   MF_new = (MF + dt·F·MA_new) / (1 + dt·R)
        //   MR_new = 1 − MA_new − MF_new   (exact conservation)
        let mut ma_new = (ma + dt * l * target) / (1.0 + dt * (l + f));
        let mut mf_new = (mf + dt * f * ma_new) / (1.0 + dt * r);
        let mut mr_new = 1.0 - ma_new - mf_new;

        if mr_new < 0.0 {
            // Regime 2: resting pool exhausted, C = L·MR_new. Implicit Euler on
            // the cyclic linear system MA → MF → MR → MA, solved in closed form:
            //   MF_new = (MF + a·MA_new) / (1 + r)
            //   MR_new = (MR + r·MF_new) / (1 + l)
            //   MA_new = (MA + l·MR_new) / (1 + a)
            // with a = dt·F, r = dt·R, l = dt·L. All coefficients are positive,
            // so the pools stay non-negative and sum to the previous total.
            let (a, rr, ll) = (dt * f, dt * r, dt * l);
            let denom = (1.0 + a) - ll * rr * a / ((1.0 + rr) * (1.0 + ll));
            ma_new = (ma + ll * (mr + rr * mf / (1.0 + rr)) / (1.0 + ll)) / denom;
            mf_new = (mf + a * ma_new) / (1.0 + rr);
            mr_new = (mr + rr * mf_new) / (1.0 + ll);
        }

        // Guard against drift / corrupted input: clamp and renormalize.
        let (mr_c, ma_c, mf_c) = (
            non_negative(mr_new),
            non_negative(ma_new),
            non_negative(mf_new),
        );
        let sum = mr_c + ma_c + mf_c;
        if sum > 1e-9 && sum.is_finite() {
            self.resting = mr_c / sum;
            self.active = ma_c / sum;
            self.fatigued = mf_c / sum;
        } else {
            // Degenerate — reset to fresh
            self.reset();
        }

        trace!(
            mr = self.resting,
            ma = self.active,
            mf = self.fatigued,
            target,
            "fatigue update"
        );
    }

    /// Residual force capacity (0-1): the fraction of motor units not
    /// fatigued, MA + MR. Scales muscle max force; a load above it cannot be
    /// sustained.
    #[must_use]
    pub fn capacity(&self) -> f32 {
        (self.resting + self.active).clamp(0.0, 1.0)
    }

    /// Whether significantly fatigued (capacity < 0.9).
    #[must_use]
    pub fn is_fatigued(&self) -> bool {
        self.capacity() < 0.9
    }

    /// Endurance time (seconds) left at a sustained load, from the current state.
    ///
    /// Time until residual capacity (MA + MR) drops below `activation_demand`
    /// — the point where the load can no longer be held (task failure). Uses
    /// the closed-form solution of `dMF/dt = F·TL − R·MF` with the active pool
    /// held at the load:
    /// ```text
    /// MF(t) = MF∞ + (MF₀ − MF∞)·e^(−R·t),   MF∞ = F·TL / R
    /// ```
    /// Returns `f32::INFINITY` when the load is sustainable indefinitely
    /// (`1 − MF∞ ≥ TL`, i.e. TL ≤ R / (F + R)) or `activation_demand` is zero,
    /// and `0.0` when the capacity is already below the load.
    #[must_use]
    pub fn time_to_exhaustion(&self, activation_demand: f32) -> f32 {
        if activation_demand.is_nan() || activation_demand <= 0.0 {
            return f32::INFINITY;
        }
        let target = activation_demand.min(1.0);
        let f = non_negative(self.fatigue_rate);
        let r = non_negative(self.recovery_rate);
        if f <= 0.0 {
            return f32::INFINITY;
        }
        // Failure once MF exceeds 1 − TL (capacity = 1 − MF falls below TL).
        let mf_fail = 1.0 - target;
        let mf0 = self.fatigued.clamp(0.0, 1.0);
        if mf0 >= mf_fail {
            return 0.0;
        }
        if r <= 0.0 {
            // No recovery: MF grows linearly at F·TL.
            return (mf_fail - mf0) / (f * target);
        }
        let mf_inf = f * target / r;
        if mf_inf <= mf_fail {
            return f32::INFINITY;
        }
        ((mf_inf - mf0) / (mf_inf - mf_fail)).ln() / r
    }

    /// Reset to fresh state.
    pub fn reset(&mut self) {
        self.resting = 1.0;
        self.active = 0.0;
        self.fatigued = 0.0;
    }
}

/// Clamp to non-negative, mapping NaN to 0.
#[inline]
fn non_negative(x: f32) -> f32 {
    if x.is_nan() { 0.0 } else { x.max(0.0) }
}

#[cfg(test)]
mod tests {
    use super::*;

    const DT: f32 = 0.01; // 10ms timestep

    #[test]
    fn fresh_state_full_capacity() {
        let state = FatigueState::fresh();
        assert!(
            (state.capacity() - 1.0).abs() < 1e-6,
            "fresh capacity should be 1.0, got {}",
            state.capacity()
        );
    }

    #[test]
    fn sustained_effort_reduces_capacity() {
        let mut state = FatigueState::fresh();
        // 60 seconds at full activation
        for _ in 0..6000 {
            state.update(1.0, DT);
        }
        assert!(
            state.capacity() < 0.95,
            "capacity should drop after sustained effort, got {}",
            state.capacity()
        );
    }

    #[test]
    fn recovery_at_rest() {
        let mut state = FatigueState::fresh();
        // Fatigue first: 60s at full activation
        for _ in 0..6000 {
            state.update(1.0, DT);
        }
        let fatigued_capacity = state.capacity();

        // Recover: 600s at rest (recovery rate R=0.002 → τ≈500s, need multiple τ)
        for _ in 0..60000 {
            state.update(0.0, DT);
        }
        let recovered_capacity = state.capacity();
        assert!(
            recovered_capacity > fatigued_capacity,
            "capacity should recover at rest: fatigued={fatigued_capacity}, recovered={recovered_capacity}"
        );
    }

    #[test]
    fn conservation() {
        let mut state = FatigueState::fresh();
        for _ in 0..1000 {
            state.update(0.7, DT);
            let sum = state.resting + state.active + state.fatigued;
            assert!(
                (sum - 1.0).abs() < 1e-5,
                "MR + MA + MF should be 1.0, got {sum}"
            );
        }
    }

    #[test]
    fn higher_activation_fatigues_faster() {
        let mut state_high = FatigueState::fresh();
        let mut state_low = FatigueState::fresh();

        for _ in 0..6000 {
            state_high.update(1.0, DT);
            state_low.update(0.5, DT);
        }
        assert!(
            state_high.capacity() < state_low.capacity(),
            "100% demand should fatigue faster than 50%: high={}, low={}",
            state_high.capacity(),
            state_low.capacity()
        );
    }

    #[test]
    fn custom_rates() {
        // Fast fatigue rate should exhaust quicker
        let mut fast = FatigueState::with_rates(0.05, 0.002);
        let mut slow = FatigueState::with_rates(0.005, 0.002);

        for _ in 0..3000 {
            fast.update(1.0, DT);
            slow.update(1.0, DT);
        }
        assert!(
            fast.capacity() < slow.capacity(),
            "faster fatigue rate should exhaust quicker: fast={}, slow={}",
            fast.capacity(),
            slow.capacity()
        );
    }

    #[test]
    fn zero_dt_no_change() {
        let mut state = FatigueState::fresh();
        state.update(1.0, 0.0);
        assert!(
            (state.resting - 1.0).abs() < 1e-6,
            "zero dt should not change state"
        );
        assert!(state.active.abs() < 1e-6);
        assert!(state.fatigued.abs() < 1e-6);
    }

    #[test]
    fn large_dt_stable() {
        let mut state = FatigueState::fresh();
        // Absurdly large timestep — implicit Euler should not explode
        state.update(1.0, 1000.0);
        assert!(
            state.resting >= 0.0 && state.resting <= 1.0,
            "resting out of range: {}",
            state.resting
        );
        assert!(
            state.active >= 0.0 && state.active <= 1.0,
            "active out of range: {}",
            state.active
        );
        assert!(
            state.fatigued >= 0.0 && state.fatigued <= 1.0,
            "fatigued out of range: {}",
            state.fatigued
        );
        let sum = state.resting + state.active + state.fatigued;
        assert!(
            (sum - 1.0).abs() < 1e-5,
            "conservation violated with large dt: {sum}"
        );
    }

    #[test]
    fn time_to_exhaustion_follows_endurance_curve() {
        let state = FatigueState::fresh();
        let t80 = state.time_to_exhaustion(0.8);
        let t50 = state.time_to_exhaustion(0.5);
        let t20 = state.time_to_exhaustion(0.2);
        // Rohmert-like: ~30 s at 80% MVC, ~2 min at 50%, many minutes at 20%.
        assert!((20.0..40.0).contains(&t80), "80% MVC endurance {t80}");
        assert!((90.0..180.0).contains(&t50), "50% MVC endurance {t50}");
        assert!(t20 > 600.0 && t20.is_finite(), "20% MVC endurance {t20}");
        assert!(t80 < t50 && t50 < t20);
        // Below R/(F+R) ≈ 0.18 the load is sustainable indefinitely.
        assert_eq!(state.time_to_exhaustion(0.15), f32::INFINITY);
        // Maximal effort fails as soon as any unit fatigues.
        assert_eq!(state.time_to_exhaustion(1.0), 0.0);
    }

    #[test]
    fn time_to_exhaustion_matches_simulation() {
        for load in [0.5_f32, 0.8] {
            let predicted = FatigueState::fresh().time_to_exhaustion(load);
            let mut state = FatigueState::fresh();
            let mut t = 0.0;
            while state.capacity() >= load && t < 1000.0 {
                state.update(load, DT);
                t += DT;
            }
            assert!(
                (t - predicted).abs() / predicted < 0.05,
                "load {load}: simulated {t} s vs closed form {predicted} s"
            );
        }
    }

    #[test]
    fn time_to_exhaustion_edge_cases() {
        let state = FatigueState::fresh();
        assert_eq!(state.time_to_exhaustion(f32::NAN), f32::INFINITY);
        let no_recovery = FatigueState::with_rates(0.01, 0.0);
        let t = no_recovery.time_to_exhaustion(0.5);
        assert!(
            (t - 100.0).abs() < 1e-3,
            "linear growth: (1-0.5)/(0.01*0.5), got {t}"
        );
        let no_fatigue = FatigueState::with_rates(0.0, 0.002);
        assert_eq!(no_fatigue.time_to_exhaustion(1.0), f32::INFINITY);
        let mut spent = FatigueState::fresh();
        spent.fatigued = 0.6;
        spent.resting = 0.4;
        assert_eq!(spent.time_to_exhaustion(0.5), 0.0);
    }

    #[test]
    fn active_pool_tracks_target_load() {
        // Regression: the active pool ignored the target and drifted toward
        // R/(F+R) regardless of load.
        let mut state = FatigueState::fresh();
        for _ in 0..100 {
            state.update(0.3, DT); // 1 s
        }
        assert!((state.active - 0.3).abs() < 0.01, "MA {}", state.active);
        // Relaxing returns active units to rest quickly.
        for _ in 0..100 {
            state.update(0.0, DT);
        }
        assert!(state.active < 0.01, "MA after relaxing {}", state.active);
    }

    #[test]
    fn light_load_is_sustainable() {
        // Regression: a 10% MVC hold drove capacity to ~0.2 within an hour.
        let mut state = FatigueState::fresh();
        for _ in 0..36_000 {
            state.update(0.1, 0.1); // 1 hour
        }
        assert!(state.capacity() > 0.5, "capacity {}", state.capacity());
        assert!((state.active - 0.1).abs() < 0.01, "still holding the load");
    }

    #[test]
    fn nan_inputs_are_ignored() {
        let mut state = FatigueState::fresh();
        state.update(f32::NAN, DT);
        assert_eq!(state.active, 0.0);
        state.update(0.5, f32::NAN);
        assert_eq!(state.active, 0.0);
        let mut bad = FatigueState::with_rates(f32::NAN, f32::NAN);
        bad.update(0.5, DT);
        let sum = bad.resting + bad.active + bad.fatigued;
        assert!((sum - 1.0).abs() < 1e-5 && sum.is_finite());
    }

    #[test]
    fn time_to_exhaustion_zero_demand() {
        let state = FatigueState::fresh();
        let tte = state.time_to_exhaustion(0.0);
        assert!(
            tte == f32::INFINITY,
            "zero demand should give infinite time, got {tte}"
        );
    }

    #[test]
    fn reset_restores_fresh() {
        let mut state = FatigueState::fresh();
        for _ in 0..6000 {
            state.update(1.0, DT);
        }
        assert!(state.capacity() < 1.0);
        state.reset();
        assert!(
            (state.capacity() - 1.0).abs() < 1e-6,
            "reset should restore full capacity"
        );
        assert!((state.resting - 1.0).abs() < 1e-6);
        assert!(state.active.abs() < 1e-6);
        assert!(state.fatigued.abs() < 1e-6);
    }

    #[test]
    fn is_fatigued_threshold() {
        let state = FatigueState::fresh();
        assert!(!state.is_fatigued(), "fresh state should not be fatigued");

        let mut state = FatigueState::fresh();
        // Long sustained effort
        for _ in 0..10000 {
            state.update(1.0, DT);
        }
        assert!(
            state.is_fatigued(),
            "should be fatigued after sustained effort, capacity={}",
            state.capacity()
        );
    }

    #[test]
    fn negative_dt_no_change() {
        let mut state = FatigueState::fresh();
        state.update(1.0, -0.01);
        assert!(
            (state.resting - 1.0).abs() < 1e-6,
            "negative dt should not change state"
        );
    }

    #[test]
    fn serde_roundtrip() {
        let mut state = FatigueState::fresh();
        for _ in 0..100 {
            state.update(0.5, DT);
        }
        let json = serde_json::to_string(&state).expect("serialize");
        let deserialized: FatigueState = serde_json::from_str(&json).expect("deserialize");
        assert!((deserialized.resting - state.resting).abs() < 1e-6);
        assert!((deserialized.active - state.active).abs() < 1e-6);
        assert!((deserialized.fatigued - state.fatigued).abs() < 1e-6);
    }
}
