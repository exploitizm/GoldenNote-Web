// GoldenNote - Play the local trailer on demand.
// Copyright (C) 2026 GoldenNote contributors
// SPDX-License-Identifier: GPL-3.0-or-later

(function () {
    "use strict";

    const link = document.querySelector(".watch-trailer");
    const dialog = document.getElementById("trailer");
    if (!link || !dialog || !dialog.showModal) {
        return;
    }
    const video = dialog.querySelector("video");
    const info = dialog.querySelector("#trailer-info");
    const credit = info.textContent;
    link.setAttribute("aria-haspopup", "dialog");
    link.addEventListener("click", function (event) {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
            return;
        }
        event.preventDefault();
        info.textContent = credit;
        dialog.showModal();
        video.src = link.href;
        video.play().catch(function (error) {
            // Native controls remain available if the browser requires another tap.
            if (dialog.open && error.name !== "NotAllowedError" && error.name !== "AbortError") {
                const download = document.createElement("a");
                download.href = link.href;
                download.download = "";
                download.textContent = "Download MP4";
                info.replaceChildren(download);
            }
        });
    });
    dialog.addEventListener("click", function (event) {
        if (event.target === dialog || event.target.closest("button, a")) {
            dialog.close();
        }
    });
    dialog.addEventListener("close", function () {
        video.pause();
        video.removeAttribute("src");
        video.load();
    });
})();
