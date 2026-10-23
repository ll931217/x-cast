import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, beforeEach, test } from "node:test";
import { Color, configurePresentation, Icon, Image, resolveIcon } from "../extensions/sdk-presentation.mjs";

const directories = [];
let root;
let assetsPath;
let cacheDir;
const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a0YQAAAAASUVORK5CYII=",
  "base64",
);
beforeEach(() => {
  root = fs.mkdtempSync(path.join(os.tmpdir(), "x-cast-presentation-test-"));
  directories.push(root);
  assetsPath = path.join(root, "assets");
  cacheDir = path.join(root, "cache");
  fs.mkdirSync(assetsPath);
  fs.writeFileSync(path.join(assetsPath, "test.png"), png);
  fs.writeFileSync(path.join(assetsPath, "test.svg"), '<svg xmlns="http://www.w3.org/2000/svg"/>');
  configurePresentation({ assetsPath, cacheDir });
});
after(() => {
  for (const directory of directories) fs.rmSync(directory, { recursive: true, force: true });
});
const svg = (input) => fs.readFileSync(resolveIcon(input).icon, "utf8");

test("real finite enums, distinct generated assets for every known public name", () => {
  assert.equal(Object.keys(Icon).length, 983);
  assert.ok(Object.isFrozen(Icon));
  assert.equal(Icon.TypoNeverExisted, undefined);
  assert.equal(Icon.Copy, undefined); // SDK spells this CopyClipboard, not Copy.
  for (const value of Object.values(Color)) assert.match(value, /^#[a-f\d]{6}$/);
  const filenames = new Set();
  for (const [name, value] of Object.entries(Icon)) {
    const result = resolveIcon(value);
    assert.ok(path.isAbsolute(result.icon), name);
    assert.ok(fs.statSync(result.icon).size > 100, name);
    const content = fs.readFileSync(result.icon, "utf8");
    assert.ok(content.includes(`<title>${name}</title>`), name);
    assert.equal(filenames.has(result.icon), false, name);
    filenames.add(result.icon);
    assert.equal(resolveIcon(value).icon, result.icon);
  }
  assert.equal(fs.statSync(path.dirname(resolveIcon(Icon.Star).icon)).mode & 0o777, 0o700);
  assert.equal(fs.statSync(resolveIcon(Icon.Star).icon).mode & 0o777, 0o600);
});

test("common names draw original geometry, fallback is explicit text, glyph is optional string", () => {
  const common = `ArrowClockwise Trash XMarkCircle CopyClipboard Cog Plus CheckCircle Eye Globe01 Warning Folder
    Circle Terminal Download Clock Globe MagnifyingGlass AppWindow Play Window Checkmark Lock Person Gear Pencil
    EyeDisabled BlankDocument Stop ArrowRight CircleFilled Star Stars Check Upload StarDisabled Emoji`.split(/\s+/);
  for (const name of common) {
    assert.ok(Object.hasOwn(Icon, name), name);
    assert.doesNotMatch(svg(Icon[name]), /<text/, name);
  }
  assert.match(svg(Icon.Python), /<text[^>]*>P<\/text>/);
  assert.equal(typeof resolveIcon(Icon.Star).glyph, "string");
  assert.equal(resolveIcon(Icon.Python).glyph, undefined);
});

test("descriptor hex tint and circle/rounded masks generate distinct clipped SVGs", () => {
  for (const mask of Object.values(Image.Mask)) {
    const result = resolveIcon({ source: Icon.Star, tintColor: Color.Red, mask });
    assert.equal(result.glyph, undefined);
    const content = fs.readFileSync(result.icon, "utf8");
    assert.match(content, /clip-path="url\(#mask\)"/);
    assert.ok(content.includes(`color="${Color.Red}"`));
    assert.notEqual(result.icon, resolveIcon(Icon.Star).icon);
  }
  for (const tintColor of ["#123", "#123456", "#12345678"]) {
    assert.ok(svg({ source: Icon.Emoji, tintColor }).includes(`color="${tintColor}"`));
  }
});

test("local assets resolve without a GUI; raster masks embed self-contained data and escape XML", () => {
  assert.deepEqual(resolveIcon("test.png"), { icon: path.join(assetsPath, "test.png") });
  assert.deepEqual(resolveIcon({ source: "test.svg" }), { icon: path.join(assetsPath, "test.svg") });
  const name = "a&<\"'.png";
  fs.writeFileSync(path.join(assetsPath, name), png);
  const content = svg({ source: name, mask: Image.Mask.Circle });
  assert.match(content, /a&amp;&lt;&quot;&apos;\.png/);
  assert.match(content, /href="data:image\/png;base64,/);
  assert.doesNotMatch(content, /href="(?:file:|https?:)/);
  const absolute = path.join(root, "absolute.png");
  fs.writeFileSync(absolute, png);
  configurePresentation({ assetsPath: path.join(root, "missing") });
  assert.deepEqual(resolveIcon(absolute), { icon: absolute });
});

test("malformed input, typos, remote icons and unsupported descriptor forms fail explicitly", () => {
  for (const input of [undefined, null, false, 42, "", "\0", "x".repeat(4097), {}, [], { source: 1 }]) {
    assert.throws(() => resolveIcon(input));
  }
  for (const input of ["Starr", "Copy", "https://example.org/x.png", "data:image/svg+xml,abc", "file:///x.png"]) {
    assert.throws(() => resolveIcon(input));
  }
  for (const tintColor of ['red" onload="x', "url(#foo)", "red", "#12", {}, "#gggggg"]) {
    assert.throws(() => resolveIcon({ source: Icon.Star, tintColor }), /tintColor/);
  }
  assert.throws(() => resolveIcon({ source: Icon.Star, mask: "triangle" }), /mask/);
  assert.throws(() => resolveIcon({ source: Icon.Star, fallback: Icon.Folder }), /descriptor field/);
  assert.throws(() => resolveIcon({ source: { light: "test.png", dark: "test.png" } }), /string/);
  assert.throws(() => resolveIcon({ source: "test.png", tintColor: Color.Blue }), /Tinting/);
  assert.throws(() => resolveIcon({ source: "test.svg", mask: Image.Mask.Circle }), /Masking local SVG/);
  fs.writeFileSync(path.join(assetsPath, "disguised.png"), "<svg><script/></svg>");
  assert.throws(() => resolveIcon({ source: "disguised.png", mask: Image.Mask.Circle }), /signature/);
  assert.throws(() => configurePresentation({ assetsPath: "relative" }), /absolute/);
  assert.throws(() => configurePresentation({ badKey: "/tmp" }), /absolute/);
});

test("relative traversal and escaping symlinks fail, internal symlinks and absolute files work", () => {
  const outside = path.join(root, "outside.png");
  fs.writeFileSync(outside, png);
  fs.symlinkSync(outside, path.join(assetsPath, "escape.png"));
  fs.symlinkSync(path.join(assetsPath, "test.png"), path.join(assetsPath, "inside.png"));
  assert.throws(() => resolveIcon("../outside.png"), /traversal/);
  assert.throws(() => resolveIcon("escape.png"), /escapes/);
  assert.equal(resolveIcon("inside.png").icon, path.join(assetsPath, "test.png"));
  assert.equal(resolveIcon(outside).icon, outside);
  assert.throws(() => resolveIcon("missing.png"), /ENOENT/);
  assert.throws(() => resolveIcon(assetsPath), /regular file/);
  fs.writeFileSync(path.join(assetsPath, "text.txt"), "not an image");
  assert.throws(() => resolveIcon("text.txt"), /format/);
  fs.writeFileSync(path.join(assetsPath, "big.png"), Buffer.alloc(2 * 1024 * 1024 + 1));
  assert.throws(() => resolveIcon("big.png"), /2 MiB/);
});

test("cache namespace/entry symlinks and tampering are rejected, output count is bounded", () => {
  const first = resolveIcon(Icon.Star).icon;
  fs.writeFileSync(first, "tampered");
  assert.throws(() => resolveIcon(Icon.Star), /Unsafe presentation cache entry/);
  fs.unlinkSync(first);
  fs.symlinkSync(path.join(assetsPath, "test.svg"), first);
  assert.throws(() => resolveIcon(Icon.Star), /Unsafe presentation cache entry/);
  const directory = path.dirname(first);
  for (let n = 0; n < 2048; n++) fs.writeFileSync(path.join(directory, `${n}.svg`), "");
  assert.throws(() => resolveIcon(Icon.Emoji), /cache limit/);
  const otherCache = path.join(root, "other-cache");
  fs.mkdirSync(otherCache);
  fs.symlinkSync(assetsPath, path.join(otherCache, "sdk-presentation-v1"));
  configurePresentation({ cacheDir: otherCache });
  assert.throws(() => resolveIcon(Icon.Star), /Unsafe presentation cache directory/);
});
