# GridMind Lab: development history

GridMind Lab was written on the team computer, on top of the research code of this repository; its first commits, made in a local branch of this repository before October 24, 2026, are kept there as a git bundle. From October 24, 2026 the app was developed in its own local repository, whose commits are listed below. On December 2, 2026 the app was added to this repository under `lab/`, so that the code behind the live paper test, the experiment re-runs and the thesis figures can be read and checked by anyone.

| Date | Change |
|---|---|
| October 24, 2026 | GridMind Lab as a local app: shared agents, live paper test, finance page |
| October 25, 2026 | Exe launcher, splash screen, desktop-ready layout fixes and background-task lifetime fix |
| October 25, 2026 | Run every thesis experiment in one go; cap the PPO ablation at 4 parallel trainings for 16 GB RAM |
| October 25, 2026 | Thesis figures in one run; live steps also run at every sign-in |
| October 25, 2026 | Daily PDF report on the desktop; 15-day live test; clock-change fixes |
| October 25, 2026 | Public daily report and GitHub summary without prices; PPO left out of finance on its training months; LF output |
| October 25, 2026 | Report: singular figure caption for one agent; quieter live log |
| October 26, 2026 | Experiments: downside-risk evaluation |
| October 26, 2026 | Thesis figures: data windows after the confirmatory test |
| October 26, 2026 | Reproduction table: only the October 25 re-run |
| October 29, 2026 | Live tasks: wake the computer for the daily runs and run again after the screen is unlocked |
| December 2, 2026 | Thesis figures: live window ends with the last delivery day; every agent labelled |
| December 2, 2026 | Added to the thesis repository under `lab/`: paths relative to the repository, a stricter price check before publishing, `verify_live_schedules.py` |
