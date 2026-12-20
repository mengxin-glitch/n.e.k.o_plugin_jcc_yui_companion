import { readFile, writeFile, mkdir } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const nekoRoot = process.argv[2];
if (!nekoRoot) throw new Error("Usage: node scripts/build-desktop.mjs <N.E.K.O source directory>");
const hostRoot = resolve(nekoRoot);
const requireHost = createRequire(resolve(hostRoot, "frontend/plugin-manager/package.json"));
const { transform } = requireHost("sucrase");
const icons = requireHost("@element-plus/icons-vue");
const { h: iconNode } = requireHost("vue");
const { renderToString } = requireHost("@vue/server-renderer");
const navigationIcons = {
  match: "Monitor", lineup: "Grid", equipment: "Box", matchup: "Aim",
  videos: "VideoPlay", library: "Reading", companion: "Headset", refresh: "RefreshRight",
  move: "Rank", done: "Check",
};
const iconRules = await Promise.all(Object.entries(navigationIcons).map(async ([id, name]) => {
  const svg = await renderToString(iconNode(icons[name]));
  return `.jcc-icon-${id} { mask-image: url("data:image/svg+xml,${encodeURIComponent(svg)}"); }`;
}));
const kitRoot = "frontend/plugin-manager/src/components/plugin/hosted/ui-kit";
const kitFiles = [`${kitRoot}/runtime.js`, `${kitRoot}/styles.css`, "static/plugin-ui-sdk/display.js"];
const [runtime, styles, displayClient] = await Promise.all(kitFiles.map(file => readFile(resolve(hostRoot, file), "utf8")));
const sha256 = source => createHash("sha256").update(source.replace(/\r\n/g, "\n")).digest("hex");
const kitHashes = Object.fromEntries(kitFiles.map((file, index) => [file, sha256([runtime, styles, displayClient][index])]));
let hostCommit = null;
try {
  hostCommit = execFileSync("git", ["-C", hostRoot, "rev-parse", "--verify", "HEAD"], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "ignore"],
  }).trim();
} catch {
  // The input hashes also identify the bundled files when building from a source archive.
}
const license = "/* Apache-2.0. N.E.K.O. UI Kit. See NOTICE and LICENSE. */\n";
const uiRuntime = `${license}const createPluginDisplayClient = (() => {
const module = { exports: {}, nekoPluginDisplayFactoryOnly: true };
${displayClient}
return module.exports;
})();
${runtime}
`;
const compiled = [];
const sourceHashes = {};
const modules = [
  "panel", "tactics-types", "tactics-kit", "tactics-library", "tactics-lineups", "tactics-advisor",
  "tactics-roster", "tactics-figures", "tactics-augments", "tactics-shop-feedback", "tactics-shop", "tactics-next", "tactics",
  "desktop-dock", "desktop",
];
for (const name of modules) {
  const source = await readFile(resolve(pluginRoot, `ui/${name}.tsx`), "utf8");
  sourceHashes[`ui/${name}.tsx`] = sha256(source);
  const result = transform(source, {
    transforms: ["typescript", "jsx", "imports"],
    jsxPragma: "h",
    jsxFragmentPragma: "Fragment",
    production: true,
  });
  compiled.push(`modules["./${name}"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
${result.code}
return module.exports;
})();`);
}
const surfaces = `// Generated from the UI modules listed in static/build.json.
// Rebuild with scripts/build-desktop.mjs after changing these sources.
(() => {
const modules = {};
${compiled.join("\n")}
window.JccPanels = { Desktop: modules["./desktop"].default };
})();
`;
const output = resolve(pluginRoot, "static");
const cleanGeneratedText = source => source.replace(/[ \t]+$/gm, "").trimEnd() + "\n";
const startupMessages = {};
for (const locale of ["en", "zh-CN"]) {
  const file = `i18n/${locale}.json`;
  const source = await readFile(resolve(pluginRoot, file), "utf8");
  sourceHashes[file] = sha256(source);
  startupMessages[locale] = Object.fromEntries(Object.entries(JSON.parse(source)).filter(
    ([key]) => key.startsWith("desktop.") || key === "panel.startPlugin",
  ));
}
const build = { host: { commit: hostCommit, files: kitHashes }, sources: sourceHashes };
await mkdir(output, { recursive: true });
await Promise.all([
  writeFile(resolve(output, "navigation.css"), `/* Element Plus Icons. MIT license in NOTICE. */\n${iconRules.join("\n")}\n`),
  writeFile(resolve(output, "neko-ui.js"), cleanGeneratedText(uiRuntime)),
  writeFile(resolve(output, "neko-ui.css"), cleanGeneratedText(license + styles)),
  writeFile(resolve(output, "surfaces.js"), cleanGeneratedText(surfaces)),
  writeFile(resolve(output, "startup-locales.js"),
    `// Generated from i18n/*.json by scripts/build-desktop.mjs.\nexport const startupMessages = ${JSON.stringify(startupMessages, null, 2)};\n`),
  writeFile(resolve(output, "build.json"), JSON.stringify(build, null, 2) + "\n"),
]);
console.log("Built the dedicated Golden Spatula panel from the existing companion and tactics components.");
