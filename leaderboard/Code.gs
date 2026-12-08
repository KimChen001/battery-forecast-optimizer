// Class board for the live demo "Can you beat the optimizer?" (docs/play).
//
// Phones POST one row per finished day: {pid, day, name, profit, attempt}.
// The presenter screen GETs the rows every few seconds and ranks each player's first try.
//
// Setup (about five minutes, once):
//   1. Create a new Google Sheet. Extensions > Apps Script. Replace the code with this file. Save.
//   2. Deploy > New deployment > type "Web app". Execute as: Me. Who has access: Anyone. Deploy.
//   3. Approve the permission prompt (it only needs this one spreadsheet).
//   4. Copy the Web app URL (ends in /exec) into docs/play/config.js as window.DEMO_API.
// Rows land in the sheet tab "board"; delete rows there or use "Reset board" on the presenter screen.

const TAB = "board";
const HEAD = ["ts", "pid", "day", "name", "profit", "attempt"];

function board_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(TAB);
  if (!sh) {
    sh = ss.insertSheet(TAB);
    sh.appendRow(HEAD);
    sh.setFrozenRows(1);
  }
  return sh;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  let b = {};
  try { b = JSON.parse((e && e.postData && e.postData.contents) || "{}"); } catch (err) { return json_({ ok: false }); }
  const day = String(b.day || "");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return json_({ ok: false });
  const name = String(b.name || "").replace(/[<>"]/g, "").trim().slice(0, 16);
  const pid = String(b.pid || "").replace(/[^A-Za-z0-9]/g, "").slice(0, 24);
  const profit = Math.max(-1e6, Math.min(1e6, Math.round(Number(b.profit) || 0)));
  const attempt = Math.max(1, Math.min(999, Math.round(Number(b.attempt) || 1)));
  const lock = LockService.getScriptLock();
  lock.waitLock(5000);
  try {
    // the leading apostrophe keeps Sheets from turning the date into a Date or a name into a formula
    board_().appendRow([Date.now(), "'" + pid, "'" + day, "'" + name, profit, attempt]);
  } finally {
    lock.releaseLock();
  }
  return json_({ ok: true });
}

function doGet(e) {
  const since = Number((e && e.parameter && e.parameter.since) || 0);
  const values = board_().getDataRange().getValues().slice(1);
  const rows = values
    .filter(r => Number(r[0]) >= since)
    .map(r => ({ ts: Number(r[0]), pid: String(r[1]), day: String(r[2]), name: String(r[3]), profit: Number(r[4]), attempt: Number(r[5]) }));
  return json_({ rows: rows });
}
