// Shared header (into #title) and footer status bar for every page in src/.
// Pages call loadModules() from <body onload>; it also runs on DOMContentLoaded
// so the header appears before images finish loading. It only runs once.

var MEMBERSHIP_FORM = "https://forms.cloud.microsoft/Pages/ResponsePage.aspx?id=dY4N6LlSOUijWIeruTs1Z5PCnrStyK1Joe-H3f3L_OZUMkU1MDA2TFdKNDMyTEdEWjRQODZZUEJESy4u";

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
    var file = decodeURIComponent(window.location.pathname.split("/").pop() || "home.html");
    return file || "home.html";
}

function navSection(file) {
    if (file === "home.html") return "home";
    if (file === "courses.html" || file === "sourceaccess.html" || file === "course helper.html") return "freshmen";
    if (file === "aisoc.html") return "society";
    if (file === "faq.html") return "faq";
    if (file === "links.html") return "links";
    return "";
}

function topBarLoad() {
    var title = document.getElementById("title");
    if (!title) return;
    var section = navSection(currentPage());
    var on = function (name) { return section === name ? ' class="active" aria-current="page"' : ""; };

    var main = document.querySelector("main.content");
    if (main && !main.id) main.id = "main";

    title.innerHTML =
        (main ? '<a class="skip" href="#' + main.id + '">skip to content</a>' : '') +
        '<div class="header-in">' +
        '  <a class="brand" href="./home.html" aria-label="HKU AI Society home">' +
        '    <img src="../images/AIS_logo.png" alt="">' +
        '    <span><span class="host">aisoc@hku</span>:<span class="path">~</span></span><span class="cur" aria-hidden="true"></span>' +
        '  </a>' +
        '  <button class="menu-btn" type="button" aria-label="Menu" aria-expanded="false" aria-controls="siteNav">≡</button>' +
        '  <nav class="site-nav" id="siteNav" aria-label="Main">' +
        '    <div class="nav-dd">' +
        '      <a href="./home.html"' + on("home") + '>home.html</a>' +
        '      <ul class="nav-menu">' +
        '        <li><a href="./home.html#whoweare">who-we-are</a></li>' +
        '        <li><a href="./home.html#awards">awards</a></li>' +
        '        <li><a href="./home.html#events">events</a></li>' +
        '      </ul>' +
        '    </div>' +
        '    <div class="nav-dd">' +
        '      <a href="./courses.html"' + on("freshmen") + '>freshmen-guide/</a>' +
        '      <ul class="nav-menu">' +
        '        <li><a href="./courses.html">course-info</a></li>' +
        '        <li><a href="./courses.html#APAISyll">applied-ai-syllabus</a></li>' +
        '        <li><a href="./sourceaccess.html">academic-source-guide</a></li>' +
        '        <li><a href="./course%20helper.html">course-selection-tool</a></li>' +
        '      </ul>' +
        '    </div>' +
        '    <div class="nav-dd">' +
        '      <a href="./aisoc.html"' + on("society") + '>society/</a>' +
        '      <ul class="nav-menu">' +
        '        <li><a href="./aisoc.html">exco-team</a></li>' +
        '      </ul>' +
        '    </div>' +
        '    <a href="./faq.html"' + on("faq") + '>faq.md</a>' +
        '    <a href="./links.html"' + on("links") + '>links.txt</a>' +
        '    <a class="btn sm" href="' + MEMBERSHIP_FORM + '" target="_blank" rel="noopener">./join</a>' +
        '  </nav>' +
        '</div>';

    var button = title.querySelector(".menu-btn");
    var nav = title.querySelector(".site-nav");
    var close = function () {
        nav.classList.remove("open");
        button.setAttribute("aria-expanded", "false");
    };
    button.addEventListener("click", function () {
        var open = nav.classList.toggle("open");
        button.setAttribute("aria-expanded", open ? "true" : "false");
    });
    // Close the mobile menu after choosing a link, on Escape, or on a tap outside the header.
    nav.addEventListener("click", function (e) {
        if (e.target.closest("a")) close();
    });
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && nav.classList.contains("open")) {
            close();
            button.focus();
        }
    });
    document.addEventListener("click", function (e) {
        if (!title.contains(e.target)) close();
    });
    // Close it when keyboard focus moves out of the header (otherwise focus hides under the panel).
    title.addEventListener("focusout", function (e) {
        if (nav.classList.contains("open") && e.relatedTarget && !title.contains(e.relatedTarget)) close();
    });
}

// The navigation now lives in the header; the old .navbar placeholder is emptied.
function navBarLoad() {
    var navBar = document.getElementsByClassName("navbar")[0];
    if (navBar) navBar.innerHTML = "";
}

function footerLoad() {
    var container = document.querySelector(".container") || document.body;
    if (container.querySelector(".statusbar")) return;
    var footer = document.createElement("footer");
    footer.className = "statusbar";
    footer.innerHTML =
        '<span class="mode">NORMAL</span>' +
        '<span class="branch">⎇ main</span>' +
        '<span class="file"></span>' +
        '<span class="spacer"></span>' +
        '<nav aria-label="Footer">' +
        '  <a href="https://www.instagram.com/hku.ai.soc" target="_blank" rel="noopener">instagram</a>' +
        '  <a href="mailto:aisoc@connect.hku.hk">aisoc@connect.hku.hk</a>' +
        '  <a href="./faq.html">faq</a>' +
        '  <a href="./links.html">links</a>' +
        '</nav>' +
        '<span class="copy">© ' + new Date().getFullYear() + ' HKU AI Society<span class="enc"> · utf-8</span></span>';
    footer.querySelector(".file").textContent = currentPage();
    container.appendChild(footer);
}
