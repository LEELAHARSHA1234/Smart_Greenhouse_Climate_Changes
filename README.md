# Greenhouse Climate Nodes – Version 3.0

A Flask-based greenhouse research simulator. Version 3.0 preserves the Version 2.5 dashboard and adds smart irrigation, three-node analytics, Isolation Forest anomaly screening, solar energy estimation, scenario-based 24-hour weather simulation, nutrient screening, and an experimental leaf image classifier. The existing crop advisor, single-node simulation, voice/SMS text alerts, leaf colour screening, model evidence, weather scenarios and experiment export remain available.

## Windows setup and run

Install Python 3.10–3.12 from python.org and select “Add Python to PATH”. In PowerShell, from this folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. You do not need to activate the environment. Run commands using `.venv\\Scripts\\python.exe` directly. Do not change Windows security or execution policies to run this project. Chart.js loads from a CDN, so charts require an internet connection.

## Version 2.5 features retained

- Node 1/2/3 maintain separate crop, temperature, humidity, soil-moisture, fan/mister, controller, energy and fault state.
- Each node supports Threshold, Hysteresis, Predictive and PID control, and can be paused independently.
- The simulated clock advances in five-minute steps. Its day/night period adjusts the allowable upper-temperature band by +1 °C from 06:00–18:00 and −1 °C overnight. The node panel schedules estimated grow lighting overnight at 0.20 kW.
- Per-node fault options: sensor failure (error flagged), disconnection (node pauses), and abnormal reading (displayed as +18 °C).
- Batch experiments compare time in range, estimated daily kWh, switching and VPD across controllers. The UI reports energy savings against fixed threshold; raw CSV is saved to `results/batch_experiment_latest.csv`.

## Project structure

- `app.py` — Flask routes, crop model, climate engine, batch analytics and image screening.
- `templates/index.html` — responsive dashboard and browser-side simulation controls.
- `data/Crop_recommendation.csv` — training data for the crop recommender.
- `requirements.txt` — Python runtime dependencies.
- `results/` — generated batch result CSVs.

## Analysis and limitations

The project was a Version 2.4 single-node Flask dashboard. Its existing climate engine already implemented the four requested controller strategies, and its batch endpoint already aggregated daily energy consumption. The key gap was that the live dashboard did not instantiate separate node state; the new multi-node panel now owns three separate client-side states while reusing the existing simulation API.

Day/night threshold adaptation is in the climate engine and therefore applies to both the new node panel and the original live simulator. Night lighting consumption is estimated in the node view; the existing cross-controller batch experiment still compares fan/mister energy only, so its controller savings are directly comparable. Faults are demonstrations, not hardware fault detection. Soil moisture is a bounded illustrative state driven by mister activity. Crop model performance depends on the supplied dataset and should not be treated as agronomic validation. Leaf analysis remains an HSV colour heuristic, not a trained disease diagnostic.

The source was inspected and updated. This environment did not have a runnable Python interpreter (the `python`/`py` commands resolve to disabled Windows app aliases), so the Flask server and browser interaction could not be launched here. Install Python as above to run it locally.

## Version 3.0 additions

- **Smart automatic irrigation:** evaluates simulated soil moisture against a target, applies a 3-percentage-point hysteresis gap, and estimates water use. No pump hardware is connected.
- **Advanced three-node analytics:** compares the three live node states and reports a transparent illustrative climate score, averages, and energy total. The score is not a yield prediction.
- **AI sensor anomaly screening:** Isolation Forest model trained on synthetic reference readings flags unusual combinations of temperature, humidity, soil moisture, pH and VPD. Replace synthetic training data with calibrated site data before research or deployment.
- **Solar energy optimization:** estimates daily solar generation, actuator consumption, surplus and grid requirement from user-entered assumptions.
- **Weather forecasting:** produces a 24-hour, three-hour-step scenario simulation for normal, heatwave, cold-night and humid-monsoon conditions. It is not a live meteorological forecast.
- **Nutrient management:** screens NPK and pH values using illustrative thresholds and recommends laboratory testing rather than prescribing fertilizer.
- **AI-assisted leaf pattern classifier:** extracts green/yellow/brown colour features and applies a Random Forest classifier trained on synthetic examples. It identifies broad visual patterns only; it is not trained to diagnose pathogens.

## Run and verify Version 3.0

Use the Windows setup steps above. The added API routes are under `/api/v3/`. After starting Flask, open the **V3 Intelligence Suite** navigation link. Existing crop recommendation, climate strategies, batch experiments, multilingual alerts, node fault simulation and original HSV leaf screening remain in place.

### Research integrity and limitations

This is a software-only simulation; it does not connect to physical sensors, pumps, solar inverters or weather services. The anomaly and leaf classifiers use synthetic training data, so their scores are demonstrations and must not be presented as validated real-world accuracy. The weather forecast is scenario-based, nutrient thresholds are illustrative, and energy/water values are estimates.


## Version 3.0.1 — irrigation and local security update

### Added / improved
- Automatic irrigation simulation monitors a selected simulated node every 3 seconds while enabled.
- Pump hysteresis: starts below target moisture minus 1 percentage point and stops at the target.
- Water use is estimated using an assumed 3 L/hour pump flow; cumulative use and recent event history are shown.
- Three-node comparison can export a CSV snapshot.
- Nutrient screening now includes EC (dS/m), alongside NPK and pH.
- Uploaded leaf images are decoded in memory only, limited to JPEG/PNG/WEBP, 8 MB and 4096 × 4096 pixels.
- Adds browser security headers and keeps Flask bound to 127.0.0.1 with debug/reloader disabled.

### Run safely on Windows 11
1. Extract this ZIP to a folder you own.
2. Open that folder in VS Code.
3. Create and activate a virtual environment:
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
4. Install dependencies:
   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```
5. Start locally:
   ```powershell
   python app.py
   ```
6. Open `http://127.0.0.1:5000`.

### Laptop security notes
- The app listens only on localhost (127.0.0.1); it is not exposed to your Wi-Fi/LAN.
- Debug mode and the reloader are disabled. Do not change host to `0.0.0.0` or enable debug mode on a laptop.
- Uploaded images are validated and processed in memory; the app does not save or execute uploads.
- Keep Windows Defender and Windows updates enabled; install Python packages only from trusted sources.
- This is not antivirus software and does not secure the entire laptop. Do not upload private photos or sensitive files.
- Irrigation history is held in memory and resets when the Flask process restarts.
- Weather, solar, sensor data, disease pattern classification and irrigation are demonstrations. No physical sensors, pumps, solar inverter, live weather service, or validated disease dataset are connected.
- The disease classifier is trained on synthetic colour-feature samples; it is not a trained plant-pathology model and cannot diagnose a pathogen.

\n## Dashboard refresh and technology stack
The interface now uses a responsive dark navy and teal greenhouse-control dashboard layout.
The application uses four web programming technologies:
- Python: Flask backend, data processing and model execution.
- HTML: dashboard structure and forms.
- CSS: responsive styling and dashboard theme.
- JavaScript: browser interactions, charts and simulated live updates.

The greenhouse readings and actuator actions are software simulations unless connected to
external hardware. Leaf screening is image/colour-based screening, not a clinically or
agronomically validated disease diagnosis. The dashboard does not secure the whole laptop;
security headers and localhost binding protect this demo application only.

## Corrected package layout

The frontend is separated into three maintainable files:

```text
templates/index.html       # Flask/Jinja markup and small runtime data bootstrap
static/css/style.css       # responsive dark navy / teal dashboard theme
static/js/dashboard.js     # charts, controls, simulations and API calls
```

`index.html` references the static assets with Flask's `url_for` helper. The
dashboard is intentionally a local, software-only simulation: it does not
connect to real sensors, actuators, weather services, or a field-validated AI
system.

## Verification notes

- Python bytecode compilation and JavaScript syntax checks were run on this
  corrected package.
- The bundled Python runtime did not initially include Flask or the scientific
  dependencies, and dependency installation could not complete in this
  workspace. Run the setup commands above to perform the live Flask/browser
  checks on a normal Python installation.
- The batch experiment endpoint writes `results/batch_experiment_latest.csv`
  when used. That generated file is not included until an experiment is run.


## Supplied agricultural image dataset integration

The supplied `agri_data.zip` has been added under `data/annotated_leaf_dataset/`.
It contains paired JPEG images and YOLO-format TXT annotations. The bundled
`dataset_manifest.json` records image counts, annotation counts and class-ID
statistics. The dashboard includes an Annotated Agricultural Image Dataset
section, and `/api/leaf_dataset` returns the dataset metadata as JSON.

**Important limitation:** the archive contains class IDs `0` and `1` but does
not provide their human-readable class names. The project therefore preserves
the IDs and does not claim they represent particular diseases. The existing
leaf screening feature remains the original HSV colour heuristic; this dataset
has not been used to train that classifier or a detector. To train and evaluate
a meaningful detector, first obtain the authoritative class-name mapping and
confirm the intended detection task, then split the images into train/validation
sets and train an object-detection model.


## Reduced dataset and security-compatible runtime

- The leaf dataset has been reduced to **200 image/annotation pairs**: 100 images with class ID 0 and 100 with class ID 1. Mixed-class images were excluded from this small balanced subset.
- The supplied archive does not define the human-readable meanings of class IDs 0 and 1. Do not label them as specific diseases without the original class mapping.
- The app's core climate simulation and crop suggestions use Python standard-library code. Pandas, NumPy, SciPy, scikit-learn and PyTorch are not required by this version.
- Crop suggestions use a nearest-centroid fallback, not Random Forest. No machine-learning accuracy is claimed.
- The image colour-screening feature is optional and requires Pillow. If Pillow is blocked by Windows application control, the rest of the dashboard should still run; image endpoints return a clear unavailable message.
- The 200-image dataset is included for future training. No trained YOLO weights are included. A real detector needs approved training dependencies and verified class names.
- This package does not disable, bypass, or weaken Smart App Control / Windows application-control policies. If Flask or Python itself is blocked, ask your Windows administrator to review the Code Integrity event and approve verified software through the normal policy process.


## Leaf image analysis and model training

### Browser-based colour screening
The main Leaf Health Screening card uses the browser's built-in image decoder and Canvas API. It does not require Pillow on the Flask server. It estimates green/yellow/brown colour proportions only; it is sensitive to lighting, backgrounds, leaf age and camera settings. It does not diagnose disease or measure actual tissue damage.

### Train the included 200-image YOLO dataset
The source archive did not provide semantic names for class IDs 0 and 1. The training configuration therefore preserves them as `class_0` and `class_1`. Do not rename these to diseases without an authoritative dataset legend.

1. Install the normal dashboard requirements:
   `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
2. Only after your Windows administrator has approved the official PyTorch/Ultralytics binaries, install training requirements:
   `.\.venv\Scripts\python.exe -m pip install -r requirements-train.txt`
3. Verify imports:
   `.\.venv\Scripts\python.exe -c "import torch; from ultralytics import YOLO; print('Training libraries available')"`
4. Train:
   `.\.venv\Scripts\python.exe train_leaf_detector.py --epochs 30 --imgsz 512 --batch 4 --device cpu`
5. The best checkpoint should be:
   `runs\leaf_detection\greenhouse_leaf_model\weights\best.pt`
6. Restart Flask. The Version 3 leaf detector endpoint will then attempt inference. If no checkpoint exists or PyTorch is blocked, it reports that honestly.

The 200-image dataset is small. Training success does not prove generalization. Evaluate on the held-out test split and obtain a larger independently labelled dataset before using results for real crop decisions. The model only predicts the supplied generic object classes; it does not provide disease diagnosis or health severity.

### Windows security note
This project does not disable Smart App Control, modify Code Integrity policy, add exclusions, or bypass Windows security. Your earlier logs showed blocked compiled PyTorch/SciPy/Pandas binaries. If the official PyTorch package is blocked, stop and ask the device administrator to review and approve it through the normal security-management process. Dataset splitting and app-side colour screening can still be used without PyTorch.
