// Checks two project rules that linters don't cover:
// 1. ar, fr and en have the same message keys and placeholders, with no empty text.
// 2. Only logical Tailwind classes are used, so layouts mirror correctly in Arabic.
import { globSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const problems = [];

const LOCALES = ["ar", "fr", "en"];
const flatten = (value, prefix = "") =>
  Object.entries(value).flatMap(([key, child]) =>
    typeof child === "string" ? [[prefix + key, child]] : flatten(child, `${prefix}${key}.`),
  );
const placeholders = (text) => [...new Set(text.match(/\{\s*\w+/g) ?? [])].sort().join();

const messages = Object.fromEntries(
  LOCALES.map((locale) => [
    locale,
    new Map(flatten(JSON.parse(readFileSync(join(root, `messages/${locale}.json`), "utf8")))),
  ]),
);
const keys = new Set(LOCALES.flatMap((locale) => [...messages[locale].keys()]));
for (const key of keys) {
  for (const locale of LOCALES) {
    const text = messages[locale].get(key);
    if (!text?.trim()) problems.push(`messages/${locale}.json: "${key}" is missing or empty`);
  }
  const used = new Set(LOCALES.map((locale) => placeholders(messages[locale].get(key) ?? "")));
  if (LOCALES.every((locale) => messages[locale].has(key)) && used.size > 1) {
    problems.push(`messages: "${key}" has different placeholders between languages`);
  }
}

const PHYSICAL =
  /(?<![\w-])-?(?:(?:m|p|scroll-m|scroll-p)[lr]-[\w[(]|(?:left|right)-(?:\d|px|auto|full|\[|\()|text-(?:left|right)(?![\w-])|(?:border|rounded)-[lr](?![a-z])|rounded-[tb][lr](?![a-z])|float-(?:left|right)(?![\w-]))/;
for (const file of globSync("src/**/*.{ts,tsx,css}", { cwd: root })) {
  readFileSync(join(root, file), "utf8")
    .split("\n")
    .forEach((line, index) => {
      const match = line.match(PHYSICAL);
      if (match)
        problems.push(`${file}:${index + 1}: use a logical class instead of "${match[0]}"`);
    });
}

if (problems.length > 0) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log(`Conventions OK: ${keys.size} messages in ${LOCALES.length} languages`);
