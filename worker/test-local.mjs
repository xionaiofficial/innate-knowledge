// اختبار محلي:
//   python scripts/build_index.py
//   python -m http.server 8000 -d _site     (في تيرمنال تاني)
//   node worker/test-local.mjs
import { lookup, isConfident } from "./lookup.js";
import { getInstantReply } from "./replies.js";

const base = "http://localhost:8000";

const messages = [
  "اهلا", "اهلا يا استر", "Who are you", "انت بتعمل ايه", "مين صنعك",
  "عامل ايه", "hi how are you", "What's up?", "شكرا", "Thanks!", "مع السلامة",
  "تصبح على خير", "are you a robot", "معلش",
  // دي المفروض تروح للموديل (null):
  "hi explain how dns works", "اشرحلي الجاذبية", "اهلا عايز اعرف معنى سعادة",
];

for (const msg of messages) {
  const r = await getInstantReply(msg, { base });
  console.log("REPLY ", msg.padEnd(32), "=>", r ? `[${r.category}/${r.id}] ${r.text}` : "→ model");
}

for (const q of ["ما معنى كلمة سعادة؟", "what is gravity", "الجاذبية", "كيف أطبخ الأرز"]) {
  const r = await lookup(q, { base });
  const top = r.hits[0];
  console.log("LOOKUP", q.padEnd(32), "=>", isConfident(r) ? "CONFIDENT" : "not confident", top ? `${top.term} (${top.score.toFixed(2)})` : "-");
}
