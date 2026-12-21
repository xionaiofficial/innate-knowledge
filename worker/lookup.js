// البحث في فهرس المعرفة الفطرية (بيقرا قطع JSON صغيرة من GitHub Pages).
// الاستخدام: const result = await lookup(question); if (isConfident(result)) {...}
import { BASE } from "./config.js";
import { normalize } from "./normalize.js";

const MAX_TOKENS = 8; // أقصى عدد كلمات بنبحث بيها، عشان نفضل تحت حد الطلبات الخارجية

const own = (obj, key) => (obj && Object.hasOwn(obj, key) ? obj[key] : undefined);

// أول KEY_LEN حروف (بالـ code points)، ولازم يطابق بايثون
const keyOf = (s, keyLen) => Array.from(s).slice(0, keyLen).join("");

// اسم الملف بالـ hex عشان نتجنب الحروف العربي في الروابط
const shardFile = (key) =>
  Array.from(key)
    .map((c) => c.codePointAt(0).toString(16).padStart(4, "0"))
    .join("_");

async function getJson(base, path) {
  try {
    const res = await fetch(`${base}/index/${path}`, {
      cf: { cacheTtl: 3600, cacheEverything: true },
    });
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

async function loadShards(base, folder, keys) {
  const shards = await Promise.all(keys.map((k) => getJson(base, `${folder}/${shardFile(k)}.json`)));
  return new Map(keys.map((k, i) => [k, shards[i] ?? {}]));
}

export async function lookup(question, { base = BASE, limit = 3 } = {}) {
  const empty = { found: false, hits: [] };
  const manifest = await getJson(base, "manifest.json");
  if (!manifest || !manifest.n_docs) return empty;

  const q = normalize(question);
  if (!q) return empty;

  const tokens = [...new Set(q.split(" "))]
    .filter((t) => Array.from(t).length >= manifest.min_token_len)
    .sort((a, b) => b.length - a.length)
    .slice(0, MAX_TOKENS);

  const scores = new Map(); // docId -> score
  const exactIds = new Set();
  const add = (id, v) => scores.set(id, (scores.get(id) ?? 0) + v);

  // 1) تطابق الكلمة الرئيسية (headword): الجملة كلها أقوى من كلمة واحدة
  const termCandidates = [...new Set([q, ...tokens])];
  const termKeys = [...new Set(termCandidates.map((t) => keyOf(t, manifest.key_len)))];
  const termShards = await loadShards(base, "terms", termKeys);
  for (const t of termCandidates) {
    const ids = own(termShards.get(keyOf(t, manifest.key_len)), t) ?? [];
    const weight = t === q ? 20 : 10 + 0.5 * t.length;
    for (const id of ids) {
      add(id, weight);
      exactIds.add(id);
    }
  }

  // 2) بحث بالكلمات المفتاحية (inverted index) بوزن الندرة
  const searchKeys = [...new Set(tokens.map((t) => keyOf(t, manifest.key_len)))];
  const searchShards = await loadShards(base, "search", searchKeys);
  const matchedBy = new Map();
  let known = 0;
  for (const t of tokens) {
    const ids = own(searchShards.get(keyOf(t, manifest.key_len)), t);
    if (!ids?.length) continue;
    known++;
    const idf = Math.log(1 + manifest.n_docs / ids.length);
    for (const id of ids) {
      add(id, idf);
      matchedBy.set(id, (matchedBy.get(id) ?? 0) + 1);
    }
  }

  if (!scores.size) return empty;

  // 3) هات نصوص أحسن النتايج بس
  const ranked = [...scores.entries()].sort((a, b) => b[1] - a[1]).slice(0, limit);
  const per = manifest.docs_per_shard;
  const docShardNums = [...new Set(ranked.map(([id]) => Math.floor(id / per)))];
  const docShards = new Map(
    await Promise.all(docShardNums.map(async (n) => [n, await getJson(base, `docs/${n}.json`)]))
  );

  const hits = ranked
    .map(([id, score]) => {
      const d = docShards.get(Math.floor(id / per))?.[id % per];
      if (!d) return null;
      return {
        term: d.t,
        text: d.x,
        source: d.s,
        score,
        exact: exactIds.has(id),
        coverage: known ? (matchedBy.get(id) ?? 0) / known : 0,
      };
    })
    .filter(Boolean);

  return { found: hits.length > 0, hits };
}

// قرار "الإجابة موجودة عندي": تطابق كلمة رئيسية، أو أغلب كلمات السؤال لقيناها
export function isConfident(result, minCoverage = 0.6) {
  const top = result?.hits?.[0];
  return Boolean(top && (top.exact || top.coverage >= minCoverage));
}
