"""Begriffe, die beide Suchen teilen."""

from __future__ import annotations

from typing import Literal

# "": nur nach Wörtern; "aehnlich": dazu, was dem Sinn nach nahe liegt; "ki": das Sprachmodell deutet die Eingabe vorher
Bedeutung = Literal["", "aehnlich", "ki"]
