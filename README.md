# Innate Knowledge (المعرفة الفطرية)

ريبو المعرفة الفطرية لـ Aster. فيه القواميس وملفات المعرفة والردود التلقائية،
وGitHub Actions بيبنيها فهرس مقسم لقطع صغيرة وينشرها على GitHub Pages،
والـ Cloudflare Worker بيقرا منها.

```
innate-knowledge/
├── sources/                 ← القواميس والمعرفة (.jsonl / .json / .csv)
│   └── grammar/             ← English Grammar (إنجليزي + نسخة بشرح عربي)
├── docs/                    ← نسخ Markdown للقراءة على GitHub (مش بتتفهرس)
├── replies/                 ← الردود التلقائية، ملف لكل فئة
│   ├── settings.json        ← كلمات بتتجاهل في المطابقة (يا، استر...)
│   ├── welcome.json         ← الردود الترحيبية (التحية، هوية Aster)
│   └── daily.json           ← الردود اليومية (عامل ايه، شكرا، مع السلامة...)
├── scripts/build_index.py
├── worker/                  ← كود الوركر (config, normalize, replies, lookup)
└── .github/workflows/deploy.yml
```

الفهرس (`index/`) والملف المدموج للردود بيتولدوا وقت النشر ومش بيتخزنوا في الريبو.

## الردود
كل ملف `.json` في `replies/` (غير `settings.json`) = فئة ردود.

```json
{
  "category": "daily",
  "title": "الردود اليومية",
  "order": 20,
  "intents": [
    {
      "id": "thanks",
      "patterns": ["شكرا", "thanks", "thank you"],
      "responses": {
        "ar": ["العفو! أي وقت.", "ولا يهمك، أنا موجود."],
        "en": ["You're welcome!", "Anytime!"]
      }
    }
  ]
}
```

- **رد جديد لنية موجودة:** ضيف سطر في `responses`. الوركر بيختار واحد عشوائي.
- **صيغة سؤال جديدة:** ضيفها في `patterns`.
- **نية جديدة:** انسخ بلوك في `intents`.
- **فئة جديدة** (ثقافية، طويلة، قصيرة...): ملف جديد في `replies/` بنفس الشكل.
- **المطابقة تامة:** الرسالة كلها بعد التطبيع (الهمزات والتشكيل وعلامات الترقيم مش فارقة) وتجاهل كلمات `settings.json` لازم تساوي pattern. فـ "اهلا يا استر" بترد، لكن "hi explain DNS" بتروح للموديل.
- الـ patterns ما تتكررش بين نيتين، والـ id لازم يكون فريد. لو حصل تكرار أو JSON غلط، البناء بيفشل برسالة واضحة.
- الرد بيطلع بلغة الرسالة (عربي لو فيها حروف عربي، وإنجليزي غير كده).

## إضافة معلومات
حط ملفاتك في `sources/` (أي فولدرات جواه). كل مدخل:

```json
{"term": "الكلمة", "text": "المعنى أو المعلومة", "source": "اسم القاموس"}
```

`text` إجباري. `term` و`source` اختياريين (`source` الافتراضي اسم الملف).
في CSV الأعمدة بنفس الأسماء. امسح `sources/dictionaries/sample.jsonl` لما تحط بياناتك.

## النشر
1. Settings ← Pages ← Source: **GitHub Actions**.
2. أي push على `main` بيغيّر `sources/` أو `replies/` بيبني وينشر أوتوماتيك
   (أو شغّله يدوي من تبويب Actions).
3. الرابط: https://xionaiofficial.github.io/innate-knowledge/

## اختبار محلي
```bash
python scripts/build_index.py
python -m http.server 8000 -d _site        # تيرمنال تاني
node worker/test-local.mjs
```

## الربط بالوركر
انسخ فولدر `worker/` جوه مشروع الوركر، وبعدين:

```js
import { getInstantReply } from "./worker/replies.js";
import { lookup, isConfident } from "./worker/lookup.js";

const instant = await getInstantReply(userMessage);
if (instant) return Response.json({ reply: instant.text });

const result = await lookup(userMessage);
if (isConfident(result)) {
  // ادي result.hits للموديل كسياق، واطلب منه يرد منها ويذكر source
} else {
  // مفيش معلومة كفاية: خلي الموديل يقول "معرفش" بدل ما يخمن
}
```

## ملاحظات
- `normalize` في `build_index.py` و`worker/normalize.js` لازم يفضلوا مطابقين.
- لو ظهر تحذير إن شارد أكبر من 250 KB، زوّد `KEY_LEN` في السكريبت (الـ manifest بيتحدث لوحده).
- الريبو Public، فكل اللي في `sources/` و`replies/` متاح للجميع.
