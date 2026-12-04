"""Ação nova no game.json sem perder o que a IA aprendeu: ações novas entram no fim da lista, e a saída da rede ganha
uma linha por ação nova. No treino ela nasce com a média das linhas antigas (chance parecida com as outras, para ser
experimentada); fora do treino nasce sem chance, e o modelo joga como aprendeu. Percepção que passa de cinza para cor
também não perde nada (widen_colors), nem personalidade nova ou pilha de quadros maior (widen_inputs: o canal novo
nasce com peso zero)."""

from __future__ import annotations

from typing import Any

from snes_gym.game import GameDefinition, GameError

GRAY_WEIGHTS = (0.299, 0.587, 0.114)


def load_policy(
    path: str, actions: int, *, channels: int | None = None, personas: int = 0, per_frame: int = 3
) -> Any:
    """`channels`: canais dos quadros da percepção (`per_frame` por quadro); `personas`: planos depois deles."""
    from stable_baselines3 import PPO

    model = PPO.load(path, device="auto")
    widen_actions(model, actions, explore=False)
    if channels is not None:
        widen_inputs(model, channels, personas, per_frame)
    return model


def load_game_policy(path: str, game: GameDefinition) -> Any:
    """Modelo pronto para jogar o jogo como ele está: ações, cor e personalidades alargadas sem perder o aprendido."""
    return load_policy(
        path,
        len(game.actions),
        channels=game.perception.shape[0],
        personas=len(game.personas),
        per_frame=frame_channels(game),
    )


def frame_channels(game: GameDefinition) -> int:
    return 1 if game.perception.grayscale else 3


def widen_inputs(model: Any, frames: int, personas: int, per_frame: int = 3) -> bool:
    """Leva a entrada do modelo a `frames` canais de quadros e `personas` planos de personalidade: cinza vira cor
    (widen_colors), cada plano que falta entra no fim e cada quadro a mais da pilha entra na frente (é o mais antigo),
    todos com peso zero na primeira convolução, então a rede joga igual até o treino ensinar a usá-los."""
    import torch as th
    from gymnasium import spaces

    changed = False
    old = int(model.observation_space.shape[0])
    if old * 3 == frames:
        changed = widen_colors(model, frames)
        old = frames
    target = frames + personas
    if old == target:
        return changed
    seen = old - personas
    if frames <= old < target:
        moves = [(0, 0, old)]
    elif 0 < seen < frames and seen % per_frame == 0 and frames % per_frame == 0:
        moves = [(frames - seen, 0, seen), (frames, seen, personas)]
    else:
        raise GameError(
            f"o modelo recebe {old} canais e o jogo manda {target}: personalidade só pode entrar no fim da lista e"
            " a pilha de quadros só pode crescer com as mesmas personalidades"
        )
    extractor = model.policy.features_extractor
    first = extractor.cnn[0]
    wide = th.nn.Conv2d(target, first.out_channels, first.kernel_size, first.stride, first.padding).to(
        first.weight.device
    )
    with th.no_grad():
        wide.weight.zero_()
        for to, src, n in moves:
            wide.weight[:, to : to + n] = first.weight[:, src : src + n]
        wide.bias.copy_(first.bias)
    extractor.cnn[0] = wide
    old_space = model.observation_space
    space = spaces.Box(0, 255, (target, *old_space.shape[1:]), old_space.dtype)
    for holder in (model, model.policy, extractor):
        holder.observation_space = space
    model.policy.optimizer = model.policy.optimizer_class(
        model.policy.parameters(), lr=model.lr_schedule(1.0), **model.policy.optimizer_kwargs
    )
    return True


def widen_colors(model: Any, channels: int) -> bool:
    """Rede que via em cinza passa a receber cada quadro em RGB sem esquecer nada: o peso de cada quadro cinza na
    primeira convolução vira três, multiplicados pelos pesos do cinza (o mesmo do cv2), e a rede começa vendo a mesma
    imagem de antes; o treino é que aprende a separar as cores."""
    import torch as th
    from gymnasium import spaces

    old_space = model.observation_space
    old = int(old_space.shape[0])
    if channels == old:
        return False
    if channels != old * 3:
        raise GameError(
            f"o modelo recebe {old} canais e o jogo manda {channels}: só dá para passar de cinza para cor"
        )
    extractor = model.policy.features_extractor
    first = extractor.cnn[0]
    wide = th.nn.Conv2d(channels, first.out_channels, first.kernel_size, first.stride, first.padding).to(
        first.weight.device
    )
    weights = th.tensor(GRAY_WEIGHTS, dtype=first.weight.dtype, device=first.weight.device)
    with th.no_grad():
        wide.weight.copy_((first.weight.unsqueeze(2) * weights.view(1, 1, 3, 1, 1)).flatten(1, 2))
        wide.bias.copy_(first.bias)
    extractor.cnn[0] = wide
    space = spaces.Box(0, 255, (channels, *old_space.shape[1:]), old_space.dtype)
    for holder in (model, model.policy, extractor):
        holder.observation_space = space
    model.policy.optimizer = model.policy.optimizer_class(
        model.policy.parameters(), lr=model.lr_schedule(1.0), **model.policy.optimizer_kwargs
    )
    return True


def widen_actions(model: Any, count: int, *, explore: bool = True) -> bool:
    import torch as th
    from gymnasium import spaces
    from stable_baselines3.common.distributions import make_proba_distribution

    old = int(model.action_space.n)
    if count == old:
        return False
    if count < old:
        raise GameError(
            f"o modelo conhece {old} ações e o jogo tem {count}: ação só pode entrar no fim da lista"
        )
    net = model.policy.action_net
    wide = th.nn.Linear(net.in_features, count).to(net.weight.device)
    with th.no_grad():
        wide.weight[:old] = net.weight
        wide.bias[:old] = net.bias
        wide.weight[old:] = net.weight.mean(0)
        wide.bias[old:] = net.bias.mean() if explore else net.bias.min() - 30.0
    space = spaces.Discrete(count)
    model.policy.action_net = wide
    model.policy.action_space = space
    model.policy.action_dist = make_proba_distribution(space)
    model.action_space = space
    model.policy.optimizer = model.policy.optimizer_class(
        model.policy.parameters(), lr=model.lr_schedule(1.0), **model.policy.optimizer_kwargs
    )
    return True
