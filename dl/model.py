"""SRNet: self-referenced spectrogram network for interference detection (experimental, not a locked version).

A station's receiver colours the spectrum, so the network never sees absolute levels. Each recording is its own
reference, seen as three views of its log spectrogram L(time, frequency):
  contrast  L minus the median of neighbouring frequencies    -> thin lines, including whole-pass ones
  change    L minus the median of the same frequency in time  -> bursts
  burst     contrast minus its own time median, in robust sigmas
The network is fully convolutional (any bandwidth, any duration) with dilated kernels along TIME, because an
interferer lasts, and short ones along FREQUENCY, because it is narrow. It outputs one logit per time-frequency
cell, so an alert says where the interference is; a window's score is the mean of its 3 highest cells.
"""

from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F


def views(L: torch.Tensor, raw: bool = False) -> torch.Tensor:
    """L (T, F) in dB -> (channels, T, F). raw=True is the ablation: plain level, no self-reference."""
    if raw:
        return ((L - L.median()) / 20).clamp(-5, 5)[None]
    wide = F.pad(L[None, None], (20, 20, 0, 0), mode="replicate")[0, 0]
    contrast = L - wide.unfold(1, 41, 1).median(dim=-1).values
    change = L - L.median(dim=0).values
    c = contrast - contrast.median(dim=0).values
    burst = c / (1.4826 * c.abs().median(dim=0).values).clamp(min=0.5)
    return torch.stack([contrast / 6, change / 6, burst / 4]).clamp(-5, 5)


class Block(nn.Module):
    def __init__(self, ch: int, dil: int):
        super().__init__()
        self.time = nn.Conv2d(ch, ch, (7, 1), padding=(3 * dil, 0), dilation=(dil, 1), groups=ch)
        self.freq = nn.Conv2d(ch, ch, (1, 5), padding=(0, 2), groups=ch)
        self.mix = nn.Sequential(nn.BatchNorm2d(ch), nn.Conv2d(ch, 2 * ch, 1), nn.GELU(), nn.Conv2d(2 * ch, ch, 1))

    def forward(self, x):
        return x + self.mix(self.freq(self.time(x)))


class SRNet(nn.Module):
    def __init__(self, in_ch: int = 3, ch: int = 32, dilations=(1, 2, 4, 8, 1)):
        super().__init__()
        self.stem = nn.Conv2d(in_ch, ch, 3, padding=1)
        self.blocks = nn.Sequential(*[Block(ch, d) for d in dilations])
        self.head = nn.Sequential(nn.BatchNorm2d(ch), nn.GELU(), nn.Conv2d(ch, 1, 1))
        nn.init.constant_(self.head[-1].bias, -4.0)          # interference cells are rare

    def forward(self, x):                                     # (B, C, T, F) -> (B, T, F) logits
        return self.head(self.blocks(self.stem(x)))[:, 0]


def window_score(cells: torch.Tensor) -> torch.Tensor:
    return cells.topk(3, dim=-1).values.mean(-1)
