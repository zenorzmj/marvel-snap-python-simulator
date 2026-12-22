"""Constantes centralizadas do jogo Three Fronts / Marvel Snap clone.

Nao alterar valores de balanceamento de cartas (custo/forca/texto).
Apenas limites estruturais e defaults de engine.
"""

# --- Tabuleiro / limite de cartas ---
MAX_CARTAS_POR_LOCAL: int = 4
MAX_CARTAS_MAO: int = 7
TAMANHO_DECK: int = 12
NUM_LOCAIS: int = 3

# --- Turnos e energia ---
TURNOS_PADRAO: int = 6
ENERGIA_MAXIMA: int = 6
ENERGIA_INICIAL: int = 1

# --- Snap / aposta ---
APOSTA_INICIAL: int = 1
APOSTA_MAXIMA: int = 8

# --- Wave e custos ---
WAVE_TETO_CUSTO: int = 4
CUSTO_MINIMO_PADRAO: int = 1

# --- IA ---
NIVEL_CPU_PADRAO: int = 6
NIVEL_CPU_MIN: int = 1
NIVEL_CPU_MAX: int = 7

# --- Seeds / QA ---
SEED_PADRAO: int = 42
