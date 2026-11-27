# Lab 08: Computer Vision Fundamentals

**Problem.** Give the robot vision: detect a person in the camera image and turn that into head movement, so the robot keeps looking at whoever is in front of it.

**Approach.** I ran SunFounder's Face Track example with the vilib library and watched the processed stream in a browser at `http://<robot-ip>:9000/mjpg`. Then I read how the code turns a detection into motion. (We didn't have a red ball, so we skipped Ball Track.)

**Results.** The head followed a person around the room, and the robot wagged and barked once when it first saw someone. Report: [L08_Computer_Vision_Trilok_Kalani_ITAI2374.pdf](results/L08_Computer_Vision_Trilok_Kalani_ITAI2374.pdf)

How it works:
- `Vilib.human_detect_switch(True)` turns on detection, and the script reads `human_x` and `human_y` from `detect_obj_parameter`.
- The error from the image center (320, 240) moves the head one small step per loop, with yaw limited to ±80° and pitch to ±30°.
- A dead zone (15 px horizontal, 25 px vertical) stops the head from twitching on detection jitter.
- Sound direction points the head roughly first, and vision then locks on. That's simple sensor fusion.

**How to run**

```bash
cd ~/pidog/examples
sudo python3 7_face_track.py
```

Python packages are listed in `requirements.txt`. The full robot setup is in the [course README](../README.md).

**Data.** No dataset or training. Person detection runs live on 640x480 camera frames using vilib's built-in detector, and no images were saved.

**What I learned.** Almost every vision-guided robot runs the same loop: capture, detect, measure the error, move to reduce it. Small details like the dead zone, the angle limits and a once-per-sighting flag are a line or two each, but without them the behavior looks broken. I reused this sound-then-vision idea in my capstone, where Boxy turns toward the voice that said its name.
