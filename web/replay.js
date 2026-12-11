const byId = id => document.getElementById(id);
const controls = byId("controls");
const canvas = byId("chart");
const context = canvas.getContext("2d");
const slider = byId("time");
const policies = [["baseline", "#81bcf5", "Baseline"], ["candidate", "#b9e482", "Adaptive"]];
let replayData;
let duration = 1;
let menu;

const metrics = [
    ["Average proxy quality / 100", "quality", value => value.toFixed(2)],
    ["Data transferred (MB)", "transferred_mb", value => value.toFixed(2)],
    ["Quality per MB", "quality_per_mb", value => value.toFixed(3)],
    ["Rebuffer ratio", "rebuffer_ratio", value => (value * 100).toFixed(2) + "%"],
    ["Total rebuffering time (s)", "rebuffering_s", value => value.toFixed(2)],
    ["Startup time (s)", "startup_s", value => value.toFixed(2)],
    ["Bitrate changes", "bitrate_changes", value => String(value)],
];

async function request(query = "") {
    const response = await fetch("/replay" + query, { headers: { Accept: "application/json" } });
    let data;
    try { data = await response.json(); }
    catch { throw new Error("The server returned an unreadable response."); }
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
    return data;
}

function formatTime(value) { return `${Number(value).toFixed(1)} s`; }

function eventLanes(events, x) {
    const ends = [];
    return events.map(event => {
        const title = `${event.label} · ${event.time_s}s`;
        const width = context.measureText(title).width + 8;
        const left = Math.max(0, Math.min(canvas.clientWidth - width, x(event.time_s) - width / 2));
        let lane = ends.findIndex(end => left > end + 8);
        if (lane < 0) lane = ends.length;
        ends[lane] = left + width;
        return { event, title, left, width, lane };
    });
}

function draw() {
    if (!replayData || !canvas.clientWidth) return;
    const width = canvas.clientWidth;
    context.font = "12px system-ui, sans-serif";
    const left = 58, right = width - 14;
    const x = time => left + (right - left) * Math.max(0, Math.min(duration, time)) / duration;
    const events = (replayData.shocks || []).filter(event => event.time_s <= duration);
    const labels = eventLanes(events, x);
    const top = 28 + (labels.length ? Math.max(...labels.map(item => item.lane)) + 1 : 0) * 17;
    const trackHeight = 58, trackGap = 27;
    const trackTop = row => top + row * (trackHeight + trackGap);
    const chartHeight = trackTop(2) + trackHeight + 25;
    canvas.style.height = `${chartHeight}px`;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(chartHeight * ratio);
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, chartHeight);
    context.font = "12px ui-monospace, monospace";
    context.textBaseline = "alphabetic";

    const allSteps = policies.flatMap(([key]) => replayData[key].steps);
    const maximum = values => Math.max(1, ...values);
    const networkMax = maximum(replayData.network.map(([, rate]) => rate));
    const bufferMax = maximum(allSteps.map(step => step.buffer_s));
    const rateMax = maximum(replayData.levels);
    const tracks = [
        ["Bandwidth (kbps)", networkMax],
        ["Buffer at arrival (s)", bufferMax],
        ["Selected bitrate (kbps)", rateMax],
    ];
    const y = (row, value) => trackTop(row) + trackHeight * (1 - Math.max(0, value) / tracks[row][1]);
    tracks.forEach(([label, peak], row) => {
        context.fillStyle = "#dae3e7";
        context.fillText(label, left, trackTop(row) - 6);
        context.fillText(String(Math.round(peak)), 3, trackTop(row) + 10);
        context.fillText("0", 29, trackTop(row) + trackHeight);
        context.strokeStyle = "#354653";
        context.strokeRect(left, trackTop(row), right - left, trackHeight);
    });

    function line(points, row, color, dashed = false) {
        if (!points.length) return;
        context.beginPath();
        context.strokeStyle = color;
        context.lineWidth = 1.8;
        context.setLineDash(dashed ? [5, 4] : []);
        points.forEach(([time, value], index) => {
            if (index) context.lineTo(x(time), y(row, value));
            else context.moveTo(x(time), y(row, value));
        });
        context.stroke();
        context.setLineDash([]);
    }

    const network = replayData.network.filter(([time]) => time <= duration);
    const bandwidth = network.flatMap(([time, rate], index) => [
        [time, rate], [network[index + 1]?.[0] ?? duration, rate],
    ]);
    line(bandwidth, 0, "#e0bd74");
    for (const [key, color] of policies) {
        const steps = replayData[key].steps;
        const dashed = key === "candidate";
        line([[0, 0], ...steps.map(step => [step.finished_at, step.buffer_s])], 1, color, dashed);
        line(steps.flatMap(step => {
            const rate = replayData.levels[step.level];
            return [[step.started_at, rate], [step.finished_at, rate]];
        }), 2, color, dashed);
        context.fillStyle = "#f4f1e8";
        for (const step of steps.filter(item => item.stall_s > 0)) {
            context.fillRect(x(step.finished_at) - 1.5, trackTop(2) + trackHeight - (dashed ? 8 : 4), 3, 7);
        }
    }

    const eventColors = { bandwidth_drop: "#ff987f", signal_loss: "#ff6179", recovery: "#68d6b2" };
    for (const item of labels) {
        const px = x(item.event.time_s);
        context.strokeStyle = eventColors[item.event.type] || "#ff987f";
        context.setLineDash([3, 3]);
        context.beginPath();
        context.moveTo(px, top - 3);
        context.lineTo(px, trackTop(2) + trackHeight);
        context.stroke();
        context.setLineDash([]);
        context.fillStyle = "#101820";
        context.fillRect(item.left, 3 + item.lane * 17, item.width, 15);
        context.fillStyle = eventColors[item.event.type] || "#ff987f";
        context.fillText(item.title, item.left + 4, 14 + item.lane * 17);
    }

    const cursor = Number(slider.value);
    context.strokeStyle = "#ffffff";
    context.lineWidth = 1;
    context.beginPath();
    context.moveTo(x(cursor), top);
    context.lineTo(x(cursor), trackTop(2) + trackHeight);
    context.stroke();
    context.fillStyle = "#dae3e7";
    context.fillText("0 s", left, chartHeight - 4);
    context.textAlign = "right";
    context.fillText(`${duration.toFixed(0)} s`, right, chartHeight - 4);
    context.textAlign = "start";

    let rate = replayData.network[0]?.[1] ?? 0;
    for (const [time, sample] of replayData.network) {
        if (time > cursor) break;
        rate = sample;
    }
    const details = policies.map(([key, , label]) => {
        const steps = replayData[key].steps;
        const current = steps.find(step => step.started_at <= cursor && step.finished_at > cursor);
        let last;
        for (const step of steps) if (step.finished_at <= cursor) last = step;
        const levelText = current ? `${replayData.levels[current.level]} kbps` : "downloads complete";
        return `${label}: ${levelText}, last buffer ${(last?.buffer_s ?? 0).toFixed(1)}s${last?.stall_s ? `, ${last.stall_s.toFixed(1)}s rebuffer` : ""}`;
    });
    const activeEvents = events.filter(event => Math.abs(event.time_s - cursor) < .6)
        .map(event => `${event.label} (${event.from_kbps}→${event.to_kbps} kbps)`);
    byId("readout").textContent = `${formatTime(cursor)} · ${rate.toFixed(0)} kbps at selected time · ${details.join(" · ")}${activeEvents.length ? ` · ${activeEvents.join(" · ")}` : ""}`;
}

function renderMetrics(data) {
    const rows = metrics.map(([label, field, format]) => {
        const row = document.createElement("tr");
        const name = document.createElement("th");
        name.scope = "row";
        name.textContent = label;
        row.append(name);
        for (const [key] of policies) row.insertCell().textContent = format(data[key].summary[field]);
        return row;
    });
    byId("metrics").replaceChildren(...rows);
    const notes = data.experiment.insights.map(note => {
        const item = document.createElement("li");
        item.textContent = note;
        return item;
    });
    byId("insights").replaceChildren(...notes);
    renderExperiment(data.experiment);
}

function renderExperiment(experiment) {
    const source = experiment.source;
    const meta = [
        ["Experiment ID", experiment.experiment_id],
        ["Scenario / source", `${source.name} (${source.id})`],
        ["Trace file · SHA-256", `${source.file} · ${source.sha256}`],
        ["Clip · SHA-256", `${experiment.clip.name} · ${experiment.clip.sha256}`],
        ["Policy parameters", JSON.stringify(experiment.policy_parameters.adaptive_configuration)],
        ["Simulation configuration", JSON.stringify(experiment.simulation)],
        ["Shock events", experiment.shock_events.length ? experiment.shock_events.map(event => `${event.label} ${event.time_s}s`).join("; ") : "None detected"],
    ];
    const dl = byId("experiment-meta");
    const children = [];
    for (const [label, value] of meta) {
        const term = document.createElement("dt");
        const detail = document.createElement("dd");
        term.textContent = label;
        detail.textContent = value;
        children.push(term, detail);
    }
    dl.replaceChildren(...children);
}

async function run(event) {
    event?.preventDefault();
    const button = byId("run-button");
    button.disabled = true;
    byId("status").textContent = "Running both policies against the selected trace…";
    byId("results").hidden = true;
    replayData = undefined;
    try {
        const params = new URLSearchParams({ clip: byId("clip").value });
        const scenario = byId("scenario").value;
        if (scenario) params.set("source", `scenario:${scenario}`);
        else params.set("trace", byId("trace").value);
        const data = await request(`?${params}`);
        replayData = data;
        duration = Math.ceil(Math.max(...policies.map(([key]) => data[key].ended_at)));
        slider.max = duration;
        slider.value = 0;
        renderMetrics(data);
        byId("results").hidden = false;
        byId("status").textContent = `${data.baseline.steps.length} segments replayed per policy on ${data.source_name}.`;
        draw();
    } catch (error) {
        replayData = undefined;
        byId("status").textContent = `Replay unavailable: ${error.message}`;
    } finally {
        button.disabled = false;
    }
}

function updateScenarioDescription() {
    const chosen = menu?.scenarios.find(item => item.id === byId("scenario").value);
    byId("scenario-description").textContent = chosen
        ? `${chosen.description} Selecting a scenario uses its fixed CSV trace; the normal/custom trace menu is ignored for this run.`
        : "No scenario selected. The normal or custom trace above will be used.";
}

async function start() {
    try {
        menu = await request();
        for (const [id, values, initial] of [
            ["clip", menu.clips, "football"], ["trace", menu.traces, "mobile"],
        ]) {
            byId(id).replaceChildren(...values.map(value => new Option(value, value)));
            if (values.includes(initial)) byId(id).value = initial;
        }
        const scenarioOptions = [new Option("Choose a scenario…", ""),
            ...menu.scenarios.map(item => new Option(item.name, item.id))];
        byId("scenario").replaceChildren(...scenarioOptions);
        updateScenarioDescription();
        await run();
    } catch (error) {
        byId("status").textContent = `Could not load the replay menu: ${error.message}`;
    }
}

controls.addEventListener("submit", run);
byId("scenario").addEventListener("change", updateScenarioDescription);
slider.addEventListener("input", draw);
byId("download-experiment").addEventListener("click", () => {
    if (!replayData?.experiment) return;
    const blob = new Blob([JSON.stringify(replayData.experiment, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `experiment-${replayData.experiment.experiment_id}.json`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
});
new ResizeObserver(draw).observe(canvas);
start();
