// Downloads Live2D's Mao sample. Its use is subject to Live2D's sample data terms.
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const base = "https://raw.githubusercontent.com/Live2D/CubismWebSamples/develop/Samples/Resources/Mao/";
const out = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "models", "Mao");

async function get(file) {
  const res = await fetch(base + file);
  if (!res.ok) throw new Error(`${res.status} ${file}`);
  const data = Buffer.from(await res.arrayBuffer());
  await mkdir(dirname(join(out, file)), { recursive: true });
  await writeFile(join(out, file), data);
  console.log("saved", file);
  return data;
}

const refs = JSON.parse(await get("Mao.model3.json")).FileReferences;
const files = [refs.Moc, ...refs.Textures, refs.Physics, refs.Pose, refs.DisplayInfo,
  ...refs.Expressions.map((e) => e.File),
  ...Object.values(refs.Motions).flat().map((m) => m.File)];
for (const file of files) await get(file);
