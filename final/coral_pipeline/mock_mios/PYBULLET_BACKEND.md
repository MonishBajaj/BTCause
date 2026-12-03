# PyBullet MIOS backend

This optional backend replays the captured `insert_blocking_precondition` lamp
mission against PyBullet's Franka Panda URDF.

Install and launch from the repository root:

```bash
coral_pipeline/.venv/bin/python -m pip install \
  -r coral_pipeline/mock_mios/requirements_pybullet.txt
coral_pipeline/.venv/bin/python \
  coral_pipeline/mock_mios/run_pybullet_mios.py
```

Add `--gui` to inspect the scene visually.

The implementation is intentionally scenario-specific:

- Recorded KIOS `matrix.T.flatten()` transforms are decoded into PyBullet poses.
- Cartesian moves use Panda inverse kinematics, 60 Hz smooth-step joint
  interpolation, and stepped simulation updates.
- Gripper opening and closing are interpolated at 60 Hz.
- GUI mode hides PyBullet's debug panels for a clean 3D viewport.
- Default and clamp grippers are simple attached box models; captured TCP
  offsets and masses select the active model.
- Grasping uses a fixed constraint and opening releases it.
- Insertion moves to the recorded lampbase pose.
- Drive-in adds a scripted 20 mm displacement and 60 degree rotation.
- The lampbase is visual-only because no socket mesh or cavity dimensions were
  recorded; a solid collision cylinder falsely ejects the inserted bulb.
- MIOS memory/teaching calls are acknowledged but do not persist data.
- Gravity and force control are omitted. This backend verifies bridge plumbing
  and coarse kinematics, not contact-rich robot safety or insertion physics.

The original canned server remains unchanged and does not import PyBullet.
