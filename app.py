"""Greenhouse Climate Nodes - security-compatible local demo.
Core simulation and crop recommendation use Python standard-library code.
Pandas, NumPy, SciPy, scikit-learn and PyTorch are not required.
Pillow is optional for local image screening; no Windows security controls are changed.
"""
import csv, glob, io, json, math, os, random, statistics
from flask import Flask, jsonify, render_template, request, make_response

try:
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 16_000_000
    PIL_AVAILABLE = True
except Exception:
    Image = None
    PIL_AVAILABLE = False

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.config["JSON_SORT_KEYS"] = False

@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cache-Control", "no-store")
    return response

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
RESULTS = os.path.join(BASE, "results")
FEATS = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
STEP_MIN = 5
DT_H = STEP_MIN / 60.0
STRATEGIES = ["none", "threshold", "hysteresis", "predictive", "pid"]
FAN_KW, MIST_KW = 0.10, 0.05

def read_safe_image(file_storage):
    if not PIL_AVAILABLE:
        raise ValueError("Image screening is unavailable because the optional Pillow image library is not available under this laptop's security policy. The dashboard and simulations can still run.")
    if not file_storage or not file_storage.filename:
        raise ValueError("Choose an image file.")
    raw = file_storage.read(app.config["MAX_CONTENT_LENGTH"] + 1)
    if not raw or len(raw) > app.config["MAX_CONTENT_LENGTH"]:
        raise ValueError("Image must be non-empty and smaller than 8 MB.")
    try:
        probe = Image.open(io.BytesIO(raw))
        if probe.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Only JPEG, PNG and WEBP images are accepted.")
        if probe.width > 4096 or probe.height > 4096:
            raise ValueError("Image dimensions must not exceed 4096 × 4096 pixels.")
        probe.verify()
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        image.thumbnail((320, 320))
        return image
    except ValueError:
        raise
    except Exception:
        raise ValueError("The uploaded file is not a valid supported image.")

def finite_number(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False

def percentile(values, q):
    vals = sorted(float(x) for x in values)
    if not vals:
        return 0.0
    pos = (len(vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return vals[lo]
    return vals[lo] * (hi - pos) + vals[hi] * (pos - lo)

def load():
    rows, used = [], []
    for path in sorted(glob.glob(os.path.join(DATA, "*.csv"))):
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if not reader.fieldnames or not set(FEATS + ["label"]).issubset(reader.fieldnames):
                    continue
                for row in reader:
                    try:
                        item = {feature: float(row[feature]) for feature in FEATS}
                        label = str(row["label"]).strip().lower()
                        if label and all(math.isfinite(v) for v in item.values()):
                            item["label"] = label
                            rows.append(item)
                    except (TypeError, ValueError, KeyError):
                        continue
                used.append(os.path.basename(path))
        except (OSError, UnicodeError):
            continue
    # Do not silently train on fabricated crop examples.
    if not rows:
        rows = [
            {"N": 90.0, "P": 42.0, "K": 43.0, "temperature": 20.0, "humidity": 80.0, "ph": 6.5, "rainfall": 200.0, "label": "sample_crop_a"},
            {"N": 40.0, "P": 60.0, "K": 20.0, "temperature": 28.0, "humidity": 65.0, "ph": 6.8, "rainfall": 100.0, "label": "sample_crop_b"},
        ]
        used = ["fallback_sample_data"]
    # Deduplicate rows deterministically.
    unique = {}
    for row in rows:
        key = tuple(row[f] for f in FEATS) + (row["label"],)
        unique[key] = row
    return list(unique.values()), used

df, SOURCES = load()
PROF = {}
for crop in sorted({row["label"] for row in df}):
    crop_rows = [row for row in df if row["label"] == crop]
    PROF[crop] = {}
    for feature in FEATS:
        values = [row[feature] for row in crop_rows]
        PROF[crop][feature] = [
            round(percentile(values, 0.15), 1),
            round(statistics.fmean(values), 1),
            round(percentile(values, 0.85), 1)
        ]
DEFAULT_CROP = "rice" if "rice" in PROF else sorted(PROF)[0]

# Transparent nearest-centroid crop suggestion fallback. It is not Random Forest.
CENTROIDS = {}
SCALES = {}
for crop in PROF:
    crop_rows = [r for r in df if r["label"] == crop]
    CENTROIDS[crop] = [statistics.fmean(r[f] for r in crop_rows) for f in FEATS]
    SCALES[crop] = [max(1.0, statistics.pstdev([r[f] for r in crop_rows])) if len(crop_rows) > 1 else 1.0 for f in FEATS]
CROP_MODEL_TYPE = "Python standard-library nearest-centroid model (not Random Forest)"


def compute_importance():
    """Feature importance = ANOVA F-ratio (between-crop variance / within-crop variance),
    normalised so the seven values add up to 1. Pure standard library."""
    groups = {}
    for row in df:
        groups.setdefault(row["label"], []).append(row)
    n_total, k = len(df), len(groups)
    scores = {}
    for f in FEATS:
        grand = statistics.fmean(row[f] for row in df)
        between = within = 0.0
        for rows_c in groups.values():
            vals = [r[f] for r in rows_c]
            mean_c = statistics.fmean(vals)
            between += len(vals) * (mean_c - grand) ** 2
            within += sum((v - mean_c) ** 2 for v in vals)
        if k > 1 and n_total > k and within > 0:
            scores[f] = (between / (k - 1)) / (within / (n_total - k))
        else:
            scores[f] = 0.0
    total = sum(scores.values())
    if total <= 0:
        return {f: 1.0 / len(FEATS) for f in FEATS}
    return {f: scores[f] / total for f in FEATS}


def cross_validate(folds=5, seed=42):
    """Deterministic k-fold accuracy of the same nearest-centroid method."""
    idx = list(range(len(df)))
    random.Random(seed).shuffle(idx)
    accs = []
    for fold in range(folds):
        test = set(idx[fold::folds])
        cents, scales = {}, {}
        by_crop = {}
        for i in idx:
            if i not in test:
                by_crop.setdefault(df[i]["label"], []).append(df[i])
        for crop, rows_c in by_crop.items():
            cents[crop] = [statistics.fmean(r[f] for r in rows_c) for f in FEATS]
            scales[crop] = [max(1.0, statistics.pstdev([r[f] for r in rows_c])) if len(rows_c) > 1 else 1.0
                            for f in FEATS]
        hit = 0
        for i in test:
            row = df[i]
            best = min(cents, key=lambda c: sum(((row[f] - cents[c][j]) / scales[c][j]) ** 2
                                                for j, f in enumerate(FEATS)))
            hit += (best == row["label"])
        accs.append(hit / max(1, len(test)))
    return accs


IMP = compute_importance()
_FOLDS = cross_validate() if len(PROF) > 1 and len(df) >= 20 else [0.0]
CV_MEAN = statistics.fmean(_FOLDS)
CV_STD = statistics.pstdev(_FOLDS) if len(_FOLDS) > 1 else 0.0
ACC = _FOLDS[0]  # fold 0 = a 20% hold-out test split

def crop_scores(values):
    distances = {}
    for crop in PROF:
        d2 = sum(((values[i] - CENTROIDS[crop][i]) / SCALES[crop][i]) ** 2 for i in range(len(FEATS)))
        distances[crop] = math.sqrt(d2 / len(FEATS))
    raw = {crop: 1.0 / max(distance, 0.05) for crop, distance in distances.items()}
    total = sum(raw.values()) or 1.0
    return sorted(((crop, score / total) for crop, score in raw.items()), key=lambda item: -item[1])

def vpd(t, h):
    return 0.6108 * math.exp(17.27 * t / (t + 237.3)) * (1 - h / 100)

def limits(crop):
    p = PROF.get(crop, PROF[DEFAULT_CROP])
    return p["temperature"][0], p["temperature"][2], p["humidity"][0], p

SCENARIOS = {
    "normal": {"temp_bias": 0.0, "hum_bias": 0.0, "solar_mult": 1.0},
    "heatwave": {"temp_bias": 6.5, "hum_bias": -15.0, "solar_mult": 1.3},
    "cold_night": {"temp_bias": -5.0, "hum_bias": 5.0, "solar_mult": 0.8},
    "humid_monsoon": {"temp_bias": 1.0, "hum_bias": 25.0, "solar_mult": 0.5},
}
def vpd(t, h):
    """Vapour pressure deficit (kPa)."""
    return 0.6108 * math.exp(17.27 * t / (t + 237.3)) * (1 - h / 100)


def limits(crop):
    p = PROF.get(crop, PROF[DEFAULT_CROP])
    return p["temperature"][0], p["temperature"][2], p["humidity"][0], p


SCENARIOS = {
    "normal": {"temp_bias": 0.0, "hum_bias": 0.0, "solar_mult": 1.0},
    "heatwave": {"temp_bias": 6.5, "hum_bias": -15.0, "solar_mult": 1.3},
    "cold_night": {"temp_bias": -5.0, "hum_bias": 5.0, "solar_mult": 0.8},
    "humid_monsoon": {"temp_bias": 1.0, "hum_bias": 25.0, "solar_mult": 0.5},
}


# ------------------------------------------------------------------ simulation
def alert_texts(crop, T, thi, exceeded, on):
    """SMS + spoken text (en/hi/te). Wording differs when the fan starts *before* the limit."""
    name = crop.capitalize()
    if on and exceeded:
        sms = f"ALERT [{name}]: {T:.1f}°C exceeds upper limit {thi:.1f}°C. Fan ON."
        sp = {"en": f"Attention farmer. Alert for {crop}. Temperature is {T:.1f} degrees, above the limit of {thi:.1f}. Exhaust fan activated.",
              "hi": f"किसान ध्यान दें। {crop} के लिए चेतावनी। तापमान {T:.1f} डिग्री है, जो {thi:.1f} डिग्री की सीमा से अधिक है। पंखा चालू कर दिया गया है।",
              "te": f"రైతు సోదరులకు హెచ్చరిక. {crop} పంట వద్ద ఉష్ణోగ్రత {T:.1f} డిగ్రీలు, గరిష్ట పరిమితి {thi:.1f} డిగ్రీలు దాటింది. ఫ్యాన్ ఆన్ చేయబడింది."}
    elif on:
        sms = f"NOTICE [{name}]: {T:.1f}°C and rising towards limit {thi:.1f}°C. Fan ON in advance."
        sp = {"en": f"Notice for {crop}. Temperature is {T:.1f} degrees and rising towards the limit of {thi:.1f}. Fan started in advance.",
              "hi": f"{crop} के लिए सूचना। तापमान {T:.1f} डिग्री है और {thi:.1f} डिग्री की सीमा की ओर बढ़ रहा है। पंखा पहले से चालू कर दिया गया है।",
              "te": f"{crop} పంట సూచన. ఉష్ణోగ్రత {T:.1f} డిగ్రీలు, గరిష్ట పరిమితి {thi:.1f} డిగ్రీల వైపు పెరుగుతోంది. ముందుగానే ఫ్యాన్ ఆన్ చేయబడింది."}
    else:
        sms = f"UPDATE [{name}]: Temperature back to {T:.1f}°C. Fan OFF."
        sp = {"en": f"Update for {crop}. Temperature has returned to {T:.1f} degrees. Fan switched off.",
              "hi": f"{crop} के लिए अपडेट। तापमान सामान्य होकर {T:.1f} डिग्री पर आ गया है। पंखा बंद कर दिया गया है।",
              "te": f"{crop} పంట అప్డేట్. ఉష్ణోగ్రత సాధారణ స్థాయి {T:.1f} డిగ్రీలకు తగ్గింది. ఫ్యాన్ ఆఫ్ చేయబడింది."}
    return sms, sp


def simulate_engine_step(step_idx, T, H, prev_T, fan, mist, crop, strat,
                         off=0.0, scenario="normal", seed=7, integral_err=0.0):
    """One 5-minute step. Strategies: none | threshold | hysteresis | predictive | pid."""
    tlo, thi, hlo, p = limits(crop)
    # Daytime permits a warmer band; the night target is tighter.
    simulated_hour = (step_idx * STEP_MIN / 60.0) % 24
    thi += 1.0 if 6 <= simulated_hour < 18 else -1.0
    t_target = (tlo + thi) / 2.0
    sc = SCENARIOS.get(scenario, SCENARIOS["normal"])

    rng = random.Random(seed * 100003 + step_idx)
    hr = step_idx * DT_H
    s = math.sin(2 * math.pi * (hr - 9) / 24)          # peaks at 15:00
    outside = t_target + 8 * s * sc["solar_mult"] + sc["temp_bias"] + rng.gauss(0, .4)
    d = T - prev_T                                       # trend, degC per step

    new_integral = integral_err
    if strat == "none":
        nf = False
    elif strat == "threshold":
        nf = T > thi
    elif strat == "hysteresis":
        nf = T > thi or (fan and T > thi - 1.5)
    elif strat == "predictive":
        nf = (T + 6 * d > thi - .3) or (fan and T > thi - 1.5)
    else:  # PID, set-point just under the upper limit, with anti-windup
        err = T - (thi - 0.5)
        if err < -1.0:
            new_integral = integral_err * 0.9          # decay when far below set-point
        else:
            new_integral = min(1.5, max(0.0, integral_err + err * DT_H))
        u = 1.0 * err + 1.5 * new_integral + 2.0 * d
        nf = u > 0.3 or (fan and u > -0.3)

    nm = H < hlo or (mist and H < hlo + 5)
    switched = nf != fan
    event = sms = speech = None
    if switched:
        mins = step_idx * STEP_MIN
        clock = f"{mins // 60:02d}:{mins % 60:02d}"
        exceeded = T > thi
        if nf:
            why = f"temp {T:.1f}°C above limit {thi:.1f}°C" if exceeded else f"temp {T:.1f}°C rising towards {thi:.1f}°C"
        else:
            why = f"temp back to {T:.1f}°C"
        event = f"{clock}  Fan {'ON' if nf else 'OFF'} ({why})"
        sms, speech = alert_texts(crop, T, thi, exceeded, nf)

    cooling = 0.35 if nf else 0.0
    new_T = T + .08 * (outside + (3 + off) * max(0, s) - T) - cooling
    target_H = p["humidity"][1] - 15 * s + sc["hum_bias"]
    new_H = H + .06 * (target_H - H) - .12 * (new_T - T) + (1.2 if nm else 0) - (0.4 if nf else 0)
    new_H = float(min(100, max(20, new_H)))

    return {"step": step_idx, "hour": round(hr, 3), "T": round(new_T, 2), "H": round(new_H, 2),
            "fan": bool(nf), "mist": bool(nm), "switched": switched,
            "kwh": (FAN_KW * nf + MIST_KW * nm) * DT_H,
            "vpd": round(vpd(new_T, new_H), 3),
            "in_range": (tlo <= new_T <= thi) and (new_H >= hlo),
            "event": event, "integral_err": round(new_integral, 4),
            "sms_alert": sms, "speech_text": speech,
            "tlo": tlo, "thi": thi, "hlo": hlo}


def run(crop, strat, off, scenario="normal", seed=7):
    """Full 24 h run (288 steps) -> (time-in-range %, kWh, switches, mean VPD)."""
    tlo, thi, _, p = limits(crop)
    T, H = (tlo + thi) / 2, p["humidity"][1]
    prev, fan, mist, integ = T, False, False, 0.0
    kwh = sw = ok = 0
    vp = 0.0
    for i in range(288):
        r = simulate_engine_step(i, T, H, prev, fan, mist, crop, strat, off, scenario, seed, integ)
        prev, T, H, fan, mist, integ = T, r["T"], r["H"], r["fan"], r["mist"], r["integral_err"]
        kwh += r["kwh"]; sw += int(r["switched"]); ok += int(r["in_range"]); vp += r["vpd"]
    return ok / 288 * 100, kwh, sw, vp / 288


# ---------------------------------------------------------------------- routes
@app.route("/")
def index():
    leaf_dataset = {"image_count": 0, "annotation_file_count": 0, "total_boxes": 0, "classes": {}}
    manifest_path = os.path.join(DATA, "annotated_leaf_dataset", "dataset_manifest.json")
    if os.path.isfile(manifest_path):
        with open(manifest_path, encoding="utf-8") as handle:
            leaf_dataset = json.load(handle)
        leaf_dataset["total_boxes"] = sum(
            item["bounding_box_count"] for item in leaf_dataset.get("classes", {}).values()
        )
    return render_template("index.html", crops=sorted(PROF), scenarios=list(SCENARIOS),
                           default_crop=DEFAULT_CROP, leaf_dataset=leaf_dataset)



@app.route("/api/leaf_dataset")
def api_leaf_dataset():
    """Report the bundled YOLO-annotated agricultural image dataset."""
    folder = os.path.join(DATA, "annotated_leaf_dataset")
    manifest_path = os.path.join(folder, "dataset_manifest.json")
    if not os.path.isfile(manifest_path):
        return jsonify(available=False, message="Annotated leaf dataset is not installed.")
    with open(manifest_path, encoding="utf-8") as handle:
        info = json.load(handle)
    return jsonify(available=True, **info)


@app.route("/api/model")
def api_model():
    return jsonify(accuracy=ACC, cv_mean=CV_MEAN, cv_std=CV_STD, importance=IMP,
                   rows=len(df), crops=len(PROF), sources=SOURCES,
                   model=CROP_MODEL_TYPE,
                   note="Importance = ANOVA F-ratio of each reading across crops. Accuracies come from a 20% hold-out split and 5-fold cross-validation of the nearest-centroid model used for suggestions.")

@app.route("/api/profile/<crop>")
def api_profile(crop):
    if crop not in PROF:
        return jsonify(error="Unknown crop"), 404
    tlo, thi, hlo, p = limits(crop)
    return jsonify(T0=(tlo + thi) / 2, H0=p["humidity"][1], tlo=tlo, thi=thi, hlo=hlo)

@app.route("/api/recommend", methods=["POST"])
def api_recommend():
    payload = request.get_json(silent=True) or {}
    missing = [feature for feature in FEATS if payload.get(feature) in (None, "")]
    if missing:
        return jsonify(error=f"Missing feature values: {', '.join(missing)}"), 400
    try:
        values = [float(payload[f]) for f in FEATS]
        if not all(math.isfinite(value) for value in values):
            return jsonify(error="All input values must be finite numbers."), 400
        top = crop_scores(values)[:3]
        best = top[0][0]
        tips = []
        for feature, value in zip(FEATS, values):
            lo, _, hi = PROF[best][feature]
            if value < lo:
                tips.append(f"{feature} is {value:g}, below the usual {lo:g}–{hi:g} for {best}.")
            elif value > hi:
                tips.append(f"{feature} is {value:g}, above the usual {lo:g}–{hi:g} for {best}.")
        return jsonify(top=[{"crop": crop, "p": round(score * 100, 1)} for crop, score in top],
                       profile=PROF[best],
                       tips=tips or [f"All inputs are inside the typical range for {best}."],
                       model=CROP_MODEL_TYPE)
    except (TypeError, ValueError) as err:
        return jsonify(error=str(err)), 400


@app.route("/api/simulate_step", methods=["POST"])
def api_simulate_step():
    b = request.get_json(silent=True) or {}
    try:
        crop = b.get("crop", DEFAULT_CROP)
        strat = b.get("strategy", "predictive")
        if crop not in PROF or strat not in STRATEGIES:
            return jsonify(error="Invalid crop or strategy"), 400
        scenario = b.get("scenario", "normal")
        if scenario not in SCENARIOS:
            return jsonify(error="Invalid weather scenario"), 400
        return jsonify(simulate_engine_step(
            int(b.get("step", 0)), float(b["T"]), float(b["H"]), float(b["prev_T"]),
            bool(b.get("fan", False)), bool(b.get("mist", False)), crop, strat,
            float(b.get("offset", 0)), b.get("scenario", "normal"),
            int(b.get("seed", 7)), float(b.get("integral_err", 0.0))))
    except (KeyError, ValueError, TypeError) as err:
        return jsonify(error=f"Bad request: {err}"), 400


@app.errorhandler(413)
def upload_too_large(_error):
    return jsonify(error="The uploaded image is too large. Please use an image under 8 MB."), 413


@app.route("/api/batch_simulate", methods=["POST"])
def api_batch_simulate():
    prm = request.get_json(silent=True) or {}
    preferred = [c for c in ("rice", "maize", "coffee", "banana", "grapes") if c in PROF]
    crops = prm.get("crops") or (preferred if len(preferred) >= 3 else sorted(PROF)[:5])
    scenarios = prm.get("scenarios") or list(SCENARIOS)
    seeds = prm.get("seeds") or [7, 42, 123]
    rows = []
    for crop in crops:
        for scenario in scenarios:
            for seed in seeds:
                for offset in (-1, 0, 2):
                    for strategy in STRATEGIES:
                        tir, kwh, switches, mean_vpd = run(crop, strategy, offset, scenario, seed)
                        rows.append({"crop": crop, "scenario": scenario, "seed": seed, "offset": offset,
                                     "strategy": strategy, "time_in_range_pct": round(tir, 2),
                                     "energy_kwh": round(kwh, 3), "switch_count": switches,
                                     "mean_vpd_kpa": round(mean_vpd, 3)})
    summary = {}
    for strategy in STRATEGIES:
        subset = [r for r in rows if r["strategy"] == strategy]
        if not subset:
            continue
        def mean(key):
            return statistics.fmean(r[key] for r in subset)
        def std(key):
            return statistics.pstdev(r[key] for r in subset) if len(subset) > 1 else 0.0
        summary[strategy] = {
            "time_in_range_pct_mean": round(mean("time_in_range_pct"), 2),
            "time_in_range_pct_std": round(std("time_in_range_pct"), 2),
            "energy_kwh_mean": round(mean("energy_kwh"), 3),
            "energy_kwh_std": round(std("energy_kwh"), 3),
            "switch_count_mean": round(mean("switch_count"), 2),
            "switch_count_std": round(std("switch_count"), 2),
            "mean_vpd_kpa_mean": round(mean("mean_vpd_kpa"), 3)
        }
    controlled = {k: v for k, v in summary.items() if k != "none"}
    best = {
        "time_in_range": max(controlled, key=lambda k: controlled[k]["time_in_range_pct_mean"]),
        "energy": min(controlled, key=lambda k: controlled[k]["energy_kwh_mean"]),
        "switching": min(controlled, key=lambda k: controlled[k]["switch_count_mean"])
    } if controlled else {}
    by_sc = {}
    for scenario in scenarios:
        by_sc[scenario] = {}
        for strategy in STRATEGIES:
            subset = [r["time_in_range_pct"] for r in rows if r["scenario"] == scenario and r["strategy"] == strategy]
            if subset:
                by_sc[scenario][strategy] = round(statistics.fmean(subset), 1)
    os.makedirs(RESULTS, exist_ok=True)
    output_path = os.path.join(RESULTS, "batch_experiment_latest.csv")
    with open(output_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)
    return jsonify(total_runs=len(rows), crops=crops, scenarios=scenarios, seeds=seeds,
                   summary=summary, best=best, by_scenario=by_sc)


def leaf_colour_metrics(img):
    import colorsys
    pixels = list(img.getdata())
    total = max(1, len(pixels))
    green = yellow = brown = tissue = 0
    for red, green_channel, blue in pixels:
        h, s, v = colorsys.rgb_to_hsv(red / 255.0, green_channel / 255.0, blue / 255.0)
        h *= 360.0
        if s > 0.18 and v > 0.15:
            if h >= 70 and h <= 170:
                green += 1
                tissue += 1
            elif 38 <= h < 70 and s > 0.35 and v > 0.45:
                yellow += 1
                tissue += 1
            elif 8 <= h < 38 and s > 0.30 and v < 0.65:
                brown += 1
                tissue += 1
    return {
        "leaf_area_pct": tissue / total * 100.0,
        "healthy_green_pct": green / max(tissue, 1) * 100.0,
        "chlorosis_level_pct": yellow / max(tissue, 1) * 100.0,
        "necrosis_spots_pct": brown / max(tissue, 1) * 100.0
    }

@app.route("/api/analyze_image", methods=["POST"])
def api_analyze_image():
    f = request.files.get("image")
    if not f or not f.filename:
        return jsonify(error="No image file provided."), 400
    if not PIL_AVAILABLE:
        return jsonify(error="Image screening is unavailable because Pillow is blocked or unavailable. Other dashboard features remain available."), 503
    try:
        img = read_safe_image(f)
        metrics = leaf_colour_metrics(img)
        def num(name, default):
            try:
                value = float(request.form.get(name, default))
                return value if math.isfinite(value) else default
            except (TypeError, ValueError):
                return default
        temp, hum = num("current_temp", 24.0), num("current_hum", 75.0)
        v = vpd(temp, hum)
        green = metrics["healthy_green_pct"] / 100.0
        yellow = metrics["chlorosis_level_pct"] / 100.0
        brown = metrics["necrosis_spots_pct"] / 100.0
        out = {"crop_inferred": request.form.get("crop", "Target crop"), **metrics,
               "vpd_kpa": round(v, 2), "severity": "NORMAL",
               "findings": "Leaf tissue looks uniformly green.",
               "action_plan": "Keep the current ventilation and misting schedule.",
               "note": "Colour-based screening only. It is not a trained disease detector. Confirm with an agricultural expert before treatment."}
        if metrics["leaf_area_pct"] < 5:
            out.update(severity="LOW", findings="Not enough leaf tissue detected in the photo.",
                       action_plan="Retake the photo close to a single leaf, in daylight, on a plain background.")
        elif brown > 0.10:
            out.update(severity="HIGH", findings=f"Brown-colour pattern covers about {brown*100:.0f}% of detected leaf tissue.",
                       action_plan="Inspect the leaf and growing conditions. This colour pattern does not identify a disease.")
        elif yellow > 0.15:
            out.update(severity="MEDIUM", findings=f"Yellow-colour pattern affects about {yellow*100:.0f}% of detected leaf tissue.",
                       action_plan="Check watering and soil conditions; confirm with a qualified agricultural adviser.")
        return jsonify(out)
    except ValueError as err:
        return jsonify(error=str(err)), 400
    except Exception:
        return jsonify(error="Image processing failed. Try a valid JPEG, PNG or WEBP image."), 400


# ---------------------------------------------------------------- Version 3.0 feature APIs
# Anomaly screening below is a transparent range check, not a trained ML model.

# In-memory demonstration history: cleared when the Flask process restarts.
IRRIGATION_HISTORY = []
IRRIGATION_TOTAL_LITRES = 0.0
IRRIGATION_PUMP_ON = False

@app.route("/api/v3/irrigation", methods=["POST"])
def api_v3_irrigation():
    global IRRIGATION_TOTAL_LITRES, IRRIGATION_PUMP_ON
    b = request.get_json(silent=True) or {}
    try:
        moisture = float(b.get("soil_moisture", 50))
        target = float(b.get("target", 45))
        automatic = b.get("automatic", True) is True
        step_minutes = float(b.get("step_minutes", 5))
        if not all(math.isfinite(x) for x in (moisture, target, step_minutes)):
            raise ValueError("Inputs must be finite numbers.")
        if not (0 <= moisture <= 100 and 0 <= target <= 100):
            raise ValueError("Moisture and target must be 0–100%.")
        if not (0.01 <= step_minutes <= 60):
            raise ValueError("Simulation step must be between 0.01 and 60 minutes.")
        previous_pump = IRRIGATION_PUMP_ON
        pump = automatic and moisture < target - 1.0
        # Approximate pump delivery: 3 L/hour. This is a configurable demo assumption.
        water_l = round((3.0 / 60.0) * step_minutes, 3) if pump else 0.0
        updated_moisture = min(target, round(moisture + water_l * 3.0, 2)) if pump else moisture
        IRRIGATION_TOTAL_LITRES = round(IRRIGATION_TOTAL_LITRES + water_l, 3)
        IRRIGATION_PUMP_ON = pump
        event = {
            "time": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
            "soil_moisture_before": round(moisture, 2),
            "soil_moisture_after": round(updated_moisture, 2),
            "target": round(target, 2), "pump": "ON" if pump else "OFF",
            "water_litres": water_l,
            "event": ("Pump started" if pump and not previous_pump else
                      "Pump stopped" if not pump and previous_pump else
                      "Watering" if pump else "Moisture sufficient / automatic mode off")
        }
        IRRIGATION_HISTORY.append(event)
        del IRRIGATION_HISTORY[:-100]
        return jsonify(pump_on=pump, soil_moisture=round(moisture, 2),
                       updated_soil_moisture=updated_moisture, target=target,
                       water_this_step_litres=water_l,
                       total_water_litres=IRRIGATION_TOTAL_LITRES,
                       history=IRRIGATION_HISTORY[-12:],
                       message=("Pump ON: soil moisture is below target." if pump else
                                "Pump OFF: target moisture reached." if automatic else
                                "Pump OFF: automatic irrigation is disabled."),
                       note="Simulation only. Assumed pump flow is 3 L/hour; no physical pump or sensor is connected.")
    except (TypeError, ValueError) as e:
        return jsonify(error=str(e)), 400

@app.route("/api/v3/irrigation/history", methods=["GET"])
def api_v3_irrigation_history():
    return jsonify(history=IRRIGATION_HISTORY[-100:],
                   total_water_litres=IRRIGATION_TOTAL_LITRES,
                   pump_on=IRRIGATION_PUMP_ON,
                   note="In-memory demo history; it resets when the app restarts.")

@app.route("/api/v3/analytics", methods=["POST"])
def api_v3_analytics():
    b = request.get_json(silent=True) or {}; nodes = b.get("nodes", [])
    if not isinstance(nodes, list) or not nodes: return jsonify(error="Provide node readings."), 400
    rows=[]
    for i,n in enumerate(nodes):
        try:
            t=float(n.get("temperature", 0)); h=float(n.get("humidity", 0)); soil=float(n.get("soil_moisture", 0)); energy=float(n.get("energy_kwh", 0))
            rows.append({"node":str(n.get("node", f"Node {i+1}")),"temperature":round(t,1),"humidity":round(h,1),"soil_moisture":round(soil,1),"energy_kwh":round(energy,3),"climate_score":round(max(0,100-abs(t-25)*3-abs(h-70)*.5-abs(soil-50)*.35),1)})
        except (TypeError,ValueError): continue
    if not rows:return jsonify(error="No valid node readings."),400
    best=max(rows,key=lambda x:x["climate_score"])
    return jsonify(nodes=rows,best_node=best["node"],average_temperature=round(statistics.fmean([x["temperature"] for x in rows]),1),average_humidity=round(statistics.fmean([x["humidity"] for x in rows]),1),total_energy_kwh=round(sum(x["energy_kwh"] for x in rows),3),note="Climate score is a transparent illustrative index, not a crop-yield prediction.")

@app.route("/api/v3/analytics/report", methods=["POST"])
def api_v3_analytics_report():
    """Create a downloadable CSV snapshot for the currently supplied three nodes."""
    from flask import make_response
    b = request.get_json(silent=True) or {}
    nodes = b.get("nodes", [])
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 3:
        return jsonify(error="Provide readings for one to three nodes."), 400
    rows = []
    for i, node in enumerate(nodes):
        try:
            rows.append({
                "node": str(node.get("node", f"Node {i+1}"))[:32],
                "temperature_c": float(node["temperature"]),
                "humidity_pct": float(node["humidity"]),
                "soil_moisture_pct": float(node["soil_moisture"]),
                "energy_kwh": float(node.get("energy_kwh", 0))
            })
        except (KeyError, TypeError, ValueError):
            return jsonify(error="Invalid node data."), 400
    buf = io.StringIO(); writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys())); writer.writeheader(); writer.writerows(rows); out = buf.getvalue()
    response = make_response(out)
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = 'attachment; filename="greenhouse_node_snapshot.csv"'
    return response

@app.route("/api/v3/anomaly", methods=["POST"])
def api_v3_anomaly():
    b = request.get_json(silent=True) or {}
    try:
        vals = [float(b[k]) for k in ("temperature", "humidity", "soil_moisture", "ph", "vpd")]
        if not all(math.isfinite(x) for x in vals):
            raise ValueError("All sensor values must be finite.")
        temperature, humidity, soil, ph, vpd_value = vals
        alerts = []
        if not 5 <= temperature <= 45: alerts.append("temperature outside demo reference range")
        if not 20 <= humidity <= 100: alerts.append("humidity outside demo reference range")
        if not 0 <= soil <= 100: alerts.append("soil moisture outside 0–100%")
        if not 0 <= ph <= 14: alerts.append("pH outside 0–14")
        if not 0 <= vpd_value <= 5: alerts.append("VPD outside demo reference range")
        unusual = bool(alerts)
        return jsonify(status="ANOMALY" if unusual else "NORMAL",
                       anomaly_score=None,
                       message="; ".join(alerts) if alerts else "Readings are inside the simple demonstration ranges.",
                       model="Rule-based range screening (no machine-learning model)",
                       disclaimer="Demonstration only. Set limits using calibrated greenhouse sensors and crop-specific agronomy advice.")
    except (KeyError, TypeError, ValueError) as e:
        return jsonify(error=str(e)), 400


@app.route("/api/v3/energy", methods=["POST"])
def api_v3_energy():
    b=request.get_json(silent=True) or {}
    try:
        solar=float(b.get("solar_kw",1.2)); hours=float(b.get("sun_hours",5)); fan=float(b.get("fan_kwh",.4)); pump=float(b.get("pump_kwh",.2)); light=float(b.get("light_kwh",.8))
        if min(solar,hours,fan,pump,light)<0 or hours>24:raise ValueError("Energy inputs must be non-negative; sun hours cannot exceed 24.")
        generated=solar*hours; used=fan+pump+light
        return jsonify(generated_kwh=round(generated,2),used_kwh=round(used,2),surplus_kwh=round(max(0,generated-used),2),grid_required_kwh=round(max(0,used-generated),2),solar_share_pct=round(min(100,generated/max(used,.001)*100),1),note="Estimates use the entered panel rating and assumed daily sunlight; not a live power meter.")
    except (TypeError,ValueError) as e:return jsonify(error=str(e)),400

@app.route("/api/v3/weather", methods=["POST"])
def api_v3_weather():
    b=request.get_json(silent=True) or {}; base=float(b.get("temperature",25)); hum=float(b.get("humidity",70)); scenario=b.get("scenario","normal")
    if scenario not in SCENARIOS:return jsonify(error="Unknown scenario."),400
    sc=SCENARIOS[scenario]; forecast=[]
    for hour in range(0,25,3):
        diurnal=math.sin(2*math.pi*(hour-9)/24)
        forecast.append({"hour":f"{hour:02d}:00","temperature":round(base+4*diurnal+sc["temp_bias"]*.35,1),"humidity":round(min(100.0, max(20.0, hum-9*diurnal+sc["hum_bias"]*.35)),1),"risk":"HIGH HEAT" if base+4*diurnal+sc["temp_bias"]*.35>32 else "HUMID" if hum-9*diurnal+sc["hum_bias"]*.35>85 else "NORMAL"})
    return jsonify(forecast=forecast,source="Scenario-based 24-hour simulation",disclaimer="This is not a live meteorological forecast. Connect a weather provider for real forecasts.")

@app.route("/api/v3/nutrients", methods=["POST"])
def api_v3_nutrients():
    b=request.get_json(silent=True) or {}
    try:
        n,pv,k=[float(b[k]) for k in ("N","P","K")]; ph=float(b.get("ph",6.5)); ec=float(b.get("ec",1.5)); crop=str(b.get("crop","selected crop"))
        if min(n,pv,k,ec)<0 or not 0<=ph<=14 or ec>20:raise ValueError("NPK and EC must be non-negative; pH must be 0–14 and EC at most 20 dS/m.")
        findings=[]
        for name,val in (("Nitrogen",n),("Phosphorus",pv),("Potassium",k)):
            if val<20:findings.append(f"{name} is low relative to this demo's screening threshold.")
            elif val>120:findings.append(f"{name} is high; avoid adding more until soil testing confirms need.")
        if ph<5.5:findings.append("Soil is acidic; confirm with a calibrated pH test.")
        elif ph>7.5:findings.append("Soil is alkaline; check crop-specific pH suitability.")
        if ec<0.5:findings.append("EC is low in this illustrative screen; verify nutrient availability with a calibrated meter.")
        elif ec>3.5:findings.append("EC is elevated in this illustrative screen; check for salt accumulation and confirm with a soil/water test.")
        if not findings:findings=["No nutrient warning from the simple screening thresholds."]
        return jsonify(crop=crop,EC_dS_m=ec,findings=findings,recommendation="Use a crop-specific soil test and local agronomy guidance before applying fertilizer.",note="NPK units and screening thresholds are illustrative; EC is in dS/m. These are not fertilizer prescriptions.")
    except (KeyError,TypeError,ValueError) as e:return jsonify(error=str(e)),400

@app.route("/api/v3/disease", methods=["POST"])
def api_v3_disease():
    """Optional YOLO inference. Labels remain generic until source meanings are confirmed."""
    import tempfile
    weights = os.path.join(BASE, "runs", "leaf_detection", "greenhouse_leaf_model", "weights", "best.pt")
    if not os.path.isfile(weights):
        return jsonify(error="No trained detector weights found yet. Run train_leaf_detector.py after PyTorch/Ultralytics are approved by your Windows administrator.",
                       model_ready=False, classes={"0": "class_0", "1": "class_1"}), 503
    upload = request.files.get("image")
    if not upload or not upload.filename:
        return jsonify(error="Choose a leaf image first."), 400
    ext = os.path.splitext(upload.filename)[1].lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        return jsonify(error="Use a JPEG, PNG or WEBP image."), 400
    raw = upload.read(app.config["MAX_CONTENT_LENGTH"] + 1)
    if not raw or len(raw) > app.config["MAX_CONTENT_LENGTH"]:
        return jsonify(error="Image must be non-empty and smaller than 8 MB."), 400
    temp_path = None
    try:
        from ultralytics import YOLO
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(raw)
            temp_path = tmp.name
        model = YOLO(weights)
        results = model.predict(source=temp_path, imgsz=512, conf=0.25, verbose=False)
        detections = []
        for result in results:
            for box in result.boxes:
                class_id = int(box.cls.item())
                detections.append({
                    "class_id": class_id,
                    "class_name": {0: "class_0", 1: "class_1"}.get(class_id, "unknown"),
                    "confidence_pct": round(float(box.conf.item()) * 100, 1),
                    "box_xyxy": [round(float(v), 1) for v in box.xyxy[0].tolist()]
                })
        return jsonify(model_ready=True, detections=detections,
                       count=len(detections),
                       note="Experimental object detections only. Class 0/1 meanings were not supplied; these outputs do not diagnose plant health or disease.")
    except Exception as exc:
        return jsonify(error="The detector could not load or run. Check the administrator-approved PyTorch/Ultralytics installation. Details: " + str(exc),
                       model_ready=False), 503
    finally:
        if temp_path and os.path.exists(temp_path):
            try: os.remove(temp_path)
            except OSError: pass


if __name__ == "__main__":
    # Enable debug explicitly during local development only.
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
