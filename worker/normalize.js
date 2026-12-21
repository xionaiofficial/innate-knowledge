// لازم يفضل مطابق لدالة normalize في scripts/build_index.py
// لو غيرت في واحدة غيّر التانية، وإلا الفهرس مش هيطابق الأسئلة.
export function normalize(text) {
  return String(text)
    .toLowerCase()
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "") // التشكيل والتطويل
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ة/g, "ه")
    .replace(/ى/g, "ي")
    .replace(/[^\p{L}\p{N}\s]/gu, " ") // علامات الترقيم
    .replace(/\s+/g, " ")
    .trim();
}
