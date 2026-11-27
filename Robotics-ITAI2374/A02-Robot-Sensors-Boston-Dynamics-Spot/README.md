# A02: Robot sensors one-pager, Boston Dynamics Spot

**Problem.** Pick a real robot and explain how it senses, decides and acts.

**Approach.** I chose Spot because it has the same four-legged body plan as the PiDog at about a hundred times the mass. The one-pager covers its stereo cameras, IMU and joint encoders, the bolt-on inspection payloads (LiDAR, thermal, acoustic), and its twelve joint actuators, using Boston Dynamics' published specs. I drew the sense, process, decide, act pipeline with matplotlib.

**Result.** [A02_Robot_Sensors_Spot_Trilok_Kalani_ITAI2374.pdf](results/A02_Robot_Sensors_Spot_Trilok_Kalani_ITAI2374.pdf)

![Spot sensing pipeline](results/pipeline.png)

**How to run the figure code**

```bash
pip install -r requirements.txt
cd results
python ../code/pipeline_figure.py    # writes pipeline.png
```

**Data.** No dataset. Specs come from Boston Dynamics' published information about Spot. The figure is drawn from values typed into the script.

**What I learned.** Spot's built-in sensing is mostly for walking safely. The sensors that do the actual job (inspection) are separate payloads, which is a useful way to think about any robot design.
