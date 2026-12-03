
from btpg.envs.robothow.rh_env import RHEnv

# RobotHow is lightweight (no Unity / CafeSimulator). Register first so symbolic
# workflows (e.g. main_RH.py) can import btpg without pulling VH/RW/OG dependency chains.
env_map: dict = {
    "RH": RHEnv,
}


def register_env(env_name: str) -> None:
    """Register a single optional env so ``btpg.make(name)`` does not import unrelated simulators."""
    if env_name in env_map:
        return
    if env_name == "VH":
        from btpg.envs.virtualhome.envs.vh_env_test import VHEnvTest

        env_map["VH"] = VHEnvTest
    elif env_name == "RW":
        from btpg.envs.robowaiter.envs.rw_env_test import RWEnvTest

        env_map["RW"] = RWEnvTest
    elif env_name == "OG":
        from btpg.envs.omnigibson.og_env import OGEnv

        env_map["OG"] = OGEnv
    else:
        raise KeyError(f"Unknown env_name for registration: {env_name!r}")


def register_optional_envs() -> None:
    """Best-effort registration of VH / RW / OG (skips envs whose optional deps fail to import)."""
    for name in ("VH", "RW", "OG"):
        try:
            register_env(name)
        except ImportError:
            continue
