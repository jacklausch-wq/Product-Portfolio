"""Partial pooling (spec 7.3). shrunk = n_eff / (n_eff + k) * deviation, with k = within-cell variance
divided by between-team variance (method of moments, clamped). Hierarchical: fine cell shrinks toward the
same team's coarser cell, then toward the league (deviation 0)."""

from __future__ import annotations

import numpy as np

K_MIN, K_MAX = 5.0, 5000.0


def kish_n_eff(sw, sw2):
    sw, sw2 = np.asarray(sw, dtype=float), np.asarray(sw2, dtype=float)
    return np.where(sw2 > 0, sw**2 / np.where(sw2 > 0, sw2, 1.0), 0.0)


def shrink_weight(n_eff, k):
    n_eff = np.asarray(n_eff, dtype=float)
    return n_eff / (n_eff + k)


def method_of_moments_k(
    devs,
    n_effs,
    within_var: float,
    min_n: float = 5.0,
    k_min: float = K_MIN,
    k_max: float = K_MAX,
    default: float = 200.0,
) -> float:
    """k = sigma_within^2 / tau_between^2 where tau^2 = Var(team-cell deviations) - mean(sigma^2/n_eff)."""
    devs, n_effs = np.asarray(devs, dtype=float), np.asarray(n_effs, dtype=float)
    m = (n_effs >= min_n) & np.isfinite(devs)
    if m.sum() < 8 or not np.isfinite(within_var) or within_var <= 0:
        return default
    d, n = devs[m], n_effs[m]
    mu = np.average(d, weights=n)
    var_obs = np.average((d - mu) ** 2, weights=n)
    noise = np.average(within_var / n, weights=n)
    tau2 = var_obs - noise
    if tau2 <= 1e-12:
        return k_max
    return float(np.clip(within_var / tau2, k_min, k_max))


def hierarchical_shrink(devs_fine_to_coarse, n_effs_fine_to_coarse, ks_fine_to_coarse):
    """Shrunk fine-level deviation. Start at the league (0), walk coarse -> fine pulling toward each
    level's own deviation with weight n/(n+k). Entries with n_eff <= 0 or NaN dev are skipped."""
    s = 0.0
    for dev, n, k in reversed(list(zip(devs_fine_to_coarse, n_effs_fine_to_coarse, ks_fine_to_coarse))):
        if n is None or n <= 0 or dev is None or not np.isfinite(dev):
            continue
        s = s + (n / (n + k)) * (dev - s)
    return s


def logit_shrink(p_team: float, p_league: float, n_eff: float, k: float, eps: float = 1e-4) -> float:
    """Rate shrinkage on the logit scale (used by EOR, milestone 6)."""

    def lg(p):
        clipped = np.clip(p, eps, 1 - eps)
        return np.log(clipped / (1 - clipped))

    z = lg(p_league) + (n_eff / (n_eff + k)) * (lg(p_team) - lg(p_league))
    return float(1 / (1 + np.exp(-z)))
