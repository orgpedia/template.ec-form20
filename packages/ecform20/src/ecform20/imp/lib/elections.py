"""The state's elections, from state.yml (the template's spec §E4, §E5a): a person's decisions the code reads.

Each election has a code (``ge-2024``, ``ae-2024``, ``mc-pune-2017``), its house, its counting day (every Form of the
election gets it as ``record_date``), the publisher it came from, and every name the publisher uses for it.
"""

from __future__ import annotations

from pathlib import Path

from ecform20.state import HOUSES, PUBLISHERS, Election, by_name, find_root, load_state  # noqa: F401


def load_elections(config_dir: str | Path) -> dict[str, Election]:
    """The elections of the state whose import/config/ (or import/config/<form>/) this is."""
    return load_state(find_root(Path(config_dir))).elections
