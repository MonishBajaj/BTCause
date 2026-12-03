import atexit
import os
import subprocess
import sys
import time
from pathlib import Path

from btpg.envs.base.env import Env
from btpg.envs.virtualhome.simulation.unity_simulator import UnityCommunication
from btpg.utils import ROOT_PATH


def _vh_simulator_base_dir() -> Path:
    return (Path(ROOT_PATH).resolve().parent / "simulators" / "virtualhome").resolve()


def _resolve_vh_simulator_path() -> str:
    """
    Return the path to the VirtualHome Unity player binary.

    Override with ``BTPG_VH_SIMULATOR`` (or ``VIRTUALHOME_SIM_PATH``) if the
    install layout differs from the defaults under ``simulators/virtualhome/``.
    """
    for key in ("BTPG_VH_SIMULATOR", "VIRTUALHOME_SIM_PATH"):
        raw = os.environ.get(key)
        if raw:
            p = Path(raw).expanduser().resolve()
            if p.is_file():
                return str(p)
            raise FileNotFoundError(
                f"{key} is set but is not a file: {p}"
            )

    base = _vh_simulator_base_dir()
    candidates: list[Path] = []

    if sys.platform == "win32":
        candidates.append(base / "windows" / "VirtualHome.exe")
    elif sys.platform == "darwin":
        app = base / "macos" / "VirtualHome.app"
        macos_dir = app / "Contents" / "MacOS"
        if macos_dir.is_dir():
            for child in sorted(macos_dir.iterdir()):
                if child.is_file():
                    candidates.append(child)
        candidates.extend(
            [
                base / "macos" / "VirtualHome",
                base / "macos" / "VirtualHome.x86_64",
            ]
        )
    else:
        # Linux and other POSIX: official zip often ships ``linux_exec.x86_64``.
        linux = base / "linux"
        # Checkout layout: ``<repo>/linux_exec/linux_exec.v2.3.0.x86_64`` next to ``BTPG/``.
        checkout_linux = Path(ROOT_PATH).resolve().parent.parent / "linux_exec"
        candidates.extend(
            [
                checkout_linux / "linux_exec.v2.3.0.x86_64",
                checkout_linux / "linux_exec.x86_64",
                linux / "linux_exec.x86_64",
                linux / "VirtualHome.x86_64",
                linux / "VirtualHome",
                base / "linux_exec.x86_64",
                base / "VirtualHome.x86_64",
            ]
        )
        for pattern in ("linux_exec*.x86_64", "VirtualHome*.x86_64"):
            try:
                for match in sorted(linux.glob(pattern)):
                    if match.is_file() and match not in candidates:
                        candidates.append(match)
            except OSError:
                pass

    for c in candidates:
        try:
            if c.is_file():
                return str(c)
        except OSError:
            continue

    hint = (
        f"Expected a VirtualHome player under {base} "
        "(e.g. linux/linux_exec.x86_64 from the official Linux build), "
        "or set BTPG_VH_SIMULATOR to the binary path."
    )
    raise FileNotFoundError(hint)


class VHEnv(Env):
    agent_num = 1

    behavior_lib_path = f"{ROOT_PATH}/envs/virtualhome/exec_lib"

    def __init__(self):
        if not self.headless:
            self.simulator_path = _resolve_vh_simulator_path()
            self.launch_simulator()
        super().__init__()

    def reset(self):
        raise NotImplementedError

    def task_finished(self):
        raise NotImplementedError


    # def launch_simulator(self):
    #     self.comm = UnityCommunication()
    #     self.simulator_process = subprocess.Popen(self.simulator_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE,start_new_session=True)
    #
    #     atexit.register(self.close)

    def launch_simulator(self):
        # Unity Linux players must run with cwd = install dir (UnityPlayer.so + *_Data).
        print('Launching simulator...')
        sim_path = Path(self.simulator_path).resolve()
        sim_dir = str(sim_path.parent)
        # Match UnityCommunication default port (127.0.0.1:8080) for HTTP API.
        simulator_command = [
            str(sim_path),
            '-screen-fullscreen',
            '1',
            '-screen-width',
            '2560',
            '-screen-height',
            '1600',
            '-http-port=8080',
        ]

        self.comm = UnityCommunication()
        self.simulator_process = subprocess.Popen(
            simulator_command,
            cwd=sim_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        print("Simulator is ready.")
        atexit.register(self.close)

    def load_scenario(self,scenario_id):
        simulator_launched = False
        while not simulator_launched:
            try:
                self.comm.reset(scenario_id)
                # self.comm.activate_physics()
                simulator_launched = True
            except:
                pass

    def run_script(self,script,verbose=False,camera_mode="PERSON_FROM_BACK"):
        # camera_mode = "FIRST_PERSON"#"PERSON_FROM_BACK" #"FIRST_PERSON" #"AUTO"
        success, message = self.comm.render_script(script, recording=True,skip_animation=False, frame_rate=10, camera_mode=[camera_mode],
                               find_solution=True)

        # Phase 5: runtime BTRACE reads Unity outcome without changing action return status.
        self.last_runtime_script_success = bool(success)
        self.last_runtime_script_message = (
            str(message) if message is not None else ""
        )
        self.last_runtime_script_action = (
            str(script[0]) if script else None
        )

        # Check whether the command was executed successfully
        if verbose:
            if success:
                print(f"'Successfully.")
            else:
                print(f"'Failed,{message}'.")

        return success, message

    def close(self):
        time.sleep(1)
        proc = getattr(self, "simulator_process", None)
        if proc is not None:
            proc.terminate()

