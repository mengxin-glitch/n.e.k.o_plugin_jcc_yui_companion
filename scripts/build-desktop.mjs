import { readFile, writeFile, mkdir } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";

const pluginRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const nekoRoot = process.argv[2];
if (!nekoRoot) throw new Error("Usage: node scripts/build-desktop.mjs <N.E.K.O source directory>");
const hostRoot = resolve(nekoRoot);
const requireHost = createRequire(resolve(hostRoot, "frontend/plugin-manager/package.json"));
const { transform } = requireHost("sucrase");
const kitRoot = resolve(hostRoot, "frontend/plugin-manager/src/components/plugin/hosted/ui-kit");
const [runtime, styles, displayClient] = await Promise.all([
  readFile(resolve(kitRoot, "runtime.js"), "utf8"),
  readFile(resolve(kitRoot, "styles.css"), "utf8"),
  readFile(resolve(hostRoot, "static/plugin-ui-sdk/display.js"), "utf8"),
]);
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
for (const name of ["panel", "tactics", "desktop"]) {
  const source = await readFile(resolve(pluginRoot, `ui/${name}.tsx`), "utf8");
  sourceHashes[`ui/${name}.tsx`] = createHash("sha256").update(source.replace(/\r\n/g, "\n")).digest("hex");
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
const surfaces = `// Generated from ui/panel.tsx, ui/tactics.tsx and ui/desktop.tsx.
// Rebuild with scripts/build-desktop.mjs after changing these sources.
(() => {
const modules = {};
${compiled.join("\n")}
window.JccPanels = { Desktop: modules["./desktop"].default };
})();
`;
const output = resolve(pluginRoot, "static");
const cleanGeneratedText = source => source.replace(/[ \t]+$/gm, "").trimEnd() + "\n";
await mkdir(output, { recursive: true });
await Promise.all([
  writeFile(resolve(output, "neko-ui.js"), cleanGeneratedText(uiRuntime)),
  writeFile(resolve(output, "neko-ui.css"), cleanGeneratedText(license + styles)),
  writeFile(resolve(output, "surfaces.js"), cleanGeneratedText(surfaces)),
  writeFile(resolve(output, "build.json"), JSON.stringify({ sources: sourceHashes }, null, 2) + "\n"),
]);
console.log("Built the dedicated Golden Spatula panel from the existing companion and tactics components.");
