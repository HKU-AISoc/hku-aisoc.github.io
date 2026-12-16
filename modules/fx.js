// Terminal effects for every page in src/ ("A · Terminal Pro").
// Loaded synchronously in <head>, right after toploader.js. The looks are in styles/general.css
// ("Terminal effects"); this file only moves things.
//
//   type    <span class="nw" data-fx-type>cat faq.md</span>
//           The command is typed, with a block cursor, once its line has been on screen for a moment.
//           One command at a time, in page order.
//   out     <span class="nw" data-fx-type="out">cat faq.md</span>
//           As above, and what follows the command's line (its next siblings, up to the next command
//           line) is its output: it prints line by line after the command. The rows of a .cmds or
//           .fx-log list print one by one.
//           data-fx-step="170" on the command sets the delay between two output lines in ms (default 70).
//           The looks of .fx-log are in the page that uses it (src/home.html).
//   count   <p class="num" data-fx-count>19</p>   a spinner (| / - \), then the number.
//   tui     In a .cmds list, the arrow keys, j / k, Home and End move between the rows.
//   status  The footer status bar (built by toploader.js) is live: NORMAL / INSERT / VISUAL, the
//           command behind the link under the pointer (":e faq.md"), the scroll position and the time
//           in Hong Kong. From 901px it is docked to the bottom of the window, unless the page says
//           <html data-no-dock> (a page with its own bar at the bottom).
//
// Rules
//   - Enhancement only. All content is in the HTML. Without this file or without JavaScript, everything
//     is simply there. Under prefers-reduced-motion nothing is typed or printed, and the interactive
//     parts (tui, status) still work.
//   - Nothing moves: text that waits is transparent and keeps its place, and it stays in the Tab order
//     and in the accessibility tree. Focus landing on waiting output shows it at once.
//   - The typing and printing play once per page per tab session (and again on a reload).
//   - Failsafe: if the page has not started 4 s after arming, it is disarmed and everything shows.

(function () {
    "use strict";

    var root = document.documentElement;
    var still = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    var page = typeof currentPage === "function" ? currentPage() : window.location.pathname;
    var SEEN_KEY = "aisoc-fx-seen";
    var state = { ready: false };

    // Has this page already played in this tab? (A reload plays again.)
    var seen = false, seenList = "";
    try {
        seenList = window.sessionStorage.getItem(SEEN_KEY) || "";
        var nav = window.performance && performance.getEntriesByType ? performance.getEntriesByType("navigation")[0] : null;
        seen = ("|" + seenList + "|").indexOf("|" + page + "|") >= 0 && !(nav && nav.type === "reload");
    } catch (e) { /* storage blocked: play */ }

    // Waiting output is hidden with :has() before the first paint; a browser without it gets no motion
    var canWait = !!(window.CSS && CSS.supports && CSS.supports("selector(:has(*))")) && "IntersectionObserver" in window;
    var armed = !still && !seen && canWait;
    if (armed) {
        root.classList.add("fx-armed");
        window.setTimeout(function () { if (!state.ready) root.classList.remove("fx-armed"); }, 4000);
        try {
            if (("|" + seenList + "|").indexOf("|" + page + "|") < 0) window.sessionStorage.setItem(SEEN_KEY, seenList ? seenList + "|" + page : page);
        } catch (e) { /* plays on every visit */ }
    }
    if (!root.hasAttribute("data-no-dock")) root.classList.add("fx-dock");

    function $(s, r) { return (r || document).querySelector(s); }
    function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
    function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
    function motion() { return root.classList.contains("fx-armed"); }
    function hkTime() {
        var d = new Date(Date.now() + 8 * 36e5), p = function (n) { return (n < 10 ? "0" : "") + n; };
        return p(d.getUTCHours()) + ":" + p(d.getUTCMinutes());
    }

    // ---------------------------------------------------------------------
    // type: one command at a time, in page order
    // .fx-ty > .fx-d (typed) .fx-at (the cell under the cursor) .fx-r (not typed yet)
    // ---------------------------------------------------------------------
    var queue = [], typing = false;
    function typeText(node, done) {
        var text = node.textContent;
        var d = el("span", "fx-d"), at = el("span", "fx-at wait"), r = el("span", "fx-r"), i = 0;
        node.setAttribute("data-fx-text", text);
        node.textContent = "";
        node.appendChild(d); node.appendChild(at); node.appendChild(r);
        node.classList.add("fx-ty");
        function draw() { d.textContent = text.slice(0, i); at.textContent = text.charAt(i); r.textContent = text.slice(i + 1); }
        function finish() {
            node.textContent = text;
            node.appendChild(el("span", "fx-eol"));
            window.setTimeout(function () { node.textContent = text; node.classList.remove("fx-ty"); node.classList.add("fx-done"); done(); }, 240);
        }
        function tick() {
            i++;
            if (i >= text.length) { finish(); return; }
            draw();
            window.setTimeout(tick, text.charAt(i - 1) === " " ? 90 + Math.random() * 60 : 32 + Math.random() * 60);
        }
        draw();
        window.setTimeout(function () { at.classList.remove("wait"); tick(); }, 230);
    }
    function pump() {
        if (typing || !queue.length) return;
        var node = queue.shift();
        if (node.classList.contains("fx-done") || !motion()) { settle(node); pump(); return; }
        typing = true;
        typeText(node, function () {
            typing = false;
            printGroup(node.getAttribute("data-fx-then"), Number(node.getAttribute("data-fx-step") || 70));
            window.setTimeout(pump, 160);
        });
    }
    function enqueue(node) {
        if (queue.indexOf(node) >= 0 || node.classList.contains("fx-ty") || node.classList.contains("fx-done")) return;
        queue.push(node);
        queue.sort(function (a, b) { return a.compareDocumentPosition(b) & 4 ? -1 : 1; });
        pump();
    }

    // ---------------------------------------------------------------------
    // out: the output of a command, line by line (hard cuts, like a terminal)
    // ---------------------------------------------------------------------
    function tagOutputs() {
        $$('[data-fx-type="out"]').forEach(function (cmd, n) {
            var line = cmd.parentElement, name = "g" + n, sib;
            cmd.setAttribute("data-fx-then", name);
            for (sib = line.nextElementSibling; sib; sib = sib.nextElementSibling) {
                if (sib.querySelector(":scope > [data-fx-type]")) break; // the next command line
                if (sib.matches(".cmds, .fx-log")) $$(":scope > li", sib).forEach(function (li) { li.setAttribute("data-fx-out", name); });
                else sib.setAttribute("data-fx-out", name);
            }
        });
        $$("[data-fx-type]").forEach(function (cmd) {
            cmd.classList.add("fx-live");
            // a command that is not laid out (a closed panel) could never scroll into view: leave it as it is
            if (!cmd.getClientRects().length) settle(cmd);
        });
    }
    function printGroup(name, step) {
        if (!name) return;
        $$('[data-fx-out="' + name + '"]').forEach(function (n, i) {
            window.setTimeout(function () { n.classList.add("fx-shown"); }, 120 + i * step);
        });
    }
    // Shown as it is, without animation
    function settle(cmd) {
        var name = cmd.getAttribute("data-fx-then");
        if (!cmd.classList.contains("fx-ty")) cmd.classList.add("fx-done");
        if (name) $$('[data-fx-out="' + name + '"]').forEach(function (n) { n.classList.add("fx-shown"); });
    }

    // ---------------------------------------------------------------------
    // count: a number "loads" behind a spinner
    // ---------------------------------------------------------------------
    var SPIN = ["|", "/", "-", "\\"];
    function spin(node, order) {
        var value = node.textContent, sr = el("span", "sr-only", value), vis = el("span", "fx-spin"), f = 0;
        var until = 420 + order * 190, t0 = performance.now();
        vis.setAttribute("aria-hidden", "true");
        node.classList.add("fx-done");
        node.textContent = ""; node.appendChild(sr); node.appendChild(vis);
        (function tick() {
            if (performance.now() - t0 >= until) { node.textContent = value; return; }
            vis.textContent = SPIN[f++ % 4];
            window.setTimeout(tick, 85);
        })();
    }

    // ---------------------------------------------------------------------
    // Triggers. An effect starts when its element has stayed on screen for a moment, so something
    // that only passes through the window during a jump or a smooth scroll does not play unseen.
    // ---------------------------------------------------------------------
    function watch() {
        var counts = $$("[data-fx-count]"), timers = [];
        var io = new IntersectionObserver(function (entries) {
            entries.forEach(function (e) {
                var node = e.target, i = timers.length;
                while (i--) if (timers[i].node === node) { window.clearTimeout(timers[i].t); timers.splice(i, 1); }
                if (!e.isIntersecting || e.intersectionRatio < 0.6) {
                    // Gone through the top before it could play (End, a fling): shown as it is, with its
                    // output. Nothing would start it again, and its output may already be on screen.
                    if (e.boundingClientRect.bottom < 72 && node.hasAttribute("data-fx-type") && queue.indexOf(node) < 0 &&
                        !node.classList.contains("fx-ty") && !node.classList.contains("fx-done")) settle(node);
                    return;
                }
                timers.push({ node: node, t: window.setTimeout(function () {
                    io.unobserve(node);
                    if (node.classList.contains("fx-done")) return;
                    if (node.hasAttribute("data-fx-count")) spin(node, counts.indexOf(node)); else enqueue(node);
                }, 220) });
            });
        }, { threshold: 0.6, rootMargin: "0px 0px -6% 0px" });
        $$("[data-fx-type], [data-fx-count]").forEach(function (n) { io.observe(n); });

        // Output that comes on screen while its command is already above the window (arriving from below,
        // a link to a section further down, scroll restoration) is shown at once: never an empty box.
        var ioOut = new IntersectionObserver(function (entries) {
            entries.forEach(function (e) {
                if (!e.isIntersecting || e.target.classList.contains("fx-shown")) return;
                var cmd = $('[data-fx-then="' + e.target.getAttribute("data-fx-out") + '"]');
                if (cmd && !cmd.classList.contains("fx-ty") && !cmd.classList.contains("fx-done") && cmd.getBoundingClientRect().bottom < 72) settle(cmd);
            });
        });
        $$("[data-fx-out]").forEach(function (n) { ioOut.observe(n); });

        // Keyboard: when focus lands on output that is still waiting, its group prints at once
        document.addEventListener("focusin", function (e) {
            var o = e.target.closest ? e.target.closest("[data-fx-out]:not(.fx-shown)") : null;
            var cmd = o ? $('[data-fx-then="' + o.getAttribute("data-fx-out") + '"]') : null;
            if (cmd) settle(cmd);
        });
    }

    // ---------------------------------------------------------------------
    // tui: arrow keys inside a command list (only while focus is in the list)
    // ---------------------------------------------------------------------
    function tui() {
        $$(".cmds").forEach(function (list) {
            list.addEventListener("keydown", function (e) {
                if (e.altKey || e.ctrlKey || e.metaKey) return;
                var links = $$("a", list), i = links.indexOf(document.activeElement), to = -1;
                if (i < 0) return;
                if (e.key === "ArrowDown" || e.key === "j") to = Math.min(links.length - 1, i + 1);
                else if (e.key === "ArrowUp" || e.key === "k") to = Math.max(0, i - 1);
                else if (e.key === "Home") to = 0;
                else if (e.key === "End") to = links.length - 1;
                else if (e.key === "Escape") { links[i].blur(); return; }
                if (to < 0) return;
                e.preventDefault();
                links[to].focus();
            });
        });
    }

    // ---------------------------------------------------------------------
    // status: the footer status bar
    // ---------------------------------------------------------------------
    var modeEl = null, fileEl = null, posEl = null, clockEl = null, fileName = "";
    function isField(n) {
        return !!n && (n.tagName === "TEXTAREA" || n.tagName === "SELECT" || n.isContentEditable ||
            (n.tagName === "INPUT" && !/^(checkbox|radio|button|submit|range|file|color)$/.test(n.type)));
    }
    function setMode() {
        var m = "normal";
        if (isField(document.activeElement)) m = "insert";
        else if (window.getSelection && String(window.getSelection()).length) m = "visual";
        modeEl.setAttribute("data-m", m);
        modeEl.textContent = m.toUpperCase();
    }
    function setPos() {
        var max = document.documentElement.scrollHeight - window.innerHeight, y = window.scrollY || 0;
        // like vim: Top, Bot, All, or 1% to 99%
        posEl.textContent = max <= 4 ? "All" : y <= 2 ? "Top" : y >= max - 2 ? "Bot" : Math.min(99, Math.max(1, Math.round(y / max * 100))) + "%";
    }
    function showFile(text) {
        fileEl.textContent = text == null ? fileName : text;
        fileEl.classList.toggle("is-hint", text != null);
    }
    // The vim command behind a link. Pages are called what their own prompt calls them (STATUS_FILE in toploader.js).
    function linkHint(a) {
        var href = a.getAttribute("href") || "", file;
        if (!href || /^javascript:/i.test(href)) return null;
        if (href.charAt(0) === "#") return href === "#top" ? ":norm gg" : ":/" + href;
        if (/^mailto:/.test(href)) return ":!mail " + href.slice(7).split("?")[0];
        if (/^https?:/.test(href)) return ":!open " + href.replace(/^https?:\/\/(www\.)?/, "").split(/[?#]/)[0].replace(/\/$/, "");
        if (/#APAISyll$/.test(href)) return ":e freshmen-guide/syllabus/";
        file = href.replace(/^\.\//, "").split("#")[0];
        try { file = decodeURIComponent(file); } catch (e) { /* keep the raw name */ }
        if (!file) return null;
        return ":e " + (typeof STATUS_FILE === "object" && Object.prototype.hasOwnProperty.call(STATUS_FILE, file) ? STATUS_FILE[file] : file);
    }
    function onLinkIn(e) {
        var a = e.target.closest ? e.target.closest("a[href]") : null, f = document.activeElement;
        // a link focused from the keyboard keeps its hint, whatever the resting pointer is over
        if (e.type === "mouseover" && f && f.matches && f.matches("a:focus-visible")) return;
        if (a && !a.closest(".statusbar")) showFile(linkHint(a));
    }
    function onLinkOut(e) {
        var a = e.target.closest ? e.target.closest("a[href]") : null, f = document.activeElement;
        if (e.type === "mouseout" && f && f.matches && f.matches("a:focus-visible")) return;
        if (a) showFile(null);
    }
    function status() {
        var bar = $(".statusbar");
        if (!bar) return;
        modeEl = $(".mode", bar); fileEl = $(".file", bar);
        if (!modeEl || !fileEl) return;
        fileName = fileEl.textContent;
        // position and clock are decoration: the reader's software already knows both
        posEl = el("span", "pos"); clockEl = el("span", "clock");
        posEl.setAttribute("aria-hidden", "true"); clockEl.setAttribute("aria-hidden", "true");
        bar.insertBefore(clockEl, $(".copy", bar)); bar.insertBefore(posEl, $(".copy", bar));
        var setClock = function () { clockEl.textContent = hkTime() + " HKT"; };
        setMode(); setPos(); setClock();
        window.setInterval(setClock, 15000);
        var queued = false;
        window.addEventListener("scroll", function () {
            if (queued) return;
            queued = true;
            window.requestAnimationFrame(function () { queued = false; setPos(); });
        }, { passive: true });
        window.addEventListener("resize", setPos);
        window.addEventListener("load", setPos);
        document.addEventListener("focusin", function (e) { setMode(); onLinkIn(e); });
        document.addEventListener("focusout", function (e) { window.setTimeout(setMode, 0); onLinkOut(e); });
        document.addEventListener("selectionchange", setMode);
        document.addEventListener("mouseover", onLinkIn);
        document.addEventListener("mouseout", onLinkOut);
    }

    // ---------------------------------------------------------------------
    // Start
    // ---------------------------------------------------------------------
    function start() {
        if (state.ready) return;
        try {
            if (typeof loadModules === "function") loadModules(); // the status bar must exist
            if (motion()) { tagOutputs(); watch(); }
            tui();
            status();
        } catch (e) {
            root.classList.remove("fx-armed");
            throw e;
        } finally {
            state.ready = true;
        }
    }
    // If anything throws later, nothing may stay invisible
    window.addEventListener("error", function () { root.classList.remove("fx-armed"); });
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
