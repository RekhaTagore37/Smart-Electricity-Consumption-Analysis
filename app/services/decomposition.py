"""MCEEMDAN decomposition and Shannon-entropy IMF selection.

Implements Section III-A/B of Dewangan et al., "A Methodology for Electricity Demand
Forecasting Using a Hybrid Approach", IEEE Access 13 (2025):

    r1      = < lm( x + s0 * U1(G_i) ) >                    (eq. 1)
    mode1   = x - r1
    rk      = < lm( r_{k-1} + s_{k-1} * Uk(G_i) ) >          (eq. 2)
    mode_k  = r_{k-1} - r_k                                  (eq. 3)

where lm(.) is the EMD local-mean operator (signal minus its first EMD mode), Uk(.) is the
k-th EMD mode of a white-Gaussian-noise realisation G_i and <.> averages over realisations.
Noise amplitudes follow the adaptive rule s0 = eps*std(x)/std(U1(G)), s_k = eps*std(r_k).

IMF selection uses Shannon entropy SE = -sum(p log2 p) (eq. 4) over the normalised
histogram of each component. Lower entropy = more predictable; the paper keeps the
lowest-entropy IMFs together with the residue (Section IV-C and Conclusion).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PyEMD import EMD


@dataclass
class Decomposition:
    imfs: np.ndarray  # shape (K, N)
    residue: np.ndarray  # shape (N,)

    @property
    def components(self) -> list[np.ndarray]:
        return [*self.imfs, self.residue]


def _emd_modes(signal: np.ndarray, max_imf: int = -1) -> np.ndarray:
    emd = EMD()
    emd.emd(signal, max_imf=max_imf)
    imfs, _ = emd.get_imfs_and_residue()
    return imfs


def _local_mean(signal: np.ndarray) -> np.ndarray:
    """lm(.): the signal minus its first EMD mode (the mean envelope)."""
    modes = _emd_modes(signal, max_imf=1)
    if len(modes) == 0:
        return signal.copy()
    return signal - modes[0]


@lru_cache(maxsize=64)
def _noise_modes(n: int, trials: int, seed: int) -> tuple[np.ndarray, ...]:
    """EMD modes of the white-noise realisations G_i; depends only on (n, trials, seed)."""
    rng = np.random.default_rng(seed)
    return tuple(_emd_modes(rng.standard_normal(n)) for _ in range(trials))


def _extrema_count(signal: np.ndarray) -> int:
    d = np.diff(signal)
    return int(np.sum((d[:-1] * d[1:]) < 0))


def mceemdan(
    x: np.ndarray,
    trials: int = 20,
    noise_strength: float = 0.2,
    max_modes: int = 8,
    seed: int = 42,
) -> Decomposition:
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 6 or np.allclose(x.std(), 0):
        return Decomposition(imfs=np.zeros((0, n)), residue=x.copy())

    noise_modes = _noise_modes(n, trials, seed)

    def noise_mode(i: int, k: int) -> np.ndarray:
        modes = noise_modes[i]
        return modes[k] if k < len(modes) else np.zeros(n)

    u1_std = np.mean([noise_mode(i, 0).std() for i in range(trials)]) or 1.0

    # eq. (1): first residue and first mode
    s0 = noise_strength * x.std() / u1_std
    r_prev = np.mean([_local_mean(x + s0 * noise_mode(i, 0)) for i in range(trials)], axis=0)
    imfs = [x - r_prev]

    # eqs. (2)-(3): subsequent residues and modes
    k = 1
    while k < max_modes and _extrema_count(r_prev) >= 3:
        sk = noise_strength * r_prev.std()
        r_k = np.mean([_local_mean(r_prev + sk * noise_mode(i, k)) for i in range(trials)], axis=0)
        imfs.append(r_prev - r_k)
        r_prev = r_k
        k += 1

    return Decomposition(imfs=np.vstack(imfs), residue=r_prev)


def shannon_entropy(component: np.ndarray, bins: int | None = None) -> float:
    """Eq. (4): SE = -sum(a_n log2 a_n) over the probability distribution of the component."""
    c = np.asarray(component, dtype=float)
    if len(c) == 0 or np.allclose(c.max(), c.min()):
        return 0.0
    bins = bins or max(4, int(np.ceil(np.sqrt(len(c)))))
    counts, _ = np.histogram(c, bins=bins)
    p = counts[counts > 0] / counts.sum()
    return float(-(p * np.log2(p)).sum())


def select_components(decomp: Decomposition, n_imfs: int = 2) -> dict:
    """Select the `n_imfs` lowest-entropy IMFs (kept in IMF order) plus the residue.

    Returns the selected series (zero-padded when fewer IMFs exist) and a report of the
    entropy of every component for transparency in the UI.
    """
    n = len(decomp.residue)
    entropies = [shannon_entropy(m) for m in decomp.imfs]
    order = sorted(range(len(entropies)), key=lambda i: entropies[i])[:n_imfs]
    chosen = sorted(order)

    selected = [decomp.imfs[i] for i in chosen]
    while len(selected) < n_imfs:
        selected.append(np.zeros(n))
    selected.append(decomp.residue)

    report = [
        {"component": f"IMF-{i + 1}", "entropy": round(e, 4), "selected": i in chosen}
        for i, e in enumerate(entropies)
    ]
    report.append({"component": "Residue", "entropy": round(shannon_entropy(decomp.residue), 4), "selected": True})
    return {"series": np.vstack(selected), "chosen_imfs": [i + 1 for i in chosen], "report": report}


def causal_components(
    history: np.ndarray, window: int, lookback: int, n_imfs: int, trials: int, noise_strength: float, seed: int
) -> np.ndarray:
    """Decompose only data available up to "now" (no future leakage) and return the last
    `window` steps of the selected components, shape (n_imfs + 1, window)."""
    segment = np.asarray(history[-lookback:], dtype=float)
    decomp = mceemdan(segment, trials=trials, noise_strength=noise_strength, seed=seed)
    selected = select_components(decomp, n_imfs=n_imfs)["series"]
    return selected[:, -window:]
