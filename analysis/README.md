# Analysis notebooks

| Notebook | What it does |
|---|---|
| `StitchSense_analysis.ipynb` | Part 1: the threshold rule (bend past standing ≥ 50° = risky stoop) on the 11/5 data, with LOSO. The threshold is now 55°; see part 2, step 7b. |
| `activity_classifier.ipynb` | Part 2: a random-forest activity classifier on 2-second windows from all three phones (standing, squat lift, stoop lift; walking and bending without lifting once recorded), compared against the part 1 rule. It exports the model the live demo uses. |

Data: `data/<recording>/<phone>/` holds each phone's `Orientation.csv`, `Accelerometer.csv` and `Gyroscope.csv`. `labels/<recording>.csv` lists what was happening when (see `docs/recording_protocol.md`). `chamon_1203` is a walking sample converted from a live-demo log with `live_demo/log_to_csv.py`. In the notebook, `RECORDINGS` maps each recording to its person, so leave-one-subject-out hides all of a person's recordings together.

Running the notebooks (Windows + VS Code):

The notebook already has its results saved in it, so you can open it and read it without running anything. To run it yourself:

## One-time setup

1. **Install the libraries.** In a VS Code terminal, run:
   ```
   py -m pip install -r requirements.txt
   ```
2. **Add the Jupyter extension.** In VS Code, open Extensions (Ctrl+Shift+X), search for **Jupyter** (by Microsoft), and install it. Install the **Python** extension too if you don't have it.

## Each time

1. In VS Code, use File → Open Folder and choose this `analysis` folder (or the whole repo; the notebook runs from its own folder either way, so it can find `data/`).
2. Click `StitchSense_analysis.ipynb` (or `activity_classifier.ipynb`).
3. Top right, click **Select Kernel** → **Python Environments** → choose your Python (the same one `py` uses).
4. Click **Run All** at the top. Each cell runs in order and shows its table or plot underneath.

## Notebook basics

- A notebook is made of **cells**. Text cells explain; code cells run.
- Run one cell: click inside it and press **Shift+Enter** (this also moves to the next cell).
- Cells share memory, so run them top to bottom. If something looks off, use **Restart** and then **Run All**.
- Editing a code cell doesn't change anything until you run it again.

## If something goes wrong

- **`ModuleNotFoundError`:** the kernel is a different Python from the one you installed into. Pick another kernel (step 3), or run the install command again.
- **`FileNotFoundError: data/...`:** the notebook isn't running from the `analysis` folder. Open the `analysis` folder itself and run again.
- **"found X lifts, expected Y":** a trial's window or lift list doesn't match its recording. See step 10 in the notebook.
- **`No module named 'sklearn'`:** run the install command again; part 2 needs scikit-learn.

## No VS Code? Google Colab works too

Go to colab.research.google.com → Upload and choose the notebook. Then open the folder icon on the left, upload the `data` folder (keeping the same structure), and click Runtime → Run all.
