// Writes assets/us-states.json: one SVG path per state, already projected (Albers, 975 x 610).
// The site draws this file directly, so the page needs no map library and no network call.
// Run from a folder where `npm i us-atlas topojson-client d3-geo` was done:
//   node make_us_map.mjs <path to this repo>/assets/us-states.json
import { createRequire } from "node:module";
import { writeFileSync } from "node:fs";
const require = createRequire(process.cwd() + "/");
const { feature } = require("topojson-client");
const { geoPath } = require("d3-geo");
const atlas = require("us-atlas/states-albers-10m.json");

const ABBR = {"01":"AL","02":"AK","04":"AZ","05":"AR","06":"CA","08":"CO","09":"CT","10":"DE","11":"DC","12":"FL","13":"GA","15":"HI","16":"ID","17":"IL","18":"IN","19":"IA","20":"KS","21":"KY","22":"LA","23":"ME","24":"MD","25":"MA","26":"MI","27":"MN","28":"MS","29":"MO","30":"MT","31":"NE","32":"NV","33":"NH","34":"NJ","35":"NM","36":"NY","37":"NC","38":"ND","39":"OH","40":"OK","41":"OR","42":"PA","44":"RI","45":"SC","46":"SD","47":"TN","48":"TX","49":"UT","50":"VT","51":"VA","53":"WA","54":"WV","55":"WI","56":"WY","72":"PR"};
const path = geoPath().digits(1);
const states = feature(atlas, atlas.objects.states).features
  .filter((f) => ABBR[f.id])
  .map((f) => {
    const [cx, cy] = path.centroid(f);
    return { abbr: ABBR[f.id], name: f.properties.name, d: path(f), cx: +cx.toFixed(1), cy: +cy.toFixed(1) };
  })
  .sort((a, b) => a.abbr.localeCompare(b.abbr));
writeFileSync(process.argv[2], JSON.stringify(states));
console.log(states.length, "states");
