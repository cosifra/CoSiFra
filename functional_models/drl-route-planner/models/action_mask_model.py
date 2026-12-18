# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
models/action_mask_model.py
============================
Action masking for the RLlib OLD API stack (hand-written, on purpose).

Why hand-written
----------------
Ray 2.54 ships action masking only as an RLModule for the NEW API stack
(`examples/rl_modules/classes/action_masking_rlm.py`), and the old
`examples/models/action_mask_model.py` has been removed. This project forces the
old stack via `api_stack(enable_rl_module_and_learner=False,
enable_env_runner_and_connector_v2=False)`, so the masking model has to be
provided here.

Why mask at all, instead of penalising invalid actions
-----------------------------------------------------
The old environment let the policy choose any of 4 actions and, when the chosen
index exceeded the number of available branches, charged a -5 penalty and
silently substituted `out_edges[0]`. That wastes capacity learning not to pick
impossible actions, and worse, the substitution means the action the policy
chose is not the action that was executed — so the gradient is attributed to the
wrong decision. Masking removes the possibility entirely.

Implementation notes that matter
--------------------------------
* Add `log(mask)` to the logits and clamp at `finfo(float32).min`, never
  `-inf`: an infinite logit produces NaN in PPO's entropy and KL terms.
* Read the true observation space through `original_space`, which is where
  RLlib stashes the pre-flattening Dict.
* Do NOT set `_disable_preprocessor_api`: the default flattening preprocessor is
  what delivers the Dict observation to `input_dict["obs"]` as a dict here.
* `fcnet_hiddens` stays in the top-level `model` config; anything of our own
  goes in `custom_model_config`. Mixing them up silently falls back to defaults.
* Any consumer that restores a checkpoint (notably `route_engine.py`) must
  import this module BEFORE `Policy.from_checkpoint`, so the custom model is
  registered by name.
"""

import numpy as np
from gymnasium.spaces import Box, Dict as DictSpace
from ray.rllib.models import ModelCatalog
from ray.rllib.models.torch.fcnet import FullyConnectedNetwork as TorchFC
from ray.rllib.models.torch.torch_modelv2 import TorchModelV2
from ray.rllib.utils.framework import try_import_torch

torch, nn = try_import_torch()

MODEL_NAME = "route_action_mask_fc"


class ActionMaskFCModel(TorchModelV2, nn.Module):
    """Fully-connected policy/value net that respects an action mask."""

    def __init__(self, obs_space, action_space, num_outputs, model_config, name, **kw):
        orig = getattr(obs_space, "original_space", obs_space)
        if not isinstance(orig, DictSpace) or "observations" not in orig.spaces:
            raise ValueError(
                "ActionMaskFCModel expects a Dict observation space with keys "
                f"'observations' and 'action_mask'; got {orig}"
            )

        TorchModelV2.__init__(self, obs_space, action_space, num_outputs,
                              model_config, name, **kw)
        nn.Module.__init__(self)

        self.internal_model = TorchFC(
            orig["observations"], action_space, num_outputs,
            model_config, name + "_internal",
        )

    def forward(self, input_dict, state, seq_lens):
        obs = input_dict["obs"]
        logits, _ = self.internal_model({"obs": obs["observations"]})
        mask = obs["action_mask"]

        # log(0) -> -inf, so clamp to the most negative finite float32 instead.
        inf_min = torch.finfo(torch.float32).min
        penalty = torch.clamp(torch.log(mask), min=inf_min)
        return logits + penalty, state

    def value_function(self):
        return self.internal_model.value_function()


def register() -> str:
    """Register the model and return its catalog name."""
    ModelCatalog.register_custom_model(MODEL_NAME, ActionMaskFCModel)
    return MODEL_NAME


def observation_space(obs_dim: int, n_actions: int) -> DictSpace:
    """The Dict observation space this model consumes."""
    return DictSpace({
        "observations": Box(low=-1.0, high=1.0, shape=(obs_dim,), dtype=np.float32),
        "action_mask": Box(low=0.0, high=1.0, shape=(n_actions,), dtype=np.float32),
    })


# Register on import so that merely importing this module is enough for a
# checkpoint restore to resolve the custom model by name.
register()
