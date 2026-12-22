// GoldenNote - Progressive enhancement for the live note-bar preview.
// Copyright (C) 2026 GoldenNote contributors
// SPDX-License-Identifier: GPL-3.0-or-later

(function () {
    "use strict";

    var stage = document.getElementById("note-stage");
    if (!stage) {
        return;
    }

    var scoreEl = document.getElementById("stage-score");
    var motionQuery = window.matchMedia
        ? window.matchMedia("(prefers-reduced-motion: reduce)")
        : null;

    var timer = null;
    var step = 0;
    var scores = [4820, 5210, 5890, 6640, 7420, 8150];

    function stopMotion() {
        stage.classList.remove("is-playing");
        if (timer !== null) {
            window.clearInterval(timer);
            timer = null;
        }
        if (scoreEl) {
            scoreEl.textContent = "6 640 pts";
        }
    }

    function startMotion() {
        if (motionQuery && motionQuery.matches) {
            stopMotion();
            return;
        }
        stage.classList.add("is-playing");
        if (scoreEl && timer === null) {
            timer = window.setInterval(function () {
                step = (step + 1) % scores.length;
                scoreEl.textContent =
                    String(scores[step]).replace(/\B(?=(\d{3})+(?!\d))/g, " ") + " pts";
            }, 1000);
        }
    }

    startMotion();

    if (motionQuery && typeof motionQuery.addEventListener === "function") {
        motionQuery.addEventListener("change", function () {
            if (motionQuery.matches) {
                stopMotion();
            } else {
                startMotion();
            }
        });
    }
})();
