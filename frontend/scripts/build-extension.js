// Builds public/souffleur-extension.zip from ../extension with the backend URL baked in.
// Runs before every `yarn build` / `yarn start`; uses only Node built-ins (no `zip` binary needed).
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");
require("dotenv").config({ path: path.join(__dirname, "..", ".env") });

const SRC = path.join(__dirname, "..", "..", "extension");
const OUT = path.join(__dirname, "..", "public", "souffleur-extension.zip");
const BACKEND = (process.env.REACT_APP_BACKEND_URL || "").replace(/\/$/, "");
if (!BACKEND) {
  console.warn("[extension] REACT_APP_BACKEND_URL not set — extension zip not built");
  process.exit(0);
}

const CRC_TABLE = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
const crc32 = (buf) => {
  let c = 0xffffffff;
  for (const b of buf) c = CRC_TABLE[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
};

const files = fs.readdirSync(SRC).filter((f) => !f.endsWith(".sh") && !f.includes(":"));
const locals = [];
const centrals = [];
let offset = 0;
for (const name of files) {
  let data = fs.readFileSync(path.join(SRC, name));
  if (name.endsWith(".js")) data = Buffer.from(data.toString("utf8").replaceAll("__BACKEND_URL__", BACKEND));
  const deflated = zlib.deflateRawSync(data);
  const crc = crc32(data);
  const fname = Buffer.from(name);
  const local = Buffer.alloc(30);
  local.writeUInt32LE(0x04034b50, 0);
  local.writeUInt16LE(20, 4);
  local.writeUInt16LE(0x0800, 6); // UTF-8 names
  local.writeUInt16LE(8, 8); // deflate
  local.writeUInt32LE(crc, 14);
  local.writeUInt32LE(deflated.length, 18);
  local.writeUInt32LE(data.length, 22);
  local.writeUInt16LE(fname.length, 26);
  const central = Buffer.alloc(46);
  central.writeUInt32LE(0x02014b50, 0);
  central.writeUInt16LE(20, 4);
  central.writeUInt16LE(20, 6);
  central.writeUInt16LE(0x0800, 8);
  central.writeUInt16LE(8, 10);
  central.writeUInt32LE(crc, 16);
  central.writeUInt32LE(deflated.length, 20);
  central.writeUInt32LE(data.length, 24);
  central.writeUInt16LE(fname.length, 28);
  central.writeUInt32LE(offset, 42);
  locals.push(local, fname, deflated);
  centrals.push(central, fname);
  offset += local.length + fname.length + deflated.length;
}
const centralBuf = Buffer.concat(centrals);
const end = Buffer.alloc(22);
end.writeUInt32LE(0x06054b50, 0);
end.writeUInt16LE(files.length, 8);
end.writeUInt16LE(files.length, 10);
end.writeUInt32LE(centralBuf.length, 12);
end.writeUInt32LE(offset, 16);
fs.writeFileSync(OUT, Buffer.concat([...locals, centralBuf, end]));
console.log(`[extension] ${path.relative(process.cwd(), OUT)} built for ${BACKEND} (${files.length} files)`);
