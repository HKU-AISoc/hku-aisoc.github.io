/**
 * HKU AISoc course reviews: the Google Sheet behind the form at src/course-review.html and the reviews
 * shown on the course guide (src/courses.html).
 *
 * The form sends each review here and this script writes it as one row of the "Reviews" tab, with an
 * unticked "Publish" box. Tick the box and the course guide shows that review within about a minute
 * (the course name, the two answers and the ratings; never the name or the submission ID). Edit the text
 * in the Sheet first if it needs it; untick to take a review down. A second tab, "By course", lists the
 * same rows sorted by course code.
 *
 * Set up once (about 3 minutes). Use a personal Google account: an HKU (connect.hku.hk) account may not be
 * allowed to make a web app that anyone can send to.
 *   1. Open https://sheets.new and name the sheet, e.g. "AISoc course reviews".
 *   2. Extensions > Apps Script. Delete the sample code, paste this whole file, and save.
 *   3. Deploy > New deployment > the gear icon > Web app.
 *        Execute as:      Me
 *        Who has access:  Anyone
 *      Deploy, then Authorize access and pick your account. Google says it "hasn't verified this app"
 *      because you wrote it: Advanced > Go to (project name) > Allow.
 *   4. Copy the Web app URL (https://script.google.com/macros/s/.../exec) into modules/reviews-endpoint.js.
 * Opening the URL in a browser shows {"ok":true,...} when it works.
 *
 * After you change this code: paste it over the old code, save, then Deploy > Manage deployments >
 * edit (pencil) > Version: New version > Deploy. The URL stays the same.
 */

var SHEET = 'Reviews';
var BY_COURSE = 'By course';
var HEADERS = [
  'Submitted', 'Course code', 'Course title',
  "Seniors' (Your) Suggestions & Comments", 'Why do I need to learn this',
  'Difficulty (1-7)', 'Workload (1-7)', 'Taken in', 'Name (optional)', 'Submission ID', 'Publish'
];
var ID_COL = 10;          // Submission ID
var PUB_COL = 11;         // Publish (checkbox)
var MAX_TEXT = 5000;      // characters a field keeps
var MAX_REVIEWS = 30;     // reviews one submission may hold
var CACHE_KEY = 'published';
var CACHE_SECONDS = 60;

// ?view=published: the reviews ticked "Publish", for the course guide. Otherwise a short status.
function doGet(e) {
  if (e && e.parameter && e.parameter.view === 'published') return reply(published_());
  return reply({ ok: true, service: 'aisoc-course-reviews', reviews: Math.max(0, sheet_().getLastRow() - 1) });
}

function doPost(e) {
  var body;
  try {
    body = JSON.parse((e && e.postData && e.postData.contents) || '{}');
  } catch (err) {
    return reply({ ok: false, error: 'bad-json' });
  }
  // A hidden field people never see: bots fill it in. Say "saved" so they do not retry.
  if (body.website) return reply({ ok: true, saved: 0 });

  var id = text_(body.id, 64);
  var name = text_(body.name, 80);
  var reviews = Array.isArray(body.reviews) ? body.reviews.slice(0, MAX_REVIEWS) : [];
  var now = new Date();
  var rows = [];
  reviews.forEach(function (r) {
    r = r || {};
    var code = String(r.code || '').toUpperCase().replace(/[^A-Z0-9 \/]/g, '').replace(/\s+/g, ' ').trim().slice(0, 60);
    var tips = text_(r.tips, MAX_TEXT);
    var why = text_(r.why, MAX_TEXT);
    if (!/^[A-Z]{4}\d{4}( \/ [A-Z]{4}\d{4})*$/.test(code) || (!tips && !why)) return;
    rows.push([now, code, text_(r.title, 200), tips, why, score_(r.difficulty), score_(r.workload), text_(r.taken, 20), name, id, false]);
  });
  if (!rows.length) return reply({ ok: false, error: 'empty' });

  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var sh = sheet_();
    // The form may send the same submission twice (a retry after a lost reply): keep the first copy only
    if (id) {
      var last = sh.getLastRow();
      if (last > 1) {
        var from = Math.max(2, last - 500);
        var ids = sh.getRange(from, ID_COL, last - from + 1, 1).getValues();
        for (var i = 0; i < ids.length; i++) {
          if (ids[i][0] === id) return reply({ ok: true, saved: 0, duplicate: true });
        }
      }
    }
    var start = sh.getLastRow() + 1;
    sh.getRange(start, 1, rows.length, HEADERS.length).setValues(rows);
    sh.getRange(start, PUB_COL, rows.length, 1).insertCheckboxes();
  } finally {
    lock.releaseLock();
  }
  return reply({ ok: true, saved: rows.length });
}

// The published reviews, oldest first. Cached for a minute; an edit in the Sheet clears the cache (onEdit).
function published_() {
  var cache = CacheService.getScriptCache();
  var hit = cache.get(CACHE_KEY);
  if (hit) return JSON.parse(hit);
  var sh = sheet_();
  var last = sh.getLastRow();
  var out = [];
  if (last > 1) {
    sh.getRange(2, 1, last - 1, PUB_COL).getValues().forEach(function (r) {
      if (r[PUB_COL - 1] !== true || !r[1]) return;
      var tips = String(r[3] || '').trim(), why = String(r[4] || '').trim();
      if (!tips && !why) return;
      out.push({ code: String(r[1]), title: String(r[2] || ''), tips: tips, why: why,
                 difficulty: score_(r[5]), workload: score_(r[6]), taken: String(r[7] || '') });
    });
  }
  var obj = { ok: true, reviews: out };
  try { cache.put(CACHE_KEY, JSON.stringify(obj), CACHE_SECONDS); } catch (err) { /* over the cache size: skip */ }
  return obj;
}

// Runs on every edit in the Sheet (ticking Publish, fixing a typo): the course guide gets it on its next visit
function onEdit() {
  try { CacheService.getScriptCache().remove(CACHE_KEY); } catch (err) { /* the cache runs out within a minute anyway */ }
}

// The "Reviews" tab, made on first use with its header row and a sorted "By course" tab
function sheet_() {
  var book = SpreadsheetApp.getActiveSpreadsheet();
  var sh = book.getSheetByName(SHEET);
  if (sh) {
    if (sh.getRange(1, PUB_COL).getValue() !== 'Publish') upgrade_(book, sh);
    return sh;
  }
  sh = book.insertSheet(SHEET, 0);
  sh.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]).setFontWeight('bold');
  sh.setFrozenRows(1);
  sh.getRange('A:A').setNumberFormat('yyyy-mm-dd hh:mm');
  sh.setColumnWidth(3, 220);
  sh.setColumnWidth(4, 380);
  sh.setColumnWidth(5, 380);
  sh.getRange('D:E').setWrap(true);
  // Drop the empty "Sheet1" a new spreadsheet comes with
  var blank = book.getSheetByName('Sheet1');
  if (blank && blank.getLastRow() === 0 && book.getSheets().length > 1) book.deleteSheet(blank);
  byCourse_(book);
  return sh;
}

// A sheet made by the first version of this script: add the Publish column (unticked) and show it in "By course"
function upgrade_(book, sh) {
  sh.getRange(1, PUB_COL).setValue('Publish').setFontWeight('bold');
  var last = sh.getLastRow();
  if (last > 1) sh.getRange(2, PUB_COL, last - 1, 1).insertCheckboxes();
  byCourse_(book);
}

function byCourse_(book) {
  var by = book.getSheetByName(BY_COURSE) || book.insertSheet(BY_COURSE);
  by.getRange('A1').setFormula("=QUERY('" + SHEET + "'!A:K, \"select B, C, D, E, F, G, H, K, A where B is not null order by B, A\", 1)");
  by.setFrozenRows(1);
  by.getRange('1:1').setFontWeight('bold');
  by.setColumnWidth(2, 220);
  by.setColumnWidth(3, 380);
  by.setColumnWidth(4, 380);
  by.getRange('C:D').setWrap(true);
}

// Plain text, trimmed and capped. A leading = + - @ would make Sheets read it as a formula: keep it as text.
function text_(v, max) {
  var s = String(v == null ? '' : v).replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '').trim().slice(0, max);
  return /^[=+\-@]/.test(s) ? "'" + s : s;
}

function score_(v) {
  var n = Number(v);
  return v !== '' && v != null && n >= 1 && n <= 7 && Math.floor(n) === n ? n : '';
}

function reply(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
