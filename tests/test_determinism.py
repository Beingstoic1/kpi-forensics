"""R8: same seed and scenario -> byte-identical cubes."""

from kf.cubes.store import world_hashes
from kf.generator import world as W


def test_same_seed_same_cubes(world: W.World) -> None:
    assert world_hashes(W.generate(42)) == world_hashes(world)


def test_different_seed_differs(world: W.World) -> None:
    assert (
        world_hashes(W.generate(7))["cube_funnel_daily"] != world_hashes(world)["cube_funnel_daily"]
    )


def test_empty_injection_equals_base(base: W.BaseWorld, world: W.World) -> None:
    assert world_hashes(W.realize(base, W.Mods())) == world_hashes(world)
