"""Neural network board evaluation for Marvel Snap AI.

Bootstraps a small MLP on the hand-crafted heuristic (avaliar), then can be
used as a faster / smoother value function or in hybrid with the heuristic.

Requires: torch, numpy
"""
from __future__ import annotations

import os
import random
import copy
from pathlib import Path

import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
    TORCH_OK = True
except ImportError:
    TORCH_OK = False

# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------

# Location type flags we care about (compact binary features)
_LOC_FLAGS = (
    "forja", "so_um", "sozinho", "throneroom", "silencio", "pantano",
    "ruinas", "arena", "bridge", "nada", "eco", "fosso", "torre",
)

_FEATURE_DIM = None  # set after first extract


def _card_power(c):
    return (c.base or 0) + (c.bonus or 0)


def _is_ongoing(c):
    e = c.efeito or ""
    return e.startswith("c_") and not getattr(c, "silenciado", False)


def _is_onreveal(c):
    e = c.efeito or ""
    return e.startswith("r_")


def _is_high_impact(c):
    e = c.efeito or ""
    if e in ("r_galactus", "r_odin", "r_devora", "r_destroy", "r_massacre",
             "c_tribunal", "r_silence", "r_enchantress", "r_mata_forte",
             "r_killmonger", "c_death", "c_shehulk"):
        return True
    return _card_power(c) >= 10


def extract_features(jogo, p: int) -> np.ndarray:
    """Fixed-size feature vector for side `p` (0 or 1)."""
    feats = []
    opp = 1 - p
    turno = getattr(jogo, "turno", 1) or 1
    ultimo = getattr(jogo, "ultimo", 6) or 6
    turns_left = max(0, ultimo - turno)

    # Global
    feats.append(turno / 7.0)
    feats.append(turns_left / 7.0)
    feats.append(len(jogo.lados[p].mao) / 7.0)
    feats.append(len(jogo.lados[opp].mao) / 7.0)
    feats.append(len(jogo.lados[p].deck) / 12.0)
    feats.append(len(jogo.lados[opp].deck) / 12.0)

    # Hand quality (ours)
    hand = jogo.lados[p].mao
    if hand:
        costs = [jogo.custo_efetivo(c, p) for c in hand]
        powers = [_card_power(c) for c in hand]
        feats.append(sum(costs) / max(1, len(hand)) / 6.0)
        feats.append(max(powers) / 20.0)
        feats.append(sum(powers) / max(1, len(hand)) / 12.0)
        feats.append(sum(1 for c in hand if _is_high_impact(c)) / 4.0)
        feats.append(sum(1 for c in hand if _is_ongoing(c)) / 4.0)
        feats.append(sum(1 for c in hand if _is_onreveal(c)) / 5.0)
    else:
        feats.extend([0.0] * 6)

    # Opponent hand (when visible / higher difficulties) — still aggregate
    ohand = jogo.lados[opp].mao
    if ohand:
        opowers = [_card_power(c) for c in ohand]
        feats.append(max(opowers) / 20.0)
        feats.append(sum(1 for c in ohand if _is_high_impact(c)) / 4.0)
    else:
        feats.extend([0.0, 0.0])

    # Per-lane features
    margens = []
    for i in range(3):
        my_total = jogo.total(i, p)
        opp_total = jogo.total(i, opp)
        margin = my_total - opp_total
        margens.append(margin)
        mine = list(jogo.frentes[i].cartas[p])
        his = list(jogo.frentes[i].cartas[opp])
        t = jogo.tipo(i)
        if t == "so_um":
            lim = 1
        elif t == "ruinas":
            lim = 2
        elif t == "destruida":
            lim = 0
        else:
            lim = 4

        feats.append(my_total / 25.0)
        feats.append(opp_total / 25.0)
        feats.append(margin / 25.0)
        feats.append(len(mine) / 4.0)
        feats.append(len(his) / 4.0)
        feats.append(1.0 if lim <= 1 else 0.0)
        feats.append(lim / 4.0)

        my_pw = [_card_power(c) for c in mine] or [0]
        his_pw = [_card_power(c) for c in his] or [0]
        feats.append(max(my_pw) / 20.0)
        feats.append(max(his_pw) / 20.0)
        feats.append(sum(1 for c in mine if _is_ongoing(c)) / 3.0)
        feats.append(sum(1 for c in mine if _is_onreveal(c)) / 3.0)
        feats.append(sum(1 for c in his if _is_ongoing(c)) / 3.0)
        feats.append(sum(1 for c in his if _is_onreveal(c)) / 3.0)

        # Location type flags
        t = jogo.tipo(i)
        for flag in _LOC_FLAGS:
            feats.append(1.0 if t == flag else 0.0)

    # Aggregate win structure
    wins = sum(1 for m in margens if m > 0)
    ties = sum(1 for m in margens if m == 0)
    losses = 3 - wins - ties
    feats.append(wins / 3.0)
    feats.append(ties / 3.0)
    feats.append(losses / 3.0)
    feats.append(sum(margens) / 40.0)
    sorted_m = sorted(margens, reverse=True)
    feats.append(sorted_m[0] / 25.0)
    feats.append(sorted_m[1] / 25.0)
    feats.append(sorted_m[2] / 25.0)

    arr = np.asarray(feats, dtype=np.float32)
    global _FEATURE_DIM
    _FEATURE_DIM = len(arr)
    return arr


def feature_dim() -> int:
    if _FEATURE_DIM is not None:
        return _FEATURE_DIM
    # Global 6 + hand 6 + ohand 2 + 3 lanes * (13 + len(_LOC_FLAGS)) + 7 aggregates
    return 6 + 6 + 2 + 3 * (13 + len(_LOC_FLAGS)) + 7


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class SnapValueNet(nn.Module if TORCH_OK else object):
    def __init__(self, in_dim: int = None, hidden=(192, 128, 64)):
        if not TORCH_OK:
            raise RuntimeError("PyTorch is required for SnapValueNet")
        super().__init__()
        in_dim = in_dim or feature_dim()
        layers = []
        prev = in_dim
        for h in hidden:
            layers += [nn.Linear(prev, h), nn.ReLU(), nn.LayerNorm(h), nn.Dropout(0.08)]
            prev = h
        layers.append(nn.Linear(prev, 1))
        self.net = nn.Sequential(*layers)

    def forward(self, x):
        return self.net(x).squeeze(-1)


_MODEL = None
_DEVICE = None
_WEIGHTS_PATH = Path(__file__).resolve().parent / "nn_value.pt"


def _device():
    global _DEVICE
    if _DEVICE is None:
        _DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return _DEVICE


def get_model(force_reload: bool = False) -> "SnapValueNet | None":
    global _MODEL
    if not TORCH_OK:
        return None
    if _MODEL is not None and not force_reload:
        return _MODEL
    dim = feature_dim()
    model = SnapValueNet(in_dim=dim)
    if _WEIGHTS_PATH.exists():
        try:
            state = torch.load(_WEIGHTS_PATH, map_location="cpu", weights_only=True)
            # tolerate slight dim mismatch by skipping load
            if state.get("in_dim") == dim:
                model.load_state_dict(state["model"])
            else:
                # try partial
                model.load_state_dict(state["model"], strict=False)
        except Exception:
            pass
    model.to(_device())
    model.eval()
    _MODEL = model
    return _MODEL


def save_model(model: "SnapValueNet", extra: dict | None = None):
    payload = {
        "model": model.state_dict(),
        "in_dim": feature_dim(),
        "extra": extra or {},
    }
    torch.save(payload, _WEIGHTS_PATH)


def nn_avaliar(jogo, p: int) -> float | None:
    """Neural value for side `p`. Returns None if model unavailable."""
    model = get_model()
    if model is None:
        return None
    feats = extract_features(jogo, p)
    with torch.no_grad():
        x = torch.from_numpy(feats).unsqueeze(0).to(_device())
        val = float(model(x).item())
    return val


def hybrid_avaliar(jogo, p: int, heuristic_fn, alpha: float = 0.55) -> float:
    """Blend heuristic and neural net. alpha = weight of heuristic."""
    h = heuristic_fn(jogo, p)
    n = nn_avaliar(jogo, p)
    if n is None:
        return h
    # Neural net is trained to match heuristic scale, but clip wild outputs
    n = max(-400.0, min(400.0, n))
    return alpha * h + (1.0 - alpha) * n


# ---------------------------------------------------------------------------
# Bootstrap training from the hand-crafted evaluator
# ---------------------------------------------------------------------------

def _random_deck(catalog_names, n=12):
    return random.sample(list(catalog_names), min(n, len(catalog_names)))


def generate_training_data(n_games: int = 80, max_positions: int = 12000, seed: int = 42):
    """Play random / weak-AI games and label positions with cpu.avaliar."""
    from cartas import CATALOGO
    from efeitos import Jogo
    import cpu

    rng = random.Random(seed)
    names = list(CATALOGO.keys())
    X, y = [], []

    for g in range(n_games):
        if len(X) >= max_positions:
            break
        d0 = _random_deck(names)
        d1 = _random_deck(names)
        jogo = Jogo(d0, d1, seed=rng.randint(0, 10**9))
        # Reveal locations for realistic features
        for f in jogo.frentes:
            f.revelada = True

        for turn in range(1, jogo.ultimo + 1):
            jogo.turno = turn
            energia = turn  # simplified
            # Sample a few random legal partial plans / states
            for _ in range(3):
                if len(X) >= max_positions:
                    break
                # Random plays for both sides (very weak) — recompute options each play
                for p in (0, 1):
                    gasto = 0
                    for _play in range(3):
                        try:
                            opcoes = list(cpu.validos(jogo, p, [], energia - gasto))
                        except Exception:
                            break
                        if not opcoes:
                            break
                        rng.shuffle(opcoes)
                        idx, lane = opcoes[0]
                        if idx >= len(jogo.lados[p].mao):
                            break
                        c = jogo.lados[p].mao[idx]
                        cost = jogo.custo_efetivo(c, p)
                        if gasto + cost > energia:
                            break
                        if not jogo.pode_jogar(c, lane, p):
                            continue
                        if len(jogo.frentes[lane].cartas[p]) >= jogo.limite(lane):
                            continue
                        try:
                            jogo.lados[p].mao.remove(c)
                            jogo.jogar(c, lane, p)
                            gasto += cost
                        except Exception:
                            break

                # Label from both perspectives
                for p in (0, 1):
                    try:
                        target = cpu.avaliar(jogo, p, ver_mao_rival=False)
                        feats = extract_features(jogo, p)
                        X.append(feats)
                        y.append(target)
                    except Exception:
                        continue

            # Advance turn lightly (draw)
            try:
                for p in (0, 1):
                    jogo.lados[p].comprar(1, rival_deck=jogo.lados[1 - p].deck)
            except Exception:
                pass

    if not X:
        return np.zeros((0, feature_dim()), dtype=np.float32), np.zeros((0,), dtype=np.float32)
    X = np.stack(X).astype(np.float32)
    y = np.asarray(y, dtype=np.float32)
    return X, y


def train_bootstrap(
    n_games: int = 100,
    epochs: int = 25,
    batch_size: int = 256,
    lr: float = 1e-3,
    max_positions: int = 15000,
    verbose: bool = True,
):
    """Train the value net to imitate cpu.avaliar and save weights."""
    if not TORCH_OK:
        raise RuntimeError("PyTorch required")

    if verbose:
        print("Generating bootstrap positions...")
    X, y = generate_training_data(n_games=n_games, max_positions=max_positions)
    if len(X) < 100:
        raise RuntimeError(f"Too few training samples: {len(X)}")

    if verbose:
        print(f"Samples: {len(X)}  feature_dim={X.shape[1]}  target mean={y.mean():.2f} std={y.std():.2f}")

    # Normalize targets for stable training; store scale in checkpoint
    y_mean, y_std = float(y.mean()), float(y.std()) + 1e-5
    y_norm = (y - y_mean) / y_std

    device = _device()
    model = SnapValueNet(in_dim=X.shape[1]).to(device)
    opt = optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.MSELoss()

    dataset = torch.utils.data.TensorDataset(
        torch.from_numpy(X),
        torch.from_numpy(y_norm),
    )
    loader = torch.utils.data.DataLoader(dataset, batch_size=batch_size, shuffle=True)

    model.train()
    for ep in range(epochs):
        total, n = 0.0, 0
        for xb, yb in loader:
            xb, yb = xb.to(device), yb.to(device)
            opt.zero_grad()
            pred = model(xb)
            loss = loss_fn(pred, yb)
            loss.backward()
            opt.step()
            total += loss.item() * len(xb)
            n += len(xb)
        if verbose and (ep % 5 == 0 or ep == epochs - 1):
            print(f"  epoch {ep+1}/{epochs}  mse={total/max(1,n):.5f}")

    # Wrap model so nn_avaliar returns values in original scale
    # We bake mean/std into a thin linear head by adjusting final bias/weight...
    # Simpler: store scale and apply in nn_avaliar via a side channel.
    model.eval()
    global _SCALE
    _SCALE = (y_mean, y_std)
    save_model(model, extra={"y_mean": y_mean, "y_std": y_std, "samples": len(X)})
    global _MODEL
    _MODEL = model
    if verbose:
        print(f"Saved weights -> {_WEIGHTS_PATH}")
    return model


# Scale applied after load
_SCALE = (0.0, 1.0)


def _load_scale():
    global _SCALE
    if not _WEIGHTS_PATH.exists():
        return
    try:
        state = torch.load(_WEIGHTS_PATH, map_location="cpu", weights_only=True)
        extra = state.get("extra") or {}
        if "y_mean" in extra and "y_std" in extra:
            _SCALE = (float(extra["y_mean"]), float(extra["y_std"]))
    except Exception:
        pass


# Patch nn_avaliar to denormalize
_orig_nn_avaliar = nn_avaliar


def nn_avaliar(jogo, p: int) -> float | None:  # noqa: F811
    model = get_model()
    if model is None:
        return None
    _load_scale()
    feats = extract_features(jogo, p)
    with torch.no_grad():
        x = torch.from_numpy(feats).unsqueeze(0).to(_device())
        val = float(model(x).item())
    mean, std = _SCALE
    return val * std + mean


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Train Snap value network")
    ap.add_argument("--games", type=int, default=120)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--positions", type=int, default=18000)
    args = ap.parse_args()
    train_bootstrap(n_games=args.games, epochs=args.epochs, max_positions=args.positions)
