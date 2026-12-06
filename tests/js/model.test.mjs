import test from "node:test";
import assert from "node:assert/strict";
import { buildHospitals, summarize, einLink, ownerLists, exportRows, confidenceLevel } from "../../assets/js/model.js";
import { toCsv } from "../../assets/js/format.js";
import { row, dataOf } from "./fixture.mjs";

const build = (rows, extra) => buildHospitals(dataOf(rows, extra));

test("rows of one CCN become one hospital whose files are the rows with a link", () => {
  const hs = build([
    row({ ccn: "1", mrf_url: "https://a.org/one.csv", mrf_format: "csv", mrf_size_mb: "12.5", mrf_http_status: "200.0", location_name: "West; East" }),
    row({ ccn: "1", mrf_url: "https://a.org/two.json", mrf_format: "json" }),
    row({ ccn: "2", mrf_url: "" }),
  ]);
  assert.equal(hs.length, 2);
  assert.equal(hs[0].files.length, 2);
  assert.deepEqual(hs[0].files[0].locations, ["West", "East"]);
  assert.equal(hs[0].files[0].sizeMb, 12.5);
  assert.equal(hs[0].files[0].httpCode, "200");
  assert.equal(hs[1].files.length, 0);
});

test("status comes from the check and the exemption fields", () => {
  const status = (over) => build([row(over)])[0].status;
  assert.equal(status({ txt_check: "pass" }), "pass");
  assert.equal(status({ txt_check: "fail" }), "fail");
  assert.equal(status({ txt_check: "blocked" }), "amber");
  assert.equal(status({ txt_check: "unknown" }), "amber");
  assert.equal(status({ txt_check: "pass", hpt_exempt: "True" }), "exempt");
  assert.equal(status({ txt_check: "", exempt_note: "possibly exempt: state psychiatric hospital" }), "exempt");
  assert.equal(status({ txt_check: "pass", exempt_note: "not exempt" }), "pass");
});

test("a link that is not a web address is kept as text and never becomes a link", () => {
  const [h] = build([row({ mrf_url: "javascript:alert(1)", source_page_url: "https:www.x.org/page" })]);
  assert.equal(h.files[0].url, "");
  assert.equal(h.files[0].sourceUrl, "");
  assert.equal(h.files[0].rawUrl, "javascript:alert(1)");
});

test("the name in the hospital's file skips values that look like street addresses", () => {
  const [a] = build([row({ mrf_url: "https://a.org/x.csv", location_name: "123 Main Street" })]);
  assert.equal(a.fileName, "");
  const [b] = build([row({ mrf_url: "https://a.org/x.csv", location_name: "OAKS HOSPITAL; ANNEX" })]);
  assert.equal(b.fileName, "Oaks Hospital");
});

test("confidence is the highest across files, and search covers names, ids and locations", () => {
  const [h] = build([
    row({ ccn: "9", mrf_url: "https://a.org/1", confidence: "70", ein: "11-1111111", npis: "1234567890", location_name: "Lakeside Campus" }),
    row({ ccn: "9", mrf_url: "https://a.org/2", confidence: "95", ein: "22-2222222" }),
  ]);
  assert.equal(h.confidence, 95);
  assert.deepEqual(h.eins, ["11-1111111", "22-2222222"]);
  for (const term of ["example hospital", "springfield", "11-1111111", "1234567890", "lakeside", "example.org"]) assert.ok(h.search.includes(term), term);
});

test("confidenceLevel boundaries", () => {
  assert.deepEqual([79, 80, 59, 60].map(confidenceLevel), ["medium", "high", "low", "medium"]);
});

test("summarize counts every status and keeps exempt hospitals out of the share", () => {
  const hs = build([
    row({ ccn: "1", state: "IL" }), row({ ccn: "2", state: "IL" }), row({ ccn: "3", state: "IL", txt_check: "fail" }),
    row({ ccn: "4", state: "IL", txt_check: "blocked" }), row({ ccn: "5", state: "PR", hpt_exempt: "True" }),
  ]);
  const { nation, states } = summarize(hs);
  assert.deepEqual([nation.total, nation.pass, nation.amber, nation.fail, nation.exempt, nation.covered], [5, 2, 1, 1, 1, 4]);
  assert.equal(nation.pct, 0.5);
  assert.equal(states.IL.pct, 0.5);
  assert.equal(states.PR.covered, 0);
  assert.equal(states.PR.pct, 0);
  assert.equal(states.PR.name, "Puerto Rico");
});

test("an EIN links to the best source for that organization", () => {
  const h = (over = {}) => ({ ownership: "Voluntary non-profit - Private", owners: "", publicParent: "", ...over });
  const lists = (exempt = {}, fac = {}) => ({ exempt, fac });
  assert.match(einLink("12-3456789", h(), lists({ "12-3456789": "full" })).url, /propublica\.org\/nonprofits\/organizations\/123456789$/);
  const gov = einLink("12-3456789", h({ ownership: "Government - Local" }), lists({}, { "12-3456789": ["abc", "FY2024"] }));
  assert.match(gov.url, /app\.fac\.gov\/dissemination\/summary\/abc/);
  assert.equal(einLink("12-3456789", h({ ownership: "Government - Local" }), lists()).url, undefined);
  assert.equal(einLink("12-3456789", h({ ownership: "Government - Federal" }), lists()).url, undefined);
  assert.equal(einLink("12-3456789", h({ ownership: "Government - Local" }), lists({ "12-3456789": "government" })).dim, true);
  const post = einLink("12-3456789", h(), lists({ "12-3456789": "postcard" }));
  assert.equal(post.dim, true);
  const sec = einLink("12-3456789", h({ publicParent: "Tenet Healthcare Corp." }), lists());
  assert.match(sec.url, /sec\.gov.*company=Tenet%20Healthcare$/);
  assert.equal(einLink("12-3456789", h({ owners: "ACME LLC" }), lists()).title, "Not a tax-exempt organization. Owners (CMS): ACME LLC");
});

test("ownerLists accepts the old list form and the dictionary form", () => {
  assert.deepEqual(ownerLists({ exempt_eins: ["1-1"], fac_audits: { a: 1 } }), { exempt: { "1-1": "full" }, fac: { a: 1 } });
  assert.deepEqual(ownerLists({}), { exempt: {}, fac: {} });
});

test("the CSV has one row per price file, one row for a hospital without files, and guards formulas", () => {
  const hs = build([
    row({ ccn: "1", mrf_url: "https://a.org/1.csv", ein: "11-1111111", location_name: "=HYPERLINK(1)" }),
    row({ ccn: "1", mrf_url: "https://a.org/2.csv", ein: "22-2222222" }),
    row({ ccn: "2" }),
  ]);
  const rows = exportRows(hs);
  assert.equal(rows.length, 4);
  const col = (name) => rows[0].indexOf(name);
  assert.equal(rows[1][col("mrf_url")], "https://a.org/1.csv");
  assert.equal(rows[2][col("ein")], "22-2222222");
  assert.equal(rows[3][col("mrf_url")], "");
  const text = toCsv(rows);
  assert.ok(text.includes("'=HYPERLINK(1)"));
  assert.equal(text.split("\r\n").length, 4);
});
