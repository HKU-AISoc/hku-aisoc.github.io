// Shared header and footer for every page in src/ ("A · Terminal Pro").
//
// Pages provide <div id="title"></div> and <main class="content">…</main> inside .container,
// and call loadModules() from <body onload>. It also runs on DOMContentLoaded so the header
// appears before images finish loading. It only runs once.
//
//   #title  becomes the sticky header (brand, file-tab nav with hover dropdowns,
//           theme toggle, ./join pill, menu button);
//           the skip link and the announcement bar are inserted just before it.
//   footer  sitemap + status bar, appended after <main>.
//
// The current page is worked out from location.pathname only.
// modules/fx.js (loaded after this file) makes the status bar live and adds the terminal effects.
//
// Colour theme: <html data-theme="dark|light">. This file is loaded synchronously in <head>, so the
// attribute is set before the first paint (no flash of the wrong theme).
// By default the theme follows the time in Hong Kong (HKT = UTC+8 all year, no daylight saving):
// light from 06:00 to 19:00, dark from 19:00 to 06:00, wherever the visitor is, and an open page
// changes by itself at those times. A choice made with the header toggle replaces the schedule for
// good: it is kept in localStorage "aisoc-theme" ("light" or "dark"), so it applies on every page, in
// every tab and on later visits. Every storage access is wrapped in try/catch (sandboxed previews
// block it; the choice then holds on this page only).
// index.html repeats the first-paint part of this in its own inline script: keep the two in step.

var THEME_KEY = "aisoc-theme";
var THEME_COLORS = { dark: "#0a0e13", light: "#f6f4ee" }; // = --bg of each theme (browser UI colour)
var HOUR = 3600000, DAY = 24 * HOUR;
var HKT_OFFSET = 8 * HOUR;          // Hong Kong time = UTC+8
var LIGHT_FROM = 6, DARK_FROM = 19; // hours, Hong Kong time
var pageChoice = null;              // the toggle's choice when localStorage cannot keep it

// The theme the schedule gives at time `now` (ms): light 06:00-19:00 HKT, dark otherwise
function scheduledTheme(now) {
    var h = new Date(now + HKT_OFFSET).getUTCHours();
    return h >= LIGHT_FROM && h < DARK_FROM ? "light" : "dark";
}
// The first 06:00 or 19:00 HKT after `now` (ms)
function nextThemeChange(now) {
    var hk = now + HKT_OFFSET;
    var midnight = hk - hk % DAY;
    var hours = [LIGHT_FROM, DARK_FROM, LIGHT_FROM + 24];
    for (var i = 0; i < hours.length; i++) {
        if (midnight + hours[i] * HOUR > hk) return midnight + hours[i] * HOUR - HKT_OFFSET;
    }
}
// The toggle's choice, else null (then the schedule applies)
function storedTheme() {
    var t = null;
    try { t = window.localStorage.getItem(THEME_KEY); } catch (e) { /* use pageChoice */ }
    return t === "light" || t === "dark" ? t : pageChoice;
}
function wantedTheme() {
    return storedTheme() || scheduledTheme(Date.now());
}
function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}
function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    var metas = document.querySelectorAll('meta[name="theme-color"]');
    for (var i = 0; i < metas.length; i++) metas[i].setAttribute("content", THEME_COLORS[theme]);
    var toggles = document.querySelectorAll(".theme-toggle");
    for (var j = 0; j < toggles.length; j++) syncThemeToggle(toggles[j], theme);
}
function setTheme(theme) {
    pageChoice = theme;
    try { window.localStorage.setItem(THEME_KEY, theme); } catch (e) { /* not stored: holds on this page only */ }
    applyTheme(theme);
}
function syncThemeToggle(btn, theme) {
    var next = theme === "light" ? "dark" : "light";
    var label = "Switch to " + next + " theme";
    var lbl = btn.querySelector(".tt-lbl");
    if (lbl) lbl.textContent = label;
    btn.title = label;
}

// Apply the wanted theme now, and again at the next 06:00 or 19:00 HKT (no change there for a
// visitor who has used the toggle)
var themeTimer = null;
function refreshTheme() {
    applyTheme(wantedTheme());
    window.clearTimeout(themeTimer);
    themeTimer = window.setTimeout(refreshTheme, nextThemeChange(Date.now()) - Date.now());
}
refreshTheme();
// Timers wait while a tab is in the background or the computer sleeps, and a page restored with the
// Back button kept its old state: check again whenever the page is shown
document.addEventListener("visibilitychange", function () { if (!document.hidden) refreshTheme(); });
window.addEventListener("pageshow", function (e) { if (e.persisted) refreshTheme(); });
// A choice made in another tab applies here too
window.addEventListener("storage", function (e) {
    if (e.key === THEME_KEY || e.key === null) applyTheme(wantedTheme());
});
// <meta name="theme-color"> comes after this script in <head>: set it again once it exists
document.addEventListener("DOMContentLoaded", function () { applyTheme(currentTheme()); });

var MEMBERSHIP_FORM = "https://forms.cloud.microsoft/Pages/ResponsePage.aspx?id=dY4N6LlSOUijWIeruTs1Z5PCnrStyK1Joe-H3f3L_OZUMkU1MDA2TFdKNDMyTEdEWjRQODZZUEJESy4u";
// Announcement bar: its × button hides it on every page and on later visits (localStorage keeps the
// id of the closed announcement). Change ANNOUNCE_ID whenever the announcement's text changes, so
// that visitors who closed the old one see the new one.
var ANNOUNCE_KEY = "aisoc-announce-closed";
var ANNOUNCE_ID = "membership-2026-27";
var SOCIETY_LINKS = {
    instagram: "https://www.instagram.com/hku.ai.soc",
    linktree: "https://linktr.ee/hku.ai.soc",
    email: "aisoc@connect.hku.hk",
    partner: "mailto:aisoc@connect.hku.hk?subject=Partnering%20with%20HKU%20AISoc",
    constitution: "https://connecthkuhk-my.sharepoint.com/:w:/g/personal/aisoc_connect_hku_hk/ESTpAS76otxIm1mlbgewCswBukfRp1iW-_K1YhnVK-74QQ"
};

// Site navigation. "dot" is the colour of the little file-type square in each tab.
var SITE_NAV = [
    { id: "home", label: "home.html", href: "./home.html", dot: "var(--amber)", menuLabel: "Home sections", items: [
        { label: "who-we-are", href: "./home.html#whoweare", desc: "Founded in 2023 by BASc (Applied AI) students" },
        { label: "awards", href: "./home.html#awards", desc: "Excellence Award for Community Engagement" },
        { label: "events", href: "./home.html#events", desc: "12 events across 3 academic years" }
    ] },
    { id: "freshmen", label: "freshmen-guide/", href: "./courses.html", dot: "var(--cyan)", menuLabel: "Freshmen guide pages", items: [
        { label: "course-guide", href: "./courses.html", desc: "Seniors' tips, course by course" },
        { label: "applied-ai-syllabus", href: "./courses.html#APAISyll", desc: "MATH, STAT, COMP, BASc, language & common core" },
        { label: "source-guide", href: "./sourceaccess.html", desc: "How members access shared academic sources" },
        { label: "course-planner", href: "./course%20helper.html", desc: "Plan all 8 semesters with prerequisite checks" },
        { label: "review-a-course", href: "./course-review.html", desc: "Seniors: add your tips on a course you've taken" }
    ] },
    { id: "society", label: "society/", href: "./aisoc.html", dot: "var(--pink)", menuLabel: "Society pages", items: [
        { label: "The Executive Committee", href: "./aisoc.html", desc: "Meet the 7 students who run the society" }
    ] },
    { id: "faq", label: "faq.md", href: "./faq.html", dot: "var(--blue)" },
    { id: "links", label: "links.txt", href: "./links.html", dot: "var(--dim)" }
];

// Lets CSS tell that scripting is on (home uses it for its tabs and filters).
document.documentElement.classList.add("js");

// Smooth scrolling (html.smooth-scroll in general.css) starts once the page has loaded, so a link
// from another page to home.html#events lands there at once instead of animating down the page.
window.addEventListener("load", function () {
    window.setTimeout(function () { document.documentElement.classList.add("smooth-scroll"); }, 0);
});

var modulesLoaded = false;

function loadModules() {
    if (modulesLoaded) return;
    modulesLoaded = true;
    topBarLoad();
    navBarLoad();
    footerLoad();
}

document.addEventListener("DOMContentLoaded", loadModules);

function currentPage() {
    var file = decodeURIComponent(window.location.pathname.split("/").pop() || "");
    return file || "home.html";
}

// What the status bar calls each page: the file its own prompt names ("aisoc@hku:~$ cat faq.md"),
// so a page has one name on screen. A page that is not listed shows its real file name.
var STATUS_FILE = {
    "home.html": "home.html",
    "courses.html": "freshmen-guide/courses.md",
    "sourceaccess.html": "freshmen-guide/sources.md",
    "course helper.html": "freshmen-guide/course-planner",
    "course-review.html": "freshmen-guide/review",
    "aisoc.html": "society/exco.txt",
    "faq.html": "faq.md",
    "links.html": "links.txt",
    "template.html": "page.md"
};

function navSection(file) {
    if (file === "home.html" || file === "index.html") return "home";
    if (file === "courses.html" || file === "sourceaccess.html" || file === "course helper.html" || file === "course-review.html") return "freshmen";
    if (file === "aisoc.html") return "society";
    if (file === "faq.html") return "faq";
    if (file === "links.html") return "links";
    return "";
}

// "./course%20helper.html#x" -> "course helper.html"
function linkFile(href) {
    return decodeURIComponent(href.split("#")[0].replace(/^\.\//, ""));
}

function escapeHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

var ICONS = {
    sun: '<svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><path d="M12 2.5v2.2M12 19.3v2.2M4.6 4.6l1.6 1.6M17.8 17.8l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.6 19.4l1.6-1.6M17.8 6.2l1.6-1.6"/></svg>',
    moon: '<svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.6A8.2 8.2 0 0 1 9.4 4a8.2 8.2 0 1 0 10.6 10.6z"/></svg>',
    open: '<svg class="i-open" width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M3 6h14M3 10h14M3 14h14" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    close: '<svg class="i-close" width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5 5 15" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    instagram: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5h.01"/></svg>',
    linktree: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v18M5 7l14 10M19 7 5 17"/></svg>',
    mail: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="m4 7 8 6 8-6"/></svg>'
};

function topBarLoad() {
    var title = document.getElementById("title");
    if (!title) return;
    var page = currentPage();
    var section = navSection(page);
    var onHome = section === "home";

    var main = document.querySelector("main");
    if (main && !main.id) main.id = "main";
    if (!document.getElementById("top") && !document.body.id) document.body.id = "top";

    // Skip link + announcement bar (unless the visitor closed it) go just before the header
    var before = document.createElement("div");
    before.innerHTML =
        (main ? '<a class="skip" href="#' + main.id + '">Skip to content</a>' : '') +
        (announceClosed() ? '' : '<div class="announce">' +
        '  <p class="wrap">' +
        '    <span class="live" aria-hidden="true"></span><b>Membership 2026–27 is open</b>' +
        ' <span class="nw grp1"><span class="sep sep1">·</span> open to every HKU student</span>' +
        ' <span class="nw grp2"><span class="sep sep2">·</span> no mandatory events</span>' +
        ' <span class="nw grp3"><span class="sep sep3">·</span> <a href="' + MEMBERSHIP_FORM + '" target="_blank" rel="noopener">Apply now ↗</a></span>' +
        '  </p>' +
        '  <button class="announce-x" type="button" aria-label="Close announcement" title="Close">' + ICONS.close + '</button>' +
        '</div>');
    while (before.firstChild) title.parentNode.insertBefore(before.firstChild, title);
    tidyAnnounce();
    initAnnounceClose(title);

    // Tabs
    var tabs = SITE_NAV.map(function (t) {
        var active = section === t.id;
        var isPage = linkFile(t.href) === page && t.href.indexOf("#") < 0;
        var tab = '<a class="tab' + (active ? ' is-active' : '') + '" href="' + t.href + '"' + (isPage ? ' aria-current="page"' : '') + '>' +
            '<span class="ft" style="background:' + t.dot + '" aria-hidden="true"></span>' + escapeHtml(t.label) + '</a>';
        if (!t.items) return '<li>' + tab + '</li>';
        var menuId = "dd-" + t.id;
        var items = t.items.map(function (it) {
            var cur = linkFile(it.href) === page && it.href.indexOf("#") < 0;
            return '<li><a href="' + it.href + '"' + (cur ? ' aria-current="page"' : '') + '><b>' + escapeHtml(it.label) + '</b><span>' + escapeHtml(it.desc) + '</span></a></li>';
        }).join("");
        // No toggle button: the menu opens on hover and on keyboard focus (initHeader)
        return '<li class="dd">' + tab +
            '<ul class="dd-menu" id="' + menuId + '" aria-label="' + escapeHtml(t.menuLabel) + '">' + items + '</ul></li>';
    }).join("");

    title.classList.add("site-head");
    if (title.tagName !== "HEADER") title.setAttribute("role", "banner");
    title.innerHTML =
        '<div class="wrap head-in">' +
        '  <a class="brand" href="' + (onHome ? '#top' : './home.html') + '" aria-label="aisoc@hku:~ — HKU AI Society, ' + (onHome ? 'back to top' : 'home') + '">' +
        '    <img src="../images/AIS_logo.png" alt="" width="72" height="72">' +
        '    <span><span class="host">aisoc@hku</span>:<span class="path">~</span></span>' +
        '  </a>' +
        '  <nav class="nav" id="site-nav" aria-label="Main"><ul class="tabs">' + tabs + '</ul></nav>' +
        '  <button class="theme-toggle" type="button">' + ICONS.sun + ICONS.moon + '<span class="tt-lbl"></span></button>' +
        '  <a class="pill" href="' + MEMBERSHIP_FORM + '" target="_blank" rel="noopener">./join<span class="sr-only">: HKU AISoc membership form (opens in a new tab)</span></a>' +
        '  <button class="burger" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Open menu">' + ICONS.open + ICONS.close + '</button>' +
        '</div>';

    initHeader(title);
}

function announceClosed() {
    try { return window.localStorage.getItem(ANNOUNCE_KEY) === ANNOUNCE_ID; } catch (e) { return false; }
}
function initAnnounceClose(head) {
    var bar = document.querySelector(".announce");
    if (!bar) return;
    bar.querySelector(".announce-x").addEventListener("click", function () {
        try { window.localStorage.setItem(ANNOUNCE_KEY, ANNOUNCE_ID); } catch (e) { /* not stored: closed on this page only */ }
        bar.parentNode.removeChild(bar);
        // keyboard focus goes on to the header instead of back to the top of the document
        var brand = head.querySelector(".brand");
        if (brand) brand.focus({ preventScroll: true });
    });
}

// When the announcement wraps, a group that starts a new line drops its leading "·"
// (and gets a forced break, so hiding the "·" cannot pull it back up).
function tidyAnnounce() {
    var bar = document.querySelector(".announce p");
    if (!bar) return;
    var groups = Array.prototype.slice.call(bar.querySelectorAll(".nw"));
    var run = function () {
        groups.forEach(function (g) { g.classList.remove("at-start"); });
        groups.forEach(function (g) {
            var prev = g.previousElementSibling;
            if (!prev) return;
            // ignore empty fragments (an inline can report a zero-width box on the next line)
            var solid = function (el) { return Array.prototype.filter.call(el.getClientRects(), function (r) { return r.width > 1; }); };
            var pr = solid(prev), gr = solid(g);
            if (!pr.length || !gr.length) return;
            if (gr[0].top > pr[pr.length - 1].top + 2) g.classList.add("at-start");
        });
    };
    var queued = false;
    var later = function () {
        if (queued) return;
        queued = true;
        window.requestAnimationFrame(function () { queued = false; run(); });
    };
    run();
    window.addEventListener("resize", later);
    window.addEventListener("load", later);
    if (document.fonts) {
        if (document.fonts.ready) document.fonts.ready.then(later);
        if (document.fonts.addEventListener) document.fonts.addEventListener("loadingdone", later);
    }
}

// Mobile menu, hover dropdowns and the theme toggle
function initHeader(head) {
    var inner = head.querySelector(".head-in");
    var nav = head.querySelector(".nav");
    var burger = head.querySelector(".burger");
    var pill = head.querySelector(".pill");
    var toggle = head.querySelector(".theme-toggle");
    var dds = Array.prototype.slice.call(head.querySelectorAll(".dd"));
    var CLOSE_DELAY = 150; // ms: moving the pointer from a tab into its menu never closes it

    // Desktop layout = wider than 1000px and not a touch-only screen (matches the CSS in general.css)
    var desk = window.matchMedia("(min-width: 1001px) and (hover: hover), (min-width: 1001px) and (pointer: fine), (min-width: 1001px) and (pointer: none)");

    syncThemeToggle(toggle, currentTheme());
    toggle.addEventListener("click", function () {
        setTheme(currentTheme() === "light" ? "dark" : "light");
    });

    function setMenu(open) {
        nav.classList.toggle("open", open);
        burger.setAttribute("aria-expanded", open ? "true" : "false");
        burger.setAttribute("aria-label", open ? "Close menu" : "Open menu");
        fitMenu();
    }
    // The open menu never runs past the bottom of the screen (the announcement bar can push the
    // header down), so its last row, the theme toggle, can always be scrolled into view
    function fitMenu() {
        if (!nav.classList.contains("open")) { nav.style.maxHeight = ""; return; }
        nav.style.maxHeight = Math.max(160, Math.floor(window.innerHeight - head.getBoundingClientRect().bottom)) + "px";
    }
    window.addEventListener("resize", fitMenu);
    window.addEventListener("scroll", fitMenu, { passive: true });
    function setDD(dd, open) {
        if (!open) window.clearTimeout(dd._timer);
        dd.classList.toggle("open", open);
    }

    burger.addEventListener("click", function () { setMenu(!nav.classList.contains("open")); });

    // Desktop dropdowns: open on hover and on keyboard focus inside the tab; no click needed.
    // Escape closes one and keeps it closed (.hush) until the pointer or focus leaves its tab.
    dds.forEach(function (dd) {
        function open() {
            window.clearTimeout(dd._timer);
            if (!desk.matches || dd._hush) return;
            dds.forEach(function (other) { if (other !== dd) setDD(other, false); });
            setDD(dd, true);
        }
        function closeSoon() {
            window.clearTimeout(dd._timer);
            dd._timer = window.setTimeout(function () {
                var f = document.activeElement;
                // keep it open while a keyboard user is inside it
                if (f && dd.contains(f) && f.matches && f.matches(":focus-visible")) return;
                setDD(dd, false);
            }, CLOSE_DELAY);
        }
        dd.addEventListener("mouseenter", open);
        dd.addEventListener("mouseleave", function () { dd._hush = false; closeSoon(); });
        dd.addEventListener("focusin", open);
        dd.addEventListener("focusout", function (e) {
            if (e.relatedTarget && dd.contains(e.relatedTarget)) return;
            dd._hush = false;
            if (!dd.matches(":hover")) setDD(dd, false);
        });
    });

    // Close after choosing a link (also for links to sections of the current page)
    nav.addEventListener("click", function (e) {
        if (e.target.closest("a")) {
            setMenu(false);
            dds.forEach(function (dd) { setDD(dd, false); });
        }
    });
    // Close the mobile menu when keyboard focus leaves the header
    head.addEventListener("focusout", function (e) {
        if (nav.classList.contains("open") && e.relatedTarget && !head.contains(e.relatedTarget)) setMenu(false);
    });
    // Close on a click or tap outside
    document.addEventListener("click", function (e) {
        if (!head.contains(e.target)) setMenu(false);
        dds.forEach(function (dd) { if (!dd.contains(e.target)) setDD(dd, false); });
    });
    // Escape closes an open dropdown (focus back to its tab), then the mobile menu (focus back to the menu button)
    document.addEventListener("keydown", function (e) {
        if (e.key !== "Escape" && e.key !== "Esc") return;
        dds.forEach(function (dd) {
            if (!dd.classList.contains("open")) return;
            var hadFocus = dd.contains(document.activeElement);
            dd._hush = true;
            setDD(dd, false);
            if (hadFocus && !nav.classList.contains("open")) dd.querySelector(".tab").focus();
        });
        if (nav.classList.contains("open")) {
            setMenu(false);
            burger.focus();
        }
    });

    // Keep DOM order = visual and focus order: desktop brand, tabs, theme toggle, ./join;
    // mobile brand, ./join, menu button, then the menu panel with the theme toggle as its last row
    // (so Tab moves from the menu button into the open menu).
    var onDesk = function (m) {
        dds.forEach(function (dd) { dd._hush = false; setDD(dd, false); });
        if (m.matches) {
            setMenu(false);
            if (nav.nextElementSibling !== toggle || toggle.nextElementSibling !== pill) {
                inner.insertBefore(nav, pill);
                inner.insertBefore(toggle, pill);
            }
        } else if (burger.nextElementSibling !== nav || toggle.parentNode !== nav) {
            inner.insertBefore(nav, burger.nextSibling);
            nav.appendChild(toggle);
        }
    };
    if (desk.addEventListener) desk.addEventListener("change", onDesk); else desk.addListener(onDesk);
    onDesk(desk);
}

// The navigation lives in the header; the old .navbar placeholder is emptied.
function navBarLoad() {
    var navBar = document.getElementsByClassName("navbar")[0];
    if (navBar) navBar.innerHTML = "";
}

function footerLoad() {
    var host = document.querySelector(".container") || document.body;
    if (document.querySelector("footer.foot")) return;
    var L = SOCIETY_LINKS;
    var ext = ' target="_blank" rel="noopener"';
    var footer = document.createElement("footer");
    footer.className = "foot";
    footer.innerHTML =
        '<div class="wrap foot-grid">' +
        '  <div class="foot-brand">' +
        '    <a class="brand" href="./home.html" aria-label="aisoc@hku:~ — HKU AI Society home">' +
        '      <img src="../images/AIS_logo.png" alt="" width="48" height="48" loading="lazy">' +
        '      <span><span class="host">aisoc@hku</span>:<span class="path">~</span></span>' +
        '    </a>' +
        '    <p class="legit"><b>HKU Artificial Intelligence Society</b> is a student society at The University of Hong Kong, founded in 2023 by BASc (Applied AI) students.</p>' +
        '    <ul class="socials">' +
        '      <li><a href="' + L.instagram + '"' + ext + '>' + ICONS.instagram + 'Instagram</a></li>' +
        '      <li><a href="' + L.linktree + '"' + ext + '>' + ICONS.linktree + 'Linktree</a></li>' +
        '      <li><a href="mailto:' + L.email + '">' + ICONS.mail + 'aisoc@<wbr>connect.hku.hk</a></li>' +
        '      <li><a href="./links.html">All links</a></li>' +
        '    </ul>' +
        '  </div>' +
        '  <h2 class="sr-only">Site map</h2>' +
        '  <nav class="foot-col" aria-labelledby="f-students">' +
        '    <h3 id="f-students">Students</h3>' +
        '    <ul>' +
        '      <li><a href="' + MEMBERSHIP_FORM + '"' + ext + '>Join the society&nbsp;↗</a></li>' +
        '      <li><a href="./home.html#events">Events</a></li>' +
        '      <li><a href="./faq.html">FAQ</a></li>' +
        '      <li><a href="./aisoc.html">Executive committee</a></li>' +
        '      <li><a href="' + L.constitution + '"' + ext + '>Constitution&nbsp;↗</a></li>' +
        '    </ul>' +
        '  </nav>' +
        '  <nav class="foot-col" aria-labelledby="f-freshmen">' +
        '    <h3 id="f-freshmen">Freshmen</h3>' +
        '    <ul>' +
        '      <li><a href="./courses.html">Course guide</a></li>' +
        '      <li><a href="./courses.html#APAISyll">Applied AI syllabus</a></li>' +
        '      <li><a href="./course%20helper.html">Course planner</a></li>' +
        '      <li><a href="./sourceaccess.html">Academic source guide</a></li>' +
        '    </ul>' +
        '  </nav>' +
        '  <nav class="foot-col" aria-labelledby="f-partners">' +
        '    <h3 id="f-partners">Partners</h3>' +
        '    <ul>' +
        '      <li><a href="' + L.partner + '">Partner with us</a></li>' +
        '      <li><a href="./home.html#worked-with">Who we\'ve worked with</a></li>' +
        '      <li><a href="./home.html#awards">Our award</a></li>' +
        '    </ul>' +
        '  </nav>' +
        '</div>' +
        '<div class="statusbar">' +
        '  <span class="mode">NORMAL</span>' +
        '  <span class="branch">⎇ main</span>' +
        '  <span class="file"></span>' +
        '  <span class="spacer"></span>' +
        '  <a class="totop" href="#top">back to top&nbsp;↑</a>' +
        '  <span class="copy">© ' + new Date().getFullYear() + ' HKU AI Society<span class="enc"> · utf-8</span></span>' +
        '</div>';
    footer.querySelector(".file").textContent = STATUS_FILE.hasOwnProperty(currentPage()) ? STATUS_FILE[currentPage()] : currentPage();
    host.appendChild(footer);
}

// ---------------------------------------------------------------------
// Email links: instead of opening a mail app, copy the address and show
// an "Email copied" toast. The mailto: href stays as the no-JS fallback.
// ---------------------------------------------------------------------
var SOCIETY_EMAIL = "aisoc@connect.hku.hk";
var toastTimer = null;

function copyText(text) {
    function fallback() {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.top = "-1000px";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        var ok = false;
        try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
        document.body.removeChild(ta);
        return ok;
    }
    if (navigator.clipboard && window.isSecureContext) {
        return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return fallback(); });
    }
    return Promise.resolve(fallback());
}

function toastEl() {
    var t = document.getElementById("copy-toast");
    if (!t) {
        t = document.createElement("div");
        t.id = "copy-toast";
        t.className = "toast";
        t.setAttribute("role", "status");
        t.setAttribute("aria-live", "polite");
        document.body.appendChild(t);
    }
    return t;
}

function showToast(title, detail, ok) {
    var t = toastEl();
    t.classList.toggle("is-warn", !ok);
    t.innerHTML = '<span class="toast-icon" aria-hidden="true">' + (ok ? "✓" : "!") + '</span>' +
        '<span class="toast-text"><b></b><span></span></span>';
    t.querySelector("b").textContent = title;
    t.querySelector(".toast-text > span").textContent = detail;
    // restart the show animation
    t.classList.remove("is-on");
    void t.offsetWidth;
    t.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove("is-on"); }, ok ? 2600 : 6000);
}

function copyEmail(address) {
    address = address || SOCIETY_EMAIL;
    copyText(address).then(function (ok) {
        if (ok) showToast("Email copied", address, true);
        else showToast("Copy this email address", address, false);
    });
}
window.copyEmail = copyEmail;

document.addEventListener("DOMContentLoaded", toastEl);
document.addEventListener("click", function (e) {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var a = e.target.closest && e.target.closest('a[href^="mailto:"]');
    if (!a) return;
    e.preventDefault();
    var addr = "";
    try { addr = decodeURIComponent(a.getAttribute("href").slice(7).split("?")[0]); } catch (err) { addr = ""; }
    copyEmail(addr || SOCIETY_EMAIL);
});

