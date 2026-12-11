(() => {
    const get = id => document.getElementById(id);
    const video = get("sample-video");
    const status = get("lesson-status");
    const overlay = get("playback-overlay");
    const lower = get("play-low");
    const stopButton = get("pause-demo");
    const original = get("own-high");
    const reduced = get("own-low");
    const reset = get("use-sample");
    const sample = { high: "/media/training-ground.mp4", low: "/media/training-ground-low.mp4" };
    let sources = { ...sample };
    let choice = null;
    let reachedDrop = false;
    let stallTimer;
    let session = 0;

    function stop() {
        session += 1;
        clearTimeout(stallTimer);
        video.pause();
        overlay.hidden = true;
        stopButton.disabled = true;
        choice = null;
    }

    function play() {
        const current = session;
        video.play().catch(() => {
            if (session !== current) return;
            stop();
            status.textContent = "This browser couldn't play the video. Try an H.264 MP4.";
        });
    }

    function start(quality) {
        if (!sources[quality]) return;
        stop();
        choice = quality;
        reachedDrop = false;
        video.src = sources[quality];
        stopButton.disabled = false;
        status.textContent = "Watch what happens six seconds into playback.";
        play();
    }

    function replaceSource(quality, file) {
        if (sources[quality]?.startsWith("blob:")) URL.revokeObjectURL(sources[quality]);
        sources[quality] = file ? URL.createObjectURL(file) : null;
    }

    get("play-high").addEventListener("click", () => start("high"));
    lower.addEventListener("click", () => start("low"));
    stopButton.addEventListener("click", () => {
        stop();
        status.textContent = "Stopped. Select a quality to start again.";
    });
    video.addEventListener("timeupdate", () => {
        if (!choice || reachedDrop || video.currentTime < 6) return;
        reachedDrop = true;
        if (choice === "low") {
            status.textContent = "No stall. The chunk arrived in 3 seconds while 6 seconds were ready to play.";
            return;
        }
        video.pause();
        overlay.hidden = false;
        status.textContent = "The buffer ran out. A 9-second download with 6 seconds ready leaves a 3-second stall.";
        stallTimer = setTimeout(() => {
            overlay.hidden = true;
            status.textContent = "Playback resumed. Try lower quality to compare.";
            play();
        }, 3000);
    });
    video.addEventListener("ended", () => {
        if (!choice) return;
        const result = reachedDrop
            ? (choice === "high" ? "High-quality replay finished with a 3-second stall." : "Lower-quality replay finished without a stall.")
            : "The video ended before the slowdown. Try one longer than six seconds.";
        stop();
        status.textContent = result;
    });
    original.addEventListener("change", () => {
        if (!original.files[0]) return;
        stop();
        replaceSource("high", original.files[0]);
        replaceSource("low", null);
        video.src = sources.high;
        reduced.value = "";
        reduced.disabled = false;
        lower.disabled = true;
        reset.hidden = false;
        status.textContent = "Your video is ready. Add a lower-quality copy to compare both choices.";
    });
    reduced.addEventListener("change", () => {
        stop();
        replaceSource("low", reduced.files[0]);
        lower.disabled = !sources.low;
        if (sources.low) status.textContent = "Both copies are ready. The slowdown is simulated.";
    });
    reset.addEventListener("click", () => {
        stop();
        replaceSource("high", null);
        replaceSource("low", null);
        sources = { ...sample };
        video.src = sources.high;
        original.value = reduced.value = "";
        reduced.disabled = true;
        lower.disabled = false;
        reset.hidden = true;
        status.textContent = "Bundled sample restored. Select either quality to replay.";
    });
})();
