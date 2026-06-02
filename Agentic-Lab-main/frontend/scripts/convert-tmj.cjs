const fs = require("fs");
const path = require("path");

const MAP_PATH = path.resolve(__dirname, "../public/maps/scitown.tmj");
const OUT_PATH = path.resolve(__dirname, "../public/maps/scitown.phaser.json");

const map = JSON.parse(fs.readFileSync(MAP_PATH, "utf8"));

function parseTsx(tsxPath) {
  const xml = fs.readFileSync(tsxPath, "utf8");

  const attr = (tag, name) => {
    const m = tag.match(new RegExp(`${name}="([^"]*)"`));
    return m ? m[1] : null;
  };

  const tsMatch = xml.match(/<tileset[^>]*>/);
  if (!tsMatch) throw new Error("No <tileset> in " + tsxPath);
  const tsTag = tsMatch[0];

  const name = attr(tsTag, "name") || path.basename(tsxPath, ".tsx");
  const tilewidth = parseInt(attr(tsTag, "tilewidth") || "16");
  const tileheight = parseInt(attr(tsTag, "tileheight") || "16");
  const tilecount = parseInt(attr(tsTag, "tilecount") || "0");
  const columns = parseInt(attr(tsTag, "columns") || "0");

  const imgMatch = xml.match(/<image[^>]*>/);
  let image = "";
  let imagewidth = 0;
  let imageheight = 0;
  if (imgMatch) {
    image = attr(imgMatch[0], "source") || "";
    imagewidth = parseInt(attr(imgMatch[0], "width") || "0");
    imageheight = parseInt(attr(imgMatch[0], "height") || "0");
  }

  // resolve image path relative to the maps/ folder
  const tsxDir = path.dirname(tsxPath);
  const absImage = path.resolve(tsxDir, image);
  const mapsDir = path.dirname(MAP_PATH);
  const relImage = path.relative(mapsDir, absImage).replace(/\\/g, "/");

  return {
    name,
    tilewidth,
    tileheight,
    tilecount,
    columns,
    image: relImage,
    imagewidth,
    imageheight,
  };
}

const resolved = map.tilesets.map((ts) => {
  if (ts.source) {
    const tsxPath = path.resolve(path.dirname(MAP_PATH), ts.source);
    const parsed = parseTsx(tsxPath);
    return { firstgid: ts.firstgid, ...parsed };
  }
  // already embedded (e.g. 草和砖)
  if (ts.image) {
    const absImage = path.resolve(path.dirname(MAP_PATH), ts.image);
    const mapsDir = path.dirname(MAP_PATH);
    ts.image = path.relative(mapsDir, absImage).replace(/\\/g, "/");
  }
  return ts;
});

map.tilesets = resolved;

// deduplicate tileset names — Phaser matches by name
const seen = new Map();
for (const ts of map.tilesets) {
  const count = seen.get(ts.name) || 0;
  if (count > 0) {
    ts.name = `${ts.name}_${count}`;
  }
  seen.set(ts.name.replace(/_\d+$/, ""), count + 1);
}

fs.writeFileSync(OUT_PATH, JSON.stringify(map));
console.log("Written:", OUT_PATH);
console.log("Tilesets resolved:", resolved.length);
for (const ts of resolved) {
  console.log(`  [${ts.firstgid}] ${ts.name} -> ${ts.image}`);
}
