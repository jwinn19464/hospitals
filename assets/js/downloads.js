// The file browser on the Downloads page. Paths are relative, so it works on the main site and the /dev/ copy.
import { ICONS } from "./icons.js";
import { esc } from "./format.js";

const BASE = "data/";
const TREE = [
  { folder: "cms/", about: "CMS source files (Provider of Services, Hospital General Information, enrollments, owners)", files: [] },
  { folder: "discovery/", about: "Crawl results", files: [
    ["hpt_txt_entries.csv", "Every entry of every cms-hpt.txt read"],
    ["domains.csv", "Every website checked, with the result"]] },
  { folder: "registry/", about: "Hospital list and website candidates", open: true, files: [
    ["hospitals.csv", "All active Medicare-certified hospitals, by state and then name, with the website each source gives"],
    ["domains.csv", "Manual, LLM and Claude website additions (ccn,domains)"],
    ["wikidata_hospitals.csv", "Wikidata matches"],
    ["osm_hospitals.csv", "OpenStreetMap matches"],
    ["system_domains.csv", "Health-system name rules"],
    ["inferred_websites.csv", "Evidence for inferred websites"]] },
  { file: "catalog.csv", about: "Full catalog, one row per hospital and price file" },
  { file: "ccn_ein.csv", about: "CCN to EIN crosswalk" },
];

const fileRow = (name, about, folder = "") => {
  const href = esc(BASE + folder + name);
  return `<li class="row"><a class="nm" href="${href}">${ICONS.file}<span>${esc(name)}</span></a><span class="desc">${esc(about)}</span><span class="sz"></span>
    <a class="icon-btn dl" href="${href}" download aria-label="Download ${esc(name)}">${ICONS.download}</a></li>`;
};

const folderRow = (t, i) => `<li><div class="row"><button type="button" class="folder-btn" aria-expanded="${Boolean(t.open)}" aria-controls="f${i}">${ICONS.chevRight.replace("<svg ", '<svg class="chev" ')}${ICONS.folder.replace("<svg ", '<svg class="ic" ')}${esc(t.folder)}</button>
  <span class="desc">${esc(t.about)}</span><span class="sz">${t.files.length ? t.files.length + " files" : ""}</span>
  <a class="icon-btn dl" href="${esc(BASE + t.folder)}" aria-label="Open ${esc(t.folder)}">${ICONS.ext}</a></div>
  <ul id="f${i}"${t.open ? "" : " hidden"}>${t.files.map(([n, a]) => fileRow(n, a, t.folder)).join("") || '<li class="row"><span class="desc muted">Browse the folder to see its files</span></li>'}</ul></li>`;

const tree = document.getElementById("tree");
tree.innerHTML = TREE.map((t, i) => (t.folder ? folderRow(t, i) : fileRow(t.file, t.about))).join("");
tree.addEventListener("click", (e) => {
  const b = e.target.closest(".folder-btn");
  if (!b) return;
  const open = b.getAttribute("aria-expanded") !== "true";
  b.setAttribute("aria-expanded", String(open));
  document.getElementById(b.getAttribute("aria-controls")).hidden = !open;
});
