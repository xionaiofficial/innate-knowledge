// Innate Reaction: ردود فورية من غير ما نكلم الموديل.
// الملف ده ما بيتعدلش لما تضيف ردود، كل التعديل في فولدر replies/
//
// المطابقة تامة: الرسالة كلها (بعد التطبيع وتجاهل كلمات زي "يا" و"استر")
// لازم تساوي واحد من الأنماط. أي رسالة فيها حاجة زيادة بتروح للموديل،
// فـ "hi explain DNS" مش هتتردّ عليها بتحية بس.
import { BASE } from "./config.js";
import { normalize } from "./normalize.js";

const TTL_MS = 5 * 60 * 1000;
let cached = null; // { base, at, index, strip }

const hasArabic = (t) => /[\u0600-\u06FF]/.test(t);
const pick = (list) => list[Math.floor(Math.random() * list.length)];

async function loadReplies(base) {
  try {
    const res = await fetch(`${base}/replies/replies.json`, {
      cf: { cacheTtl: 600, cacheEverything: true },
    });
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

async function getIndex(base) {
  if (cached && cached.base === base && Date.now() - cached.at < TTL_MS) return cached;

  const data = await loadReplies(base);
  if (!data) return cached?.base === base ? cached : null; // لو الشبكة وقعت استخدم النسخة القديمة

  const ignore = new Set((data.ignore ?? []).map(normalize));
  const strip = (text) =>
    normalize(text)
      .split(" ")
      .filter((w) => w && !ignore.has(w))
      .join(" ");

  const index = new Map();
  for (const intent of data.intents) {
    for (const p of intent.patterns) {
      const key = strip(p);
      if (key && !index.has(key)) index.set(key, intent);
    }
  }
  cached = { base, at: Date.now(), index, strip };
  return cached;
}

// بترجع { id, category, text } لو فيه رد جاهز، أو null لو الرسالة لازم تروح للموديل
export async function getInstantReply(message, { base = BASE } = {}) {
  const ctx = await getIndex(base);
  if (!ctx) return null;

  const q = ctx.strip(message);
  if (!q) return null;

  const intent = ctx.index.get(q);
  if (!intent) return null;

  const lang = hasArabic(message) ? "ar" : "en";
  const list = intent.responses[lang] ?? intent.responses.ar ?? intent.responses.en;
  return list?.length ? { id: intent.id, category: intent.category, text: pick(list) } : null;
}
